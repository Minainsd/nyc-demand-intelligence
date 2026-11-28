"""
Hand-checked fixture for jobs/build_tables.py (LOCAL test, Spark local[2] — not Dataproc).

Yellow, Jan 2024 (9 rows)                                         expected
  1  01-15 08:05 -> 08:20  zone 237  1.5 mi  $10                  keep
  2  01-15 08:30 -> 08:45  zone 237  2.5 mi  $14                  keep
  3  01-15 08:59:59 -> 09:10 zone 237 0.0 mi $5                   keep (0 miles allowed; still the 08:00 hour)
  4  01-15 09:00 -> 09:15  zone 161  1.0 mi  $8                   keep (09:00 hour, other zone)
  5  2023-12-31 23:50 -> 01-01 00:10 zone 237                     pickup_outside_file_month
  6  01-15 10:00 -> 10:00  zone 237  0 mi                         bad_duration (0 min, no distance)
  7  01-15 10:00 -> 10:20  zone 264                               pickup_zone_unknown
  8  01-15 10:00 -> 10:20  zone 237  -1 mi                        bad_distance
  9  pickup NULL                                                  null_timestamp
 10  01-15 11:30 -> 11:30  zone 161  2.0 mi  $12                  kept_no_dropoff_time (Helix-style:
                                                                  0 min but real distance + fare)
FHVHV, Jan 2024 (4 rows)
  1  01-15 08:10 -> 08:30  zone 237  3.0 mi  $20                  keep
  2  01-22 08:10 -> 08:30  zone 237  3.0 mi  $20                  keep (exactly 168 h later)
  3  01-15 08:00 -> 15:00  zone 237                               bad_duration (7 h)
  4  01-07 23:40 -> 23:55  zone 237                               keep (168 h after Dec row 1)
Dec 2023 files (cross-year lag check; run covers --start 2023-12 --end 2024-01)
  yellow 1  12-25 12:00 -> 12:20 zone 161                         keep (Christmas)
  fhvhv  1  12-31 23:30 -> 23:50 zone 237                         keep
Weather fixture: only 2024-01-15 08:00 (temp 1.5, precip 2.0 mm) and 09:00 (temp 2.0, precip 0.0)

Hand-computed gold values
  yellow 237 @ 01-15 08:00 : pickups 3, avg_miles (1.5+2.5+0)/3 = 1.3333, avg_fare 29/3
  yellow 237 @ 01-15 09:00 : pickups 0 (zero-filled), lag_1h = 3
  yellow 161 @ 01-15 09:00 : pickups 1
  fhvhv  237 @ 01-22 08:00 : pickups 1, lag_1h 0, lag_168h 1,
                             same_hour_mean_4w = (1 + 0 + 0 + 0) / 4 = 0.25  (01-15, 01-08, 01-01, 12-25)
  fhvhv  237 @ 01-07 23:00 : pickups 1, lag_168h 1  <- looks back into 2023-12 (cross-year)
  yellow 237 @ 01-15 10:00 : lag_2h = 3 (the 08:00 hour)
  grid rows = 2 services x 263 zones x 1,488 hours (Dec 744 + Jan 744) = 782,688
  holidays in range: 2023-12-25, 2024-01-01, 2024-01-15 (MLK) -> 72 holiday hours;
  2024-01-14 is the day before MLK, 2024-01-16 the day after
  01-15 08:00 weather: precip 2.0 mm -> is_rain; 2 of 1,488 hours have weather
"""
import json
import sys
import os
import shutil
import time

