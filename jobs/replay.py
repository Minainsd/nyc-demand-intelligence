"""
Simulated live feed for jobs/stream_forecast.py: copy real trips from silver into the landing
folder one hour at a time (one Parquet file per hour per service), sleeping between hours.
TLC has no real-time API, so replaying recorded trips is the honest way to drive the stream.

    ... replay.py --out gs://.../final --landing gs://.../final/landing \
        --start "2025-12-24 00:00:00" --hours 12 --sleep-sec 30
"""
import argparse
import time
from datetime import datetime, timedelta

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

p = argparse.ArgumentParser()
p.add_argument("--out", required=True)
p.add_argument("--landing", required=True)
p.add_argument("--start", required=True)
p.add_argument("--hours", type=int, default=12)
p.add_argument("--sleep-sec", type=float, default=30)
p.add_argument("--master", default=None)
a = p.parse_args()
b = SparkSession.builder.appName("nyc-demand-replay")
if a.master:
    b = b.master(a.master)
spark = b.config("spark.sql.session.timeZone", "UTC").getOrCreate()

t0 = datetime.fromisoformat(a.start)
# hours + 2 so the watermark (90 min) passes the last replayed hour and it gets emitted
end = t0 + timedelta(hours=a.hours + 2)
src = (spark.read.parquet(f"{a.out}/silver/trips_clean")
            .filter((F.col("src_year") == t0.year) & (F.col("src_month") == t0.month))
            .filter((F.col("pickup_ts") >= F.lit(str(t0)).cast("timestamp"))
                    & (F.col("pickup_ts") < F.lit(str(end)).cast("timestamp")))
            .select("service", "pickup_ts", "pu_zone").cache())
for h in range(a.hours + 2):
    lo = t0 + timedelta(hours=h)
    part = src.filter((F.col("pickup_ts") >= F.lit(str(lo)).cast("timestamp"))
                      & (F.col("pickup_ts") < F.lit(str(lo + timedelta(hours=1))).cast("timestamp")))
    part.coalesce(1).write.mode("overwrite").parquet(f"{a.landing}/hour={lo:%Y%m%d%H}")
    print(f"REPLAY wrote {lo} rows={part.count()}", flush=True)
    time.sleep(a.sleep_sec)
spark.stop()
