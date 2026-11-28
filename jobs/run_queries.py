"""
Run every queries/*.sql file against the gold tables with Spark SQL and save each result.

Dataproc: the .sql files are shipped with `--files` (they land in the driver's working dir).
Local  : pass --queries-dir queries.

Views: zone_hour_demand, features_zone_hour, dim_zone, dim_hour, dim_holiday, forecasts, hotspots
Output: {out}/summaries/queries/<name>/ (CSV, one file each) and a QUERY_RESULT block per query on stdout.
"""
import argparse
import glob
import json
import os
import time

from pyspark.sql import SparkSession

p = argparse.ArgumentParser()
p.add_argument("--out", required=True)
p.add_argument("--queries-dir", default=".")
p.add_argument("--only", default=None, help="comma-separated query name prefixes")
p.add_argument("--master", default=None)
a = p.parse_args()

b = SparkSession.builder.appName("nyc-demand-queries")
if a.master:
    b = b.master(a.master)
spark = b.config("spark.sql.session.timeZone", "UTC").getOrCreate()

for name in ["zone_hour_demand", "features_zone_hour", "dim_zone", "dim_hour", "dim_holiday",
             "forecasts", "hotspots"]:
    try:
        spark.read.parquet(f"{a.out}/gold/{name}").createOrReplaceTempView(name)
    except Exception as e:                      # forecasts/hotspots exist only after train_model.py
        print(f"view {name} not available: {type(e).__name__}")

files = sorted(glob.glob(os.path.join(a.queries_dir, "q*.sql")))
if a.only:
    files = [f for f in files if os.path.basename(f).split("_")[0] in a.only.split(",")]
for f in files:
    name = os.path.basename(f)[:-4]
    sql = open(f).read()
    t = time.time()
    try:
        df = spark.sql(sql)
        rows = [r.asDict() for r in df.collect()]
    except Exception as e:
        print(f"QUERY_FAILED {name}: {str(e)[:500]}")
        continue
    sec = round(time.time() - t, 1)
    spark.createDataFrame(rows, df.schema).coalesce(1).write.mode("overwrite") \
         .option("header", True).csv(f"{a.out}/summaries/queries/{name}")
    print(f"QUERY_RESULT {name} rows={len(rows)} sec={sec}")
    print(json.dumps(rows, default=str))
spark.stop()
