"""
Live / incremental path: Spark Structured Streaming turns arriving trip records into zone-hour
counts, and after every completed hour forecasts the NEXT hour for every zone with the saved
MLlib model, flags hotspots and pushes the result to the serving layer.

Data feed: TLC publishes trips monthly with a ~2-month lag, so there is no public real-time feed.
jobs/replay.py replays real 2025-12 trips from silver into {landing}/ one hour per file, at a
chosen speed. The streaming job does not know it is a replay: it only watches the folder.

    source   : file stream, Parquet, {landing}/  (service, pickup_ts, pu_zone)
    state    : 1-hour tumbling windows per (service, pu_zone), watermark 90 min
    each micro-batch (foreachBatch):
      1. upsert finished hourly counts  -> {out}/live/counts (Parquet)  [+ Mongo live_counts]
      2. newest finished hour H         -> features for H+1 from history (gold, < replay start)
                                           + live counts (>= replay start)
      3. GBT PipelineModel              -> forecast H+1 for all 2 x 263 zones
      4. hotspot rule (8-week same-hour mean + 2 sigma, >= 10)
      5. write                          -> {out}/live/forecasts (Parquet)  [+ Mongo live_forecasts]

    gcloud dataproc jobs submit pyspark jobs/stream_forecast.py ... -- --out gs://.../final \
        --landing gs://.../final/landing --replay-start "2025-12-24 00:00:00" --max-minutes 20
"""
import argparse
import json
import os
import time

from pyspark.ml import PipelineModel
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

p = argparse.ArgumentParser()
p.add_argument("--out", required=True)
p.add_argument("--landing", required=True)
p.add_argument("--replay-start", required=True, help="first replayed hour; history before it comes from gold")
p.add_argument("--model", default=None, help="default {out}/models/gbt_v1/gbt")
p.add_argument("--trigger-sec", type=int, default=20)
p.add_argument("--max-minutes", type=float, default=20)
p.add_argument("--mongo-uri", default=os.environ.get("MDB_URI"))
p.add_argument("--mongo-db", default=os.environ.get("MDB_DB", "nyc_demand"))
p.add_argument("--mongo-env-gcs", default=None,
               help="gs:// path of a .env file with MDB_URI (kept out of job arguments / console)")
p.add_argument("--master", default=None)
a = p.parse_args()
if a.mongo_env_gcs and not a.mongo_uri:
    import subprocess
    env = subprocess.run(["gcloud", "storage", "cat", a.mongo_env_gcs], check=True,
                         capture_output=True, text=True).stdout
    for line in env.splitlines():
        if line.startswith("MDB_URI="):
            a.mongo_uri = line.split("=", 1)[1].strip().strip('"').strip("'")
        elif line.startswith("MDB_DB="):
            a.mongo_db = line.split("=", 1)[1].strip()

b = SparkSession.builder.appName("nyc-demand-stream-forecast")
if a.master:
    b = b.master(a.master)
spark = (b.config("spark.sql.session.timeZone", "UTC")
          .config("spark.sql.shuffle.partitions", "16")
          .config("spark.sql.streaming.schemaInference", "false").getOrCreate())

import sys  # noqa: E402  (train_model shipped with --py-files on Dataproc, or local jobs/)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_model import (BASE_FEATURES, WEATHER_FEATURES, CONGESTION_PRICING_START,  # noqa: E402
                         MIN_HOTSPOT_PICKUPS, REF_WEEKS)

G = f"{a.out}/gold"
LIVE = f"{a.out}/live"
model = PipelineModel.load(a.model or f"{a.out}/models/gbt_v1/gbt")
replay_start = F.lit(a.replay_start).cast("timestamp")