os.environ["PYSPARK_PYTHON"] = sys.executable   # worker Python = venv Python (local only)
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
    for d in ("yellow/2023", "yellow/2024", "fhvhv/2023", "fhvhv/2024"):
        (raw / d).mkdir(parents=True)
    shutil.copy(ROOT / "data/raw/taxi_zone_lookup.csv", raw / "taxi_zone_lookup.csv")
    wx = base / "weather.csv"
    wx.write_text("weather_hour,temp_c,precip_mm,snow_cm,wind_kmh\n"
                  "2024-01-15 08:00,1.5,2.0,0.0,12.0\n2024-01-15 09:00,2.0,0.0,0.0,10.0\n")

    def yellow_file(rows, path):
        pd.DataFrame({
            "tpep_pickup_datetime": pd.array([ts(r[0]) for r in rows], dtype="datetime64[us]"),
            "tpep_dropoff_datetime": pd.array([ts(r[1]) for r in rows], dtype="datetime64[us]"),
            "PULocationID": pd.array([r[2] for r in rows], dtype="int32"),
            "DOLocationID": pd.array([r[3] for r in rows], dtype="int32"),
            "trip_distance": [r[4] for r in rows], "fare_amount": [r[5] for r in rows],
        }).to_parquet(path, index=False)

    def fhvhv_file(rows, path):
        pd.DataFrame({
            "pickup_datetime": pd.array([ts(r[0]) for r in rows], dtype="datetime64[us]"),
            "dropoff_datetime": pd.array([ts(r[1]) for r in rows], dtype="datetime64[us]"),
            "PULocationID": pd.array([r[2] for r in rows], dtype="int64"),   # 2023 files use int64
            "DOLocationID": pd.array([r[3] for r in rows], dtype="int64"),
            "trip_miles": [r[4] for r in rows], "base_passenger_fare": [r[5] for r in rows],
        }).to_parquet(path, index=False)

    yellow_file([("2023-12-25 12:00", "2023-12-25 12:20", 161, 236, 1.0, 8.0)],
                raw / "yellow/2023/yellow_tripdata_2023-12.parquet")
    fhvhv_file([("2023-12-31 23:30", "2023-12-31 23:50", 237, 236, 3.0, 20.0)],
               raw / "fhvhv/2023/fhvhv_tripdata_2023-12.parquet")

    y = [  # pickup, dropoff, PU, DO, miles, fare
        ("2024-01-15 08:05", "2024-01-15 08:20", 237, 236, 1.5, 10.0),
        ("2024-01-15 08:30", "2024-01-15 08:45", 237, 236, 2.5, 14.0),
        ("2024-01-15 08:59:59", "2024-01-15 09:10", 237, 236, 0.0, 5.0),
        ("2024-01-15 09:00", "2024-01-15 09:15", 161, 236, 1.0, 8.0),
        ("2023-12-31 23:50", "2024-01-01 00:10", 237, 236, 2.0, 9.0),
        ("2024-01-15 10:00", "2024-01-15 10:00", 237, 236, 0.0, 9.0),
        ("2024-01-15 10:00", "2024-01-15 10:20", 264, 236, 1.0, 9.0),
        ("2024-01-15 10:00", "2024-01-15 10:20", 237, 236, -1.0, 9.0),
        (None, "2024-01-15 10:20", 237, 236, 1.0, 9.0),
        ("2024-01-15 11:30", "2024-01-15 11:30", 161, 236, 2.0, 12.0),
    ]
    yellow_file(y, raw / "yellow/2024/yellow_tripdata_2024-01.parquet")

    f = [
        ("2024-01-15 08:10", "2024-01-15 08:30", 237, 236, 3.0, 20.0),
        ("2024-01-22 08:10", "2024-01-22 08:30", 237, 236, 3.0, 20.0),
        ("2024-01-15 08:00", "2024-01-15 15:00", 237, 236, 3.0, 20.0),
        ("2024-01-07 23:40", "2024-01-07 23:55", 237, 236, 3.0, 20.0),
    ]
    fhvhv_file(f, raw / "fhvhv/2024/fhvhv_tripdata_2024-01.parquet")

    res = subprocess.run([sys.executable, str(ROOT / "jobs/build_tables.py"), "--raw", str(raw),
                          "--out", str(out), "--start", "2023-12", "--end", "2024-01",
                          "--weather", str(wx), "--eval-start", "2024-01-22 00:00:00",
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
        ("yellow", "kept"): 5, ("yellow", "pickup_outside_file_month"): 1, ("yellow", "bad_duration"): 1,
        ("yellow", "pickup_zone_unknown"): 1, ("yellow", "bad_distance"): 1, ("yellow", "null_timestamp"): 1,
        ("yellow", "kept_no_dropoff_time"): 1,
        ("fhvhv", "kept"): 4, ("fhvhv", "bad_duration"): 1,
    }
    assert report["counts"]["raw_rows"] == 16 and report["counts"]["clean_rows"] == 10


def test_grid_is_dense(run):
    report, _, _ = run
    assert report["counts"]["hours"] == 744 + 744
    assert report["counts"]["zone_hour_rows"] == 2 * 263 * 1488 == report["counts"]["grid_expected"]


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
    assert r.same_hour_mean_4w == pytest.approx(0.25)
    assert cell(spark, out, "features_zone_hour", "yellow", 237, "2024-01-15 10:00").lag_2h == 3


def test_lag_crosses_year_boundary(run):
    _, spark, out = run
    r = cell(spark, out, "features_zone_hour", "fhvhv", 237, "2024-01-07 23:00")
    assert (r.pickups, r.lag_168h) == (1, 1)


def test_holidays_and_weather(run):
    report, spark, out = run
    assert report["counts"]["holiday_hours"] == 3 * 24
    assert report["counts"]["hours_with_weather"] == 2
    h = spark.read.parquet(str(out / "gold/dim_hour"))
    flags = {r.date.isoformat(): (r.is_holiday, r.is_day_before_holiday, r.is_day_after_holiday)
             for r in h.filter(h.hour_of_day == 0).collect()}
    assert flags["2024-01-15"] == (True, False, False)
    assert flags["2024-01-14"] == (False, True, False)
    assert flags["2024-01-16"] == (False, False, True)
    assert flags["2023-12-25"][0] and flags["2024-01-01"][0] and not flags["2024-01-10"][0]
    r = cell(spark, out, "features_zone_hour", "yellow", 237, "2024-01-15 08:00")
    assert (r.is_holiday, r.precip_mm, r.temp_c, r.is_rain) == (True, 2.0, 1.5, True)
    r = cell(spark, out, "features_zone_hour", "yellow", 237, "2024-01-15 09:00")
    assert r.is_rain is False
    assert cell(spark, out, "features_zone_hour", "yellow", 237, "2024-01-15 10:00").temp_c is None


def test_totals_preserved(run):
    _, spark, out = run
    df = spark.read.parquet(str(out / "gold/zone_hour_demand"))
    tot = {r.service: r["sum(pickups)"] for r in df.groupBy("service").sum("pickups").collect()}
    assert tot == {"yellow": 6, "fhvhv": 4}


def test_dropoff_missing_trip_is_kept_without_duration(run):
    _, spark, out = run
    r = cell(spark, out, "zone_hour_demand", "yellow", 161, "2024-01-15 11:00")
    assert r.pickups == 1 and r.avg_miles == 2.0 and r.avg_duration_min is None
