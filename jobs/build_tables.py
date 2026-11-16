"""
NYC Urban Mobility Demand Intelligence — batch pipeline (Spark 3.5 / Dataproc 2.2).

raw TLC Parquet  ->  trips_clean (silver, grain = one trip)
                 ->  zone_hour_demand (gold, grain = service x zone x hour, zero-filled)
                 ->  features_zone_hour (gold, + lag features)
                 ->  summaries/ (quality report, row counts, baseline MAE, EDA tables)

Same script runs locally (tests, --master local[*]) and on Dataproc (gs:// paths).

Raw layout expected:   {raw}/{service}/{year}/{file_prefix}_{year}-{MM}.parquet
                       {raw}/taxi_zone_lookup.csv
"""
import argparse
import json
import time
from datetime import date

from pyspark.sql import SparkSession, DataFrame, Window
from pyspark.sql import functions as F

# Per-service column mapping onto one common schema.
SERVICES = {
    "yellow": dict(prefix="yellow_tripdata", pickup="tpep_pickup_datetime",
                   dropoff="tpep_dropoff_datetime", miles="trip_distance", fare="fare_amount"),
    "fhvhv": dict(prefix="fhvhv_tripdata", pickup="pickup_datetime",
                  dropoff="dropoff_datetime", miles="trip_miles", fare="base_passenger_fare"),
}
VALID_ZONE_MAX = 263          # 264 = Unknown, 265 = Outside of NYC
MAX_TRIP_MIN = 360            # longer than 6 hours -> treat as a recording error
MAX_MILES = 200


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--raw", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--year", type=int, default=2024)
    p.add_argument("--months", default="1-12", help="e.g. 1-12 or 1,2,3")
    p.add_argument("--services", default="yellow,fhvhv")
    p.add_argument("--eval-start", default=None, help="first hour of the holdout (default: 1st of last month)")
    p.add_argument("--master", default=None)
    return p.parse_args()


def month_list(spec):
    if "-" in spec:
        a, b = spec.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(m) for m in spec.split(",")]


def read_month(spark, raw, service, year, month) -> DataFrame:
    """Read one monthly file and map it onto the common schema (cast types per file)."""
    s = SERVICES[service]
    path = f"{raw}/{service}/{year}/{s['prefix']}_{year}-{month:02d}.parquet"
    df = spark.read.parquet(path)
    return df.select(
        F.lit(service).alias("service"),
        F.lit(month).alias("src_month"),
        F.col(s["pickup"]).cast("timestamp").alias("pickup_ts"),
        F.col(s["dropoff"]).cast("timestamp").alias("dropoff_ts"),
        F.col("PULocationID").cast("int").alias("pu_zone"),
        F.col("DOLocationID").cast("int").alias("do_zone"),
        F.col(s["miles"]).cast("double").alias("miles"),
        F.col(s["fare"]).cast("double").alias("fare"),
    )


def add_reject_reason(df: DataFrame, year: int) -> DataFrame:
    """First failing rule wins; NULL reason = keep."""
    dur = (F.col("dropoff_ts").cast("long") - F.col("pickup_ts").cast("long")) / 60.0
    df = df.withColumn("duration_min", dur)
    in_month = (F.year("pickup_ts") == year) & (F.month("pickup_ts") == F.col("src_month"))
    reason = (
        F.when(F.col("pickup_ts").isNull() | F.col("dropoff_ts").isNull(), "null_timestamp")
         .when(~in_month, "pickup_outside_file_month")
         .when(F.col("pu_zone").isNull() | (F.col("pu_zone") < 1) | (F.col("pu_zone") > VALID_ZONE_MAX),
               "pickup_zone_unknown")
         .when((F.col("duration_min") <= 0) | (F.col("duration_min") > MAX_TRIP_MIN), "bad_duration")
         .when(F.col("miles").isNull() | (F.col("miles") < 0) | (F.col("miles") > MAX_MILES), "bad_distance")
    )
    return df.withColumn("reject_reason", reason)