# --- static inputs (small, cached) ---
dim_hour = spark.read.parquet(f"{G}/dim_hour").cache()
zones = spark.read.parquet(f"{G}/dim_zone").select(F.col("zone_id").alias("pu_zone"), "borough", "zone_name")
history = (spark.read.parquet(f"{G}/zone_hour_demand")
                .filter((F.col("pickup_hour") < replay_start)
                        & (F.col("pickup_hour") >= replay_start - F.expr(f"INTERVAL {168 * REF_WEEKS + 24} HOURS")))
                .select("service", "pu_zone", "pickup_hour", "pickups").cache())
train_end = "2024-10-01 00:00:00"
feats_hist = spark.read.parquet(f"{G}/features_zone_hour").filter(F.col("pickup_hour") < F.lit(train_end).cast("timestamp"))
te_zh = feats_hist.groupBy("service", "pu_zone", "hour_of_day").agg(F.avg("pickups").alias("zone_hour_te")).cache()
te_z = feats_hist.groupBy("service", "pu_zone").agg(F.avg("pickups").alias("zone_te")).cache()
grid = spark.createDataFrame([("yellow",), ("fhvhv",)], ["service"]).crossJoin(zones.select("pu_zone")).cache()


def mongo():
    if not a.mongo_uri:
        return None
    from pymongo import MongoClient
    return MongoClient(a.mongo_uri, serverSelectionTimeoutMS=15000)[a.mongo_db]


def features_for(target_hour, counts):
    """One feature row per (service, zone) for target_hour, using only hours < target_hour."""
    t = F.lit(target_hour).cast("timestamp")
    series = (history.unionByName(counts)
                     .filter(F.col("pickup_hour") < t)
                     .groupBy("service", "pu_zone", "pickup_hour").agg(F.max("pickups").alias("pickups")))
    # dense: missing (zone, hour) = 0 pickups, exactly like the gold grid
    hours = spark.sql(f"SELECT explode(sequence(timestamp'{target_hour}' - INTERVAL {168 * REF_WEEKS} HOURS, "
                      f"timestamp'{target_hour}' - INTERVAL 1 HOUR, INTERVAL 1 HOUR)) AS pickup_hour")
    dense = (grid.crossJoin(hours).join(series, ["service", "pu_zone", "pickup_hour"], "left")
                 .fillna({"pickups": 0})
                 .withColumn("k", ((t.cast("long") - F.col("pickup_hour").cast("long")) / 3600).cast("int")))
    lag = lambda k: F.max(F.when(F.col("k") == k, F.col("pickups"))).alias(f"lag_{k}h")
    wk = [F.max(F.when(F.col("k") == 168 * i, F.col("pickups"))) for i in range(1, REF_WEEKS + 1)]
    f = dense.groupBy("service", "pu_zone").agg(
        lag(1), lag(2), lag(24), lag(168),
        F.avg(F.when(F.col("k") <= 24, F.col("pickups"))).alias("roll_mean_24h"),
        *[w.alias(f"_w{i}") for i, w in enumerate(wk, 1)])
    ws = [F.col(f"_w{i}") for i in range(1, REF_WEEKS + 1)]
    mean8 = sum(ws) / float(REF_WEEKS)
    f = (f.withColumn("same_hour_mean_4w", sum(ws[:4]) / 4.0)
          .withColumn("ref_mean", mean8)
          .withColumn("ref_std", F.sqrt(sum((c - mean8) * (c - mean8) for c in ws) / float(REF_WEEKS)))
          .drop(*[f"_w{i}" for i in range(1, REF_WEEKS + 1)])
          .withColumn("pickup_hour", t))
    cal = dim_hour.filter(F.col("pickup_hour") == t)
    f = (f.join(cal, "pickup_hour")
          .join(te_zh, ["service", "pu_zone", "hour_of_day"], "left").join(te_z, ["service", "pu_zone"], "left")
          .fillna({"zone_hour_te": 0.0, "zone_te": 0.0})
          .withColumn("service_i", (F.col("service") == "fhvhv").cast("int"))
          .withColumn("after_congestion_pricing_i", (t >= F.lit(CONGESTION_PRICING_START).cast("timestamp")).cast("int")))
    for c in ["is_weekend", "is_holiday", "is_day_before_holiday", "is_day_after_holiday", "is_rain"]:
        f = f.withColumn(f"{c}_i", F.col(c).cast("int"))
    return f.fillna(0.0, subset=WEATHER_FEATURES)


