"""
Ingest: copy TLC monthly Parquet files from the public TLC CDN into GCS raw/ (byte-for-byte, unmodified).
Runs as a Dataproc PySpark job: each file is one Spark task, so the downloads run in parallel on the workers.

usage: ingest.py --dest gs://bucket/final/raw --year 2024 --months 1-12 --services yellow,fhvhv
"""
import argparse
import json
import subprocess

from pyspark.sql import SparkSession

CDN = "https://d37ci6vzurychx.cloudfront.net/trip-data"
PREFIX = {"yellow": "yellow_tripdata", "fhvhv": "fhvhv_tripdata"}

p = argparse.ArgumentParser()
p.add_argument("--dest", required=True)
p.add_argument("--year", type=int, default=2024)
p.add_argument("--months", default="1-12")
p.add_argument("--services", default="yellow,fhvhv")
a = p.parse_args()
lo, hi = (a.months.split("-") + [a.months])[:2]
files = [(s, f"{PREFIX[s]}_{a.year}-{m:02d}.parquet")
         for s in a.services.split(",") for m in range(int(lo), int(hi) + 1)]


def copy(item):
    service, name = item
    dst = f"{a.dest}/{service}/{a.year}/{name}"
    # Spark tasks run as 'yarn' with a read-only HOME; give gcloud a writable config dir.
    cmd = f"set -o pipefail; export CLOUDSDK_CONFIG=$(mktemp -d); curl -sfL {CDN}/{name} | gcloud storage cp - {dst} && gcloud storage ls -l {dst}"
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    size = int(r.stdout.split()[0]) if r.returncode == 0 and r.stdout.strip() else -1
    return dict(file=name, service=service, bytes=size, ok=r.returncode == 0, err=r.stderr[-300:])


spark = SparkSession.builder.appName("tlc-ingest").getOrCreate()
res = spark.sparkContext.parallelize(files, len(files)).map(copy).collect()
for r in res:
    print("INGEST", json.dumps(r))
print("INGEST_TOTAL_GB", round(sum(r["bytes"] for r in res if r["ok"]) / 1e9, 2),
      "files_ok", sum(r["ok"] for r in res), "of", len(res))
spark.stop()
