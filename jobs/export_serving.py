"""
Shape gold tables into MongoDB documents (Spark does the heavy aggregation; the laptop only
bulk-loads the JSON lines into Atlas with scripts/load_mongo.py).

Output (JSON lines, one document per line) under {out}/serving/:
  zones/           {_id: zone_id, zone_id, borough, zone_name, service_zone}
  zone_daily/      {_id: "svc|zone|date", service, zone_id, borough, zone_name, date, total, hours[24]}
  forecasts_daily/ {_id: "svc|zone|date", ..., actual[24], gbt[24], last_hour[24], mae_gbt, mae_last_hour}
                   (test period only)
  hotspots/        {_id: "svc|zone|hour", service, zone_id, borough, zone_name, hour, pickups, expected, ...}
  zone_daily_check/  Spark's own daily totals per (service, zone, date), for the Mongo cross-check

Grain of zone_daily = one service x zone x day (24 hourly counts embedded), the shape the dashboard
reads: one document fetch per zone-day instead of 24 rows.
"""
import argparse

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

p = argparse.ArgumentParser()
p.add_argument("--out", required=True)
p.add_argument("--daily-start", default="2023-01-01", help="first date loaded into zone_daily")
p.add_argument("--master", default=None)
a = p.parse_args()

b = SparkSession.builder.appName("nyc-demand-export-serving")
if a.master:
    b = b.master(a.master)
spark = b.config("spark.sql.session.timeZone", "UTC").getOrCreate()
G = f"{a.out}/gold"
S = f"{a.out}/serving"

zones = spark.read.parquet(f"{G}/dim_zone")
zones.select(F.col("zone_id").alias("_id"), "zone_id", "borough", "zone_name", "service_zone") \
     .coalesce(1).write.mode("overwrite").json(f"{S}/zones")
zn = zones.select(F.col("zone_id").alias("pu_zone"), "borough", "zone_name")


def by_hour(col):
    """24-element array ordered by hour_of_day, from grouped (hour_of_day, value) structs."""
    return F.transform(F.array_sort(F.collect_list(F.struct("hour_of_day", F.col(col).alias("v")))),
                       lambda s: s["v"])


doc_id = F.concat_ws("|", "service", F.col("pu_zone").cast("string"), F.col("date").cast("string"))

d = (spark.read.parquet(f"{G}/zone_hour_demand")
          .withColumn("date", F.to_date("pickup_hour"))
          .filter(F.col("date") >= F.lit(a.daily_start).cast("date")))
daily = (d.groupBy("service", "pu_zone", "date")
          .agg(F.sum("pickups").alias("total"), by_hour("pickups").alias("hours"))
          .join(zn, "pu_zone"))
daily.select(doc_id.alias("_id"), "service", F.col("pu_zone").alias("zone_id"), "borough", "zone_name",
             F.date_format("date", "yyyy-MM-dd").alias("date"), "total", "hours") \
     .write.mode("overwrite").json(f"{S}/zone_daily")
# Spark side of the Spark-vs-Mongo cross-check: totals straight from the hourly table.
(d.groupBy("service", "pu_zone", F.date_format("date", "yyyy-MM-dd").alias("date"))
  .agg(F.sum("pickups").alias("spark_total"))
  .coalesce(1).write.mode("overwrite").option("header", True).csv(f"{S}/zone_daily_check"))

fc = (spark.read.parquet(f"{G}/forecasts").filter(F.col("split") == "test")
           .withColumn("date", F.to_date("pickup_hour")))
r2 = lambda c: F.round(F.col(c), 2)
fdaily = (fc.withColumn("gbt", r2("gbt")).groupBy("service", "pu_zone", "date", "model_version")
            .agg(by_hour("pickups").alias("actual"), by_hour("gbt").alias("gbt"),
                 by_hour("lag_1h").alias("last_hour"),
                 F.round(F.avg(F.abs(F.col("pickups") - F.col("gbt"))), 3).alias("mae_gbt"),
                 F.round(F.avg(F.abs(F.col("pickups") - F.col("lag_1h"))), 3).alias("mae_last_hour"))
            .join(zn, "pu_zone"))
fdaily.select(doc_id.alias("_id"), "service", F.col("pu_zone").alias("zone_id"), "borough", "zone_name",
              F.date_format("date", "yyyy-MM-dd").alias("date"), "model_version",
              "actual", "gbt", "last_hour", "mae_gbt", "mae_last_hour") \
      .write.mode("overwrite").json(f"{S}/forecasts_daily")

hs = spark.read.parquet(f"{G}/hotspots").filter("hotspot_actual OR hotspot_pred")
hs.select(F.concat_ws("|", "service", F.col("pu_zone").cast("string"),
                      F.date_format("pickup_hour", "yyyy-MM-dd'T'HH:mm")).alias("_id"),
          "service", F.col("pu_zone").alias("zone_id"), "borough",
          F.date_format("pickup_hour", "yyyy-MM-dd'T'HH:mm").alias("hour"),
          F.date_format("pickup_hour", "yyyy-MM-dd").alias("date"),
          "pickups", F.round("gbt", 2).alias("predicted"), F.round("ref_mean", 2).alias("expected"),
          F.round("ref_std", 2).alias("expected_std"), "hotspot_actual", "hotspot_pred") \
  .join(zn.withColumnRenamed("pu_zone", "zone_id").drop("borough"), "zone_id") \
  .coalesce(4).write.mode("overwrite").json(f"{S}/hotspots")

for name in ("zones", "zone_daily", "forecasts_daily", "hotspots"):
    print(f"EXPORT {name} docs={spark.read.json(f'{S}/{name}').count()}")
spark.stop()