log = []


def on_batch(batch, batch_id):
    t0 = time.time()
    done = batch.select("service", "pu_zone", F.col("window.start").alias("pickup_hour"),
                        F.col("count").alias("pickups"))
    if done.rdd.isEmpty():
        return
    done.write.mode("append").parquet(f"{LIVE}/counts")
    counts = spark.read.parquet(f"{LIVE}/counts").groupBy("service", "pu_zone", "pickup_hour") \
                  .agg(F.max("pickups").alias("pickups"))
    # Format hours inside Spark (session TZ = UTC); collecting timestamps into Python would
    # shift them by the machine's local time zone.
    fmt = "yyyy-MM-dd HH:mm:ss"
    newest, target = counts.agg(F.date_format(F.max("pickup_hour"), fmt),
                                F.date_format(F.max("pickup_hour") + F.expr("INTERVAL 1 HOUR"), fmt)).first()
    pred = model.transform(features_for(target, counts))
    out = (pred.withColumn("forecast", F.round(F.greatest(F.col("gbt"), F.lit(0.0)), 2))
               .withColumn("hotspot_pred", (F.col("forecast") > F.col("ref_mean") + 2 * F.col("ref_std"))
                           & (F.col("forecast") >= MIN_HOTSPOT_PICKUPS))
               .join(zones, "pu_zone")
               .select("service", "pu_zone", "borough", "zone_name",
                       F.date_format("pickup_hour", "yyyy-MM-dd'T'HH:mm").alias("target_hour"),
                       "forecast", "lag_1h", F.round("ref_mean", 2).alias("expected"), "hotspot_pred",
                       F.lit(batch_id).alias("batch_id"),
                       F.date_format(F.current_timestamp(), "yyyy-MM-dd'T'HH:mm:ss'Z'").alias("made_at")))
    out.write.mode("append").parquet(f"{LIVE}/forecasts")
    rows = [r.asDict() for r in out.collect()]
    d = mongo()
    if d is not None:
        from pymongo import ReplaceOne
        d.live_forecasts.bulk_write([ReplaceOne(
            {"_id": f"{r['service']}|{r['pu_zone']}|{r['target_hour']}"}, r, upsert=True) for r in rows],
            ordered=False)
        d.live_status.replace_one({"_id": "latest"}, {"_id": "latest", "batch_id": batch_id,
                                                      "newest_complete_hour": newest, "target_hour": target,
                                                      "hotspots": sum(r["hotspot_pred"] for r in rows)},
                                  upsert=True)
    info = dict(batch=batch_id, newest_complete_hour=newest, target_hour=target, zones=len(rows),
                hotspots=sum(bool(r["hotspot_pred"]) for r in rows), sec=round(time.time() - t0, 1))
    log.append(info)
    print("STREAM_BATCH " + json.dumps(info))


trips = (spark.readStream.schema("service string, pickup_ts timestamp, pu_zone int")
              .option("maxFilesPerTrigger", 4).parquet(f"{a.landing}/hour=*/part-*.parquet")
              .filter(F.col("pu_zone").between(1, 263)))
hourly = (trips.withWatermark("pickup_ts", "90 minutes")
               .groupBy("service", "pu_zone", F.window("pickup_ts", "1 hour")).count())
q = (hourly.writeStream.outputMode("append")                # a window is emitted once, after the watermark passes
           .foreachBatch(on_batch)
           .option("checkpointLocation", f"{LIVE}/_checkpoint")
           .trigger(processingTime=f"{a.trigger_sec} seconds").start())
q.awaitTermination(timeout=int(a.max_minutes * 60))
q.stop()
print("STREAM_SUMMARY " + json.dumps(dict(batches=len(log), log=log[-5:])))
spark.stop()
