"""
NYC Urban Mobility Demand Intelligence — batch pipeline (Spark 3.5 / Dataproc 2.2).

raw TLC Parquet  ->  trips_clean (silver, grain = one trip)
                 ->  dim_zone, dim_holiday, dim_hour (gold; dim_hour carries calendar + weather)
                 ->  zone_hour_demand (gold, grain = service x zone x hour, zero-filled)
                 ->  features_zone_hour (gold, + lag, calendar, holiday and weather features)
                 ->  summaries/ (quality report, row counts, baseline MAE, EDA tables)

Same script runs locally (tests, --master local[*]) and on Dataproc (gs:// paths).

Raw layout expected:   {raw}/{service}/{year}/{file_prefix}_{year}-{MM}.parquet
                       {raw}/taxi_zone_lookup.csv
                       {weather} (optional) = CSV from jobs/ingest_weather.py

One run covers a continuous month range (--start/--end), so the lag windows cross year
boundaries (e.g. lag_168h on 2024-01-03 looks back into 2023-12).
"""
import argparse
import json
import time
from datetime import date, timedelta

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
    p.add_argument("--start", default="2024-01", help="first month, YYYY-MM")
    p.add_argument("--end", default="2024-12", help="last month (inclusive), YYYY-MM")
    p.add_argument("--weather", default=None, help="hourly weather CSV (jobs/ingest_weather.py)")
    p.add_argument("--services", default="yellow,fhvhv")
    p.add_argument("--eval-start", default=None, help="first hour of the holdout (default: 1st of last month)")
    p.add_argument("--master", default=None)
    return p.parse_args()


def month_range(start, end):
    """'2023-11', '2024-02' -> [(2023, 11), (2023, 12), (2024, 1), (2024, 2)]"""
    y, m = map(int, start.split("-"))
    ye, me = map(int, end.split("-"))
    out = []
    while (y, m) <= (ye, me):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _nth_weekday(year, month, weekday, n):
    """n-th (1-based) weekday of a month; n = -1 means the last one. Monday = 0."""
    if n > 0:
        d = date(year, month, 1)
        d += timedelta(days=(weekday - d.weekday()) % 7)
        return d + timedelta(weeks=n - 1)
    d = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def us_federal_holidays(year):
    """US federal holidays (5 U.S.C. 6103) with the actual date and, if it falls on a weekend,
    the observed weekday (Sat -> Fri, Sun -> Mon). Both dates are flagged."""
    fixed = {"New Year's Day": date(year, 1, 1), "Juneteenth": date(year, 6, 19),
             "Independence Day": date(year, 7, 4), "Veterans Day": date(year, 11, 11),
             "Christmas Day": date(year, 12, 25)}
    floating = {"Martin Luther King Jr. Day": _nth_weekday(year, 1, 0, 3),
                "Presidents' Day": _nth_weekday(year, 2, 0, 3),
                "Memorial Day": _nth_weekday(year, 5, 0, -1),
                "Labor Day": _nth_weekday(year, 9, 0, 1),
                "Columbus Day": _nth_weekday(year, 10, 0, 2),
                "Thanksgiving": _nth_weekday(year, 11, 3, 4)}
    out = [(d, name, False) for name, d in {**fixed, **floating}.items()]
    for name, d in fixed.items():
        if d.weekday() == 5:
            out.append((d - timedelta(days=1), name, True))
        elif d.weekday() == 6:
            out.append((d + timedelta(days=1), name, True))
    return out


def read_month(spark, raw, service, year, month) -> DataFrame:
    """Read one monthly file and map it onto the common schema (cast types per file)."""
    s = SERVICES[service]
    path = f"{raw}/{service}/{year}/{s['prefix']}_{year}-{month:02d}.parquet"
    df = spark.read.parquet(path)
    return df.select(
        F.lit(service).alias("service"),
        F.lit(year).alias("src_year"),
        F.lit(month).alias("src_month"),
        F.col(s["pickup"]).cast("timestamp").alias("pickup_ts"),
        F.col(s["dropoff"]).cast("timestamp").alias("dropoff_ts"),
        F.col("PULocationID").cast("int").alias("pu_zone"),
        F.col("DOLocationID").cast("int").alias("do_zone"),
        F.col(s["miles"]).cast("double").alias("miles"),
        F.col(s["fare"]).cast("double").alias("fare"),
    )


