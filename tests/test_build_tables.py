"""
Hand-checked fixture for jobs/build_tables.py (LOCAL test, Spark local[2] — not Dataproc).

Yellow, Jan 2024 (9 rows)                                         expected
  1  01-15 08:05 -> 08:20  zone 237  1.5 mi  $10                  keep
  2  01-15 08:30 -> 08:45  zone 237  2.5 mi  $14                  keep
  3  01-15 08:59:59 -> 09:10 zone 237 0.0 mi $5                   keep (0 miles allowed; still the 08:00 hour)
  4  01-15 09:00 -> 09:15  zone 161  1.0 mi  $8                   keep (09:00 hour, other zone)
  5  2023-12-31 23:50 -> 01-01 00:10 zone 237                     pickup_outside_file_month
  6  01-15 10:00 -> 10:00  zone 237                               bad_duration (0 min)
  7  01-15 10:00 -> 10:20  zone 264                               pickup_zone_unknown
  8  01-15 10:00 -> 10:20  zone 237  -1 mi                        bad_distance
  9  pickup NULL                                                  null_timestamp
FHVHV, Jan 2024 (3 rows)
  1  01-15 08:10 -> 08:30  zone 237  3.0 mi  $20                  keep
  2  01-22 08:10 -> 08:30  zone 237  3.0 mi  $20                  keep (exactly 168 h later)
  3  01-15 08:00 -> 15:00  zone 237                               bad_duration (7 h)

Hand-computed gold values
  yellow 237 @ 01-15 08:00 : pickups 3, avg_miles (1.5+2.5+0)/3 = 1.3333, avg_fare 29/3
  yellow 237 @ 01-15 09:00 : pickups 0 (zero-filled), lag_1h = 3
  yellow 161 @ 01-15 09:00 : pickups 1
  fhvhv  237 @ 01-22 08:00 : pickups 1, lag_1h 0, lag_168h 1
  grid rows = 2 services x 263 zones x 744 hours (31 days) = 391,344
"""
import json
import os
import shutil
import time

os.environ["TZ"] = "UTC"   # PySpark converts Python datetimes with the process time zone; match the job (UTC)
time.tzset()
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parents[1]
T = pd.Timestamp