def main():
    a = parse_args()
    b = SparkSession.builder.appName("nyc-demand-build-tables")
    if a.master:
        b = b.master(a.master)
    spark = (b.config("spark.sql.session.timeZone", "UTC")   # TLC times are NYC wall-clock; UTC = no DST gaps
              .config("spark.sql.shuffle.partitions", "200")
              .getOrCreate())
    t0 = time.time()
    months = month_list(a.months)
    services = a.services.split(",")
    counts = {}

    # ---------- bronze -> silver ----------
    parts = [read_month(spark, a.raw, s, a.year, m) for s in services for m in months]
    raw = parts[0]
    for p in parts[1:]:
        raw = raw.unionByName(p)
    flagged = add_reject_reason(raw, a.year).cache()

    quality = (flagged.groupBy("service", F.coalesce("reject_reason", F.lit("kept")).alias("reason"))
                      .count().orderBy("service", "reason"))
    quality_rows = [r.asDict() for r in quality.collect()]
    counts["raw_rows"] = sum(r["count"] for r in quality_rows)
    counts["clean_rows"] = sum(r["count"] for r in quality_rows if r["reason"] == "kept")

    clean = (flagged.filter(F.col("reject_reason").isNull())
                    .drop("reject_reason")
                    .withColumn("pickup_hour", F.date_trunc("hour", "pickup_ts")))
    (clean.write.mode("overwrite").partitionBy("service", "src_month")
          .parquet(f"{a.out}/silver/trips_clean"))
    flagged.unpersist()
    clean = spark.read.parquet(f"{a.out}/silver/trips_clean")

    # ---------- silver -> gold: zone_hour_demand ----------
    # Intermediate (shuffle) key = (service, pu_zone, pickup_hour); Spark does map-side partial
    # aggregation (the "combiner"), so only partial counts/sums cross the shuffle, not trips.
    agg = (clean.groupBy("service", "pu_zone", "pickup_hour")
                .agg(F.count("*").alias("pickups"),
                     F.avg("miles").alias("avg_miles"),
                     F.avg("fare").alias("avg_fare"),
                     F.avg("duration_min").alias("avg_duration_min")))

    zones = (spark.read.option("header", True).csv(f"{a.raw}/taxi_zone_lookup.csv")
                  .select(F.col("LocationID").cast("int").alias("zone_id"),
                          F.col("Borough").alias("borough"), F.col("Zone").alias("zone_name"))
                  .filter(F.col("zone_id").between(1, VALID_ZONE_MAX)))
    first = date(a.year, min(months), 1)
    last_m = max(months)
    end = date(a.year + (last_m == 12), (last_m % 12) + 1, 1)          # exclusive
    hours = spark.sql(f"""SELECT explode(sequence(timestamp'{first} 00:00:00',
                                 timestamp'{end} 00:00:00' - interval 1 hour, interval 1 hour)) AS pickup_hour""")
    svc = spark.createDataFrame([(s,) for s in services], ["service"])
    grid = svc.crossJoin(zones.select(F.col("zone_id").alias("pu_zone"))).crossJoin(hours)

    demand = (grid.join(agg, ["service", "pu_zone", "pickup_hour"], "left")
                  .fillna({"pickups": 0})
                  .withColumn("dow", F.dayofweek("pickup_hour"))          # 1=Sun .. 7=Sat
                  .withColumn("hour_of_day", F.hour("pickup_hour"))
                  .withColumn("is_weekend", F.col("dow").isin(1, 7)))
    demand.write.mode("overwrite").parquet(f"{a.out}/gold/zone_hour_demand")
    demand = spark.read.parquet(f"{a.out}/gold/zone_hour_demand")
    counts["zone_hour_rows"] = demand.count()
    counts["grid_expected"] = len(services) * zones.count() * hours.count()

    # ---------- gold: features + naive baselines ----------
    w = Window.partitionBy("service", "pu_zone").orderBy("pickup_hour")
    feats = (demand.select("service", "pu_zone", "pickup_hour", "dow", "hour_of_day", "is_weekend", "pickups")
                   .withColumn("lag_1h", F.lag("pickups", 1).over(w))
                   .withColumn("lag_24h", F.lag("pickups", 24).over(w))
                   .withColumn("lag_168h", F.lag("pickups", 168).over(w))
                   .withColumn("roll_mean_24h", F.avg("pickups").over(w.rowsBetween(-24, -1))))
    feats.write.mode("overwrite").parquet(f"{a.out}/gold/features_zone_hour")
    feats = spark.read.parquet(f"{a.out}/gold/features_zone_hour")

    eval_start = a.eval_start or f"{date(a.year, last_m, 1)} 00:00:00"
    ev = feats.filter((F.col("pickup_hour") >= F.lit(eval_start).cast("timestamp")) & F.col("lag_168h").isNotNull())
    mae = (ev.groupBy("service")
             .agg(F.count("*").alias("n"),
                  F.avg("pickups").alias("mean_actual"),
                  F.avg(F.abs(F.col("pickups") - F.col("lag_1h"))).alias("mae_last_hour"),
                  F.avg(F.abs(F.col("pickups") - F.col("lag_24h"))).alias("mae_same_hour_yesterday"),
                  F.avg(F.abs(F.col("pickups") - F.col("lag_168h"))).alias("mae_same_hour_last_week"))
             .orderBy("service"))
    mae_rows = [r.asDict() for r in mae.collect()]

    # ---------- small EDA tables (each fits in one CSV) ----------
    def csv(df, name):
        df.coalesce(1).write.mode("overwrite").option("header", True).csv(f"{a.out}/summaries/{name}")

    csv(demand.groupBy("service", "is_weekend", "hour_of_day")
              .agg(F.avg("pickups").alias("avg_pickups_per_zone_hour"), F.sum("pickups").alias("pickups")),
        "hourly_profile")
    csv(demand.groupBy("service", F.to_date("pickup_hour").alias("day")).agg(F.sum("pickups").alias("pickups")),
        "daily_totals")
    csv(demand.groupBy("service", "pu_zone").agg(F.sum("pickups").alias("pickups"))
              .join(zones, F.col("pu_zone") == F.col("zone_id")).drop("zone_id"),
        "zone_totals")

    counts["runtime_sec"] = round(time.time() - t0, 1)
    report = dict(year=a.year, months=months, services=services, eval_start=eval_start,
                  counts=counts, quality=quality_rows, baseline_mae=mae_rows,
                  spark_version=spark.version,
                  executors=spark.sparkContext.getConf().get("spark.executor.instances", "n/a"))
    spark.createDataFrame([(json.dumps(report, default=str),)], ["json"]) \
         .coalesce(1).write.mode("overwrite").text(f"{a.out}/summaries/run_report")
    print("RUN_REPORT " + json.dumps(report, default=str, indent=1))
    spark.stop()


if __name__ == "__main__":
    main()