def add_reject_reason(df: DataFrame) -> DataFrame:
    """First failing rule wins; NULL reason = keep.

    dropoff_missing: dropoff time == pickup time but the trip has a distance and a fare. These are
    real trips whose dropoff time was not recorded (found in 2025: new yellow vendor 7 "Helix"
    writes dropoff = pickup on every trip). The forecast target is the pickup count, so they are
    KEPT, with duration set to NULL; genuine zero-duration records (no distance or no fare) are
    still rejected as bad_duration.
    """
    dur = (F.col("dropoff_ts").cast("long") - F.col("pickup_ts").cast("long")) / 60.0
    df = df.withColumn("duration_min", dur)
    df = df.withColumn("dropoff_missing", F.coalesce(
        (F.col("duration_min") == 0) & (F.col("miles") > 0) & (F.col("fare") > 0), F.lit(False)))
    in_month = (F.year("pickup_ts") == F.col("src_year")) & (F.month("pickup_ts") == F.col("src_month"))
    reason = (
        F.when(F.col("pickup_ts").isNull() | F.col("dropoff_ts").isNull(), "null_timestamp")
         .when(~in_month, "pickup_outside_file_month")
         .when(F.col("pu_zone").isNull() | (F.col("pu_zone") < 1) | (F.col("pu_zone") > VALID_ZONE_MAX),
               "pickup_zone_unknown")
         .when(((F.col("duration_min") <= 0) & ~F.col("dropoff_missing"))
               | (F.col("duration_min") > MAX_TRIP_MIN), "bad_duration")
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
    months = month_range(a.start, a.end)
    services = a.services.split(",")
    counts = {}

    # ---------- bronze -> silver ----------
    parts = [read_month(spark, a.raw, s, y, m) for s in services for (y, m) in months]
    raw = parts[0]
    for p in parts[1:]:
        raw = raw.unionByName(p)
    flagged = add_reject_reason(raw).cache()

    kept_label = F.when(F.col("dropoff_missing"), "kept_no_dropoff_time").otherwise("kept")
    quality = (flagged.groupBy("service", F.coalesce("reject_reason", kept_label).alias("reason"))
                      .count().orderBy("service", "reason"))
    quality_rows = [r.asDict() for r in quality.collect()]
    counts["raw_rows"] = sum(r["count"] for r in quality_rows)
    counts["clean_rows"] = sum(r["count"] for r in quality_rows if r["reason"].startswith("kept"))

    clean = (flagged.filter(F.col("reject_reason").isNull())
                    .withColumn("duration_min", F.when(~F.col("dropoff_missing"), F.col("duration_min")))
                    .drop("reject_reason", "dropoff_missing")
                    .withColumn("pickup_hour", F.date_trunc("hour", "pickup_ts")))
    (clean.write.mode("overwrite").partitionBy("service", "src_year", "src_month")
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

    # ---------- dimensions (persisted, so the serving layer and queries can join them) ----------
    zones = (spark.read.option("header", True).csv(f"{a.raw}/taxi_zone_lookup.csv")
                  .select(F.col("LocationID").cast("int").alias("zone_id"),
                          F.col("Borough").alias("borough"), F.col("Zone").alias("zone_name"),
                          F.col("service_zone"))
                  .filter(F.col("zone_id").between(1, VALID_ZONE_MAX)))
    zones.write.mode("overwrite").parquet(f"{a.out}/gold/dim_zone")
    zones = spark.read.parquet(f"{a.out}/gold/dim_zone")

    (y0, m0), (y1, m1) = months[0], months[-1]
    first = date(y0, m0, 1)
    end = date(y1 + (m1 == 12), m1 % 12 + 1, 1)                        # exclusive
    hol_rows = [(d, n, obs) for y in range(y0 - 1, y1 + 2) for (d, n, obs) in us_federal_holidays(y)]
    holidays = spark.createDataFrame(hol_rows, "holiday_date date, holiday_name string, is_observed boolean")
    holidays.write.mode("overwrite").parquet(f"{a.out}/gold/dim_holiday")
    hol_day = holidays.groupBy("holiday_date").agg(F.first("holiday_name").alias("holiday_name"))

    hours = spark.sql(f"""SELECT explode(sequence(timestamp'{first} 00:00:00',
                                 timestamp'{end} 00:00:00' - interval 1 hour, interval 1 hour)) AS pickup_hour""")
    d = F.to_date("pickup_hour")
    dim_hour = (hours.withColumn("date", d)
                     .withColumn("year", F.year("pickup_hour")).withColumn("month", F.month("pickup_hour"))
                     .withColumn("dow", F.dayofweek("pickup_hour"))          # 1=Sun .. 7=Sat
                     .withColumn("hour_of_day", F.hour("pickup_hour"))
                     .withColumn("is_weekend", F.col("dow").isin(1, 7))
                     .join(hol_day.withColumnRenamed("holiday_date", "date"), "date", "left")
                     .withColumn("is_holiday", F.col("holiday_name").isNotNull())
                     .join(hol_day.select(F.date_sub("holiday_date", 1).alias("date"),
                                          F.lit(True).alias("is_day_before_holiday")), "date", "left")
                     .join(hol_day.select(F.date_add("holiday_date", 1).alias("date"),
                                          F.lit(True).alias("is_day_after_holiday")), "date", "left")
                     .fillna({"is_day_before_holiday": False, "is_day_after_holiday": False}))
    wx_cols = ["temp_c", "precip_mm", "snow_cm", "wind_kmh"]
    if a.weather:
        wx = (spark.read.option("header", True).csv(a.weather)
                   .select(F.to_timestamp("weather_hour", "yyyy-MM-dd HH:mm").alias("pickup_hour"),
                           *[F.col(c).cast("double").alias(c) for c in wx_cols]))
        dim_hour = dim_hour.join(wx, "pickup_hour", "left")
    else:
        dim_hour = dim_hour.select("*", *[F.lit(None).cast("double").alias(c) for c in wx_cols])
    dim_hour = dim_hour.withColumn("is_rain", F.col("precip_mm") >= 0.5)
    dim_hour.write.mode("overwrite").parquet(f"{a.out}/gold/dim_hour")
    dim_hour = spark.read.parquet(f"{a.out}/gold/dim_hour")
    counts["hours"] = dim_hour.count()
    counts["hours_with_weather"] = dim_hour.filter(F.col("temp_c").isNotNull()).count()
    counts["holiday_hours"] = dim_hour.filter("is_holiday").count()

    # ---------- gold: zero-filled zone_hour_demand ----------
    svc = spark.createDataFrame([(s,) for s in services], ["service"])
    grid = (svc.crossJoin(zones.select(F.col("zone_id").alias("pu_zone")))
               .crossJoin(dim_hour.select("pickup_hour", "dow", "hour_of_day", "is_weekend")))

    demand = (grid.join(agg, ["service", "pu_zone", "pickup_hour"], "left")
                  .fillna({"pickups": 0}))
    demand.write.mode("overwrite").parquet(f"{a.out}/gold/zone_hour_demand")
    demand = spark.read.parquet(f"{a.out}/gold/zone_hour_demand")
    counts["zone_hour_rows"] = demand.count()
    counts["grid_expected"] = len(services) * zones.count() * counts["hours"]

    # ---------- gold: features + naive baselines ----------
    w = Window.partitionBy("service", "pu_zone").orderBy("pickup_hour")
    # Every feature looks only at earlier rows (lag / rowsBetween(.., -1)), so no target leakage.
    # Row offsets equal hour offsets because the grid is dense.
    cal = dim_hour.select("pickup_hour", "month", "is_holiday", "is_day_before_holiday",
                          "is_day_after_holiday", *wx_cols, "is_rain")
    feats = (demand.select("service", "pu_zone", "pickup_hour", "dow", "hour_of_day", "is_weekend", "pickups")
                   .withColumn("lag_1h", F.lag("pickups", 1).over(w))
                   .withColumn("lag_2h", F.lag("pickups", 2).over(w))
                   .withColumn("lag_24h", F.lag("pickups", 24).over(w))
                   .withColumn("lag_168h", F.lag("pickups", 168).over(w))
                   .withColumn("roll_mean_24h", F.avg("pickups").over(w.rowsBetween(-24, -1)))
                   .withColumn("same_hour_mean_4w",
                               (F.lag("pickups", 168).over(w) + F.lag("pickups", 336).over(w)
                                + F.lag("pickups", 504).over(w) + F.lag("pickups", 672).over(w)) / 4.0)
                   .join(cal, "pickup_hour", "left"))
    feats.write.mode("overwrite").parquet(f"{a.out}/gold/features_zone_hour")
    feats = spark.read.parquet(f"{a.out}/gold/features_zone_hour")

    eval_start = a.eval_start or f"{date(y1, m1, 1)} 00:00:00"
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
    csv(demand.groupBy("service", F.year("pickup_hour").alias("year"), "pu_zone").agg(F.sum("pickups").alias("pickups"))
              .join(zones, F.col("pu_zone") == F.col("zone_id")).drop("zone_id"),
        "zone_totals")

    counts["runtime_sec"] = round(time.time() - t0, 1)
    report = dict(start=a.start, end=a.end, n_months=len(months), services=services, eval_start=eval_start,
                  weather=a.weather,
                  counts=counts, quality=quality_rows, baseline_mae=mae_rows,
                  spark_version=spark.version,
                  executors=spark.sparkContext.getConf().get("spark.executor.instances", "n/a"))
    spark.createDataFrame([(json.dumps(report, default=str),)], ["json"]) \
         .coalesce(1).write.mode("overwrite").text(f"{a.out}/summaries/run_report")
    print("RUN_REPORT " + json.dumps(report, default=str, indent=1))
    spark.stop()


if __name__ == "__main__":
    main()