def ts(s):
    return None if s is None else T(s)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    base = tmp_path_factory.mktemp("fx")
    raw, out = base / "raw", base / "out"
    (raw / "yellow/2024").mkdir(parents=True)
    (raw / "fhvhv/2024").mkdir(parents=True)
    shutil.copy(ROOT / "data/raw/taxi_zone_lookup.csv", raw / "taxi_zone_lookup.csv")

    y = [  # pickup, dropoff, PU, DO, miles, fare
        ("2024-01-15 08:05", "2024-01-15 08:20", 237, 236, 1.5, 10.0),
        ("2024-01-15 08:30", "2024-01-15 08:45", 237, 236, 2.5, 14.0),
        ("2024-01-15 08:59:59", "2024-01-15 09:10", 237, 236, 0.0, 5.0),
        ("2024-01-15 09:00", "2024-01-15 09:15", 161, 236, 1.0, 8.0),
        ("2023-12-31 23:50", "2024-01-01 00:10", 237, 236, 2.0, 9.0),
        ("2024-01-15 10:00", "2024-01-15 10:00", 237, 236, 1.0, 9.0),
        ("2024-01-15 10:00", "2024-01-15 10:20", 264, 236, 1.0, 9.0),
        ("2024-01-15 10:00", "2024-01-15 10:20", 237, 236, -1.0, 9.0),
        (None, "2024-01-15 10:20", 237, 236, 1.0, 9.0),
    ]
    pd.DataFrame({
        "tpep_pickup_datetime": pd.array([ts(r[0]) for r in y], dtype="datetime64[us]"),
        "tpep_dropoff_datetime": pd.array([ts(r[1]) for r in y], dtype="datetime64[us]"),
        "PULocationID": pd.array([r[2] for r in y], dtype="int32"),
        "DOLocationID": pd.array([r[3] for r in y], dtype="int32"),
        "trip_distance": [r[4] for r in y], "fare_amount": [r[5] for r in y],
    }).to_parquet(raw / "yellow/2024/yellow_tripdata_2024-01.parquet", index=False)

    f = [
        ("2024-01-15 08:10", "2024-01-15 08:30", 237, 236, 3.0, 20.0),
        ("2024-01-22 08:10", "2024-01-22 08:30", 237, 236, 3.0, 20.0),
        ("2024-01-15 08:00", "2024-01-15 15:00", 237, 236, 3.0, 20.0),
    ]
    pd.DataFrame({
        "pickup_datetime": pd.array([ts(r[0]) for r in f], dtype="datetime64[us]"),
        "dropoff_datetime": pd.array([ts(r[1]) for r in f], dtype="datetime64[us]"),
        "PULocationID": pd.array([r[2] for r in f], dtype="int32"),
        "DOLocationID": pd.array([r[3] for r in f], dtype="int32"),
        "trip_miles": [r[4] for r in f], "base_passenger_fare": [r[5] for r in f],
    }).to_parquet(raw / "fhvhv/2024/fhvhv_tripdata_2024-01.parquet", index=False)

    res = subprocess.run([sys.executable, str(ROOT / "jobs/build_tables.py"), "--raw", str(raw),
                          "--out", str(out), "--months", "1", "--eval-start", "2024-01-22 00:00:00",
                          "--master", "local[2]"], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr[-3000:]
    report = json.loads(res.stdout.split("RUN_REPORT ", 1)[1])
    spark = SparkSession.builder.master("local[2]").config("spark.sql.session.timeZone", "UTC").getOrCreate()
    yield report, spark, out


def cell(spark, out, table, service, zone, hour):
    df = spark.read.parquet(str(out / "gold" / table))
    rows = df.filter((df.service == service) & (df.pu_zone == zone) &
                     (df.pickup_hour == T(hour).to_pydatetime())).collect()
    assert len(rows) == 1, f"expected exactly one row for {service}/{zone}/{hour}, got {len(rows)}"
    return rows[0]


def test_quality_counts(run):
    report, _, _ = run
    q = {(r["service"], r["reason"]): r["count"] for r in report["quality"]}
    assert q == {
        ("yellow", "kept"): 4, ("yellow", "pickup_outside_file_month"): 1, ("yellow", "bad_duration"): 1,
        ("yellow", "pickup_zone_unknown"): 1, ("yellow", "bad_distance"): 1, ("yellow", "null_timestamp"): 1,
        ("fhvhv", "kept"): 2, ("fhvhv", "bad_duration"): 1,
    }
    assert report["counts"]["raw_rows"] == 12 and report["counts"]["clean_rows"] == 6


def test_grid_is_dense(run):
    report, _, _ = run
    assert report["counts"]["zone_hour_rows"] == 2 * 263 * 744 == report["counts"]["grid_expected"]


def test_hand_checked_cells(run):
    _, spark, out = run
    r = cell(spark, out, "zone_hour_demand", "yellow", 237, "2024-01-15 08:00")
    assert r.pickups == 3
    assert r.avg_miles == pytest.approx(4.0 / 3)
    assert r.avg_fare == pytest.approx(29.0 / 3)
    assert cell(spark, out, "zone_hour_demand", "yellow", 237, "2024-01-15 09:00").pickups == 0
    assert cell(spark, out, "zone_hour_demand", "yellow", 161, "2024-01-15 09:00").pickups == 1


def test_lags(run):
    _, spark, out = run
    assert cell(spark, out, "features_zone_hour", "yellow", 237, "2024-01-15 09:00").lag_1h == 3
    r = cell(spark, out, "features_zone_hour", "fhvhv", 237, "2024-01-22 08:00")
    assert (r.pickups, r.lag_1h, r.lag_168h) == (1, 0, 1)


def test_totals_preserved(run):
    _, spark, out = run
    df = spark.read.parquet(str(out / "gold/zone_hour_demand"))
    tot = {r.service: r["sum(pickups)"] for r in df.groupBy("service").sum("pickups").collect()}
    assert tot == {"yellow": 4, "fhvhv": 2}
