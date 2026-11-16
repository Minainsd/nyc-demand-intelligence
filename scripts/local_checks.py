"""
LOCAL checks on real data (Jan 2024 Yellow, Spark local[*] on the Mac — NOT Dataproc).

1. Independent re-implementation in pandas of the cleaning + (zone, hour) count; must equal the
   Spark gold table zone_hour_demand cell-for-cell.
2. Combiner check: same (zone, hour) counts via RDD reduceByKey (map-side combine) and
   groupByKey (no combine). Results must be identical; shuffle bytes show what the combiner saves.

usage: python scripts/local_checks.py <raw_dir> <spark_out_dir>
"""
import json
import os
import sys
import time
import urllib.request

os.environ["TZ"] = "UTC"
time.tzset()

import pandas as pd
from pyspark.sql import SparkSession, functions as F

raw, out = sys.argv[1], sys.argv[2]
src = f"{raw}/yellow/2024/yellow_tripdata_2024-01.parquet"
result = {}

# ---------- 1. pandas, written independently of the Spark job ----------
p = pd.read_parquet(src, columns=["tpep_pickup_datetime", "tpep_dropoff_datetime",
                                  "PULocationID", "trip_distance"])
dur = (p.tpep_dropoff_datetime - p.tpep_pickup_datetime).dt.total_seconds() / 60
keep = (p.tpep_pickup_datetime.notna() & p.tpep_dropoff_datetime.notna()
        & (p.tpep_pickup_datetime.dt.year == 2024) & (p.tpep_pickup_datetime.dt.month == 1)
        & p.PULocationID.between(1, 263)
        & (dur > 0) & (dur <= 360)
        & p.trip_distance.between(0, 200))
pc = (p[keep].assign(hour=p.tpep_pickup_datetime.dt.floor("h"))
      .groupby(["PULocationID", "hour"]).size().rename("pandas").reset_index())
result["pandas_raw_rows"] = len(p)
result["pandas_clean_rows"] = int(keep.sum())

spark = (SparkSession.builder.master("local[*]").appName("local-checks")
         .config("spark.sql.session.timeZone", "UTC").getOrCreate())
g = (spark.read.parquet(f"{out}/gold/zone_hour_demand")
     .filter((F.col("service") == "yellow") & (F.col("pickups") > 0))
     .select(F.col("pu_zone").alias("PULocationID"), F.col("pickup_hour").alias("hour"),
             F.col("pickups").alias("spark")).toPandas())
m = pc.merge(g, on=["PULocationID", "hour"], how="outer")
result["cells_compared"] = len(m)
result["cells_mismatched"] = int((m.pandas.fillna(-1) != m.spark.fillna(-1)).sum())
result["pandas_total"] = int(pc.pandas.sum())
result["spark_total"] = int(g.spark.sum())

# ---------- 2. with vs without combiner ----------
clean = spark.read.parquet(f"{out}/silver/trips_clean").filter(F.col("service") == "yellow")
pairs = clean.select("pu_zone", "pickup_hour").rdd.map(lambda r: ((r[0], r[1]), 1))
sc = spark.sparkContext


def shuffle_bytes(job_group):
    """Sum shuffle-write bytes of the stages in a job group, via the local Spark UI REST API."""
    base = sc.uiWebUrl + f"/api/v1/applications/{sc.applicationId}"
    jobs = json.load(urllib.request.urlopen(base + "/jobs"))
    stage_ids = {s for j in jobs if j.get("jobGroup") == job_group for s in j["stageIds"]}
    stages = json.load(urllib.request.urlopen(base + "/stages"))
    return sum(s["shuffleWriteBytes"] for s in stages if s["stageId"] in stage_ids)


sc.setJobGroup("with_combiner", "reduceByKey")
t = time.time()
with_c = dict(pairs.reduceByKey(lambda a, b: a + b).collect())
result["with_combiner_sec"] = round(time.time() - t, 1)
sc.setJobGroup("without_combiner", "groupByKey")
t = time.time()
without_c = dict(pairs.groupByKey().mapValues(len).collect())
result["without_combiner_sec"] = round(time.time() - t, 1)
time.sleep(2)  # let the UI listener catch up
result["with_combiner_shuffle_MB"] = round(shuffle_bytes("with_combiner") / 1e6, 2)
result["without_combiner_shuffle_MB"] = round(shuffle_bytes("without_combiner") / 1e6, 2)
result["combiner_results_identical"] = with_c == without_c
result["combiner_keys"] = len(with_c)
result["combiner_total"] = sum(with_c.values())

print(json.dumps(result, indent=1))
spark.stop()
