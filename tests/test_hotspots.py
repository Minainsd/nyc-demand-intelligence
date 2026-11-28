"""
Hand-checked hotspot rule (LOCAL test, Spark local[2]).

One dense hourly series per zone, 9 weeks long. Only the same hour each week is non-zero, so
the reference window (previous 8 weeks, same hour = lags 168 h .. 1344 h) is easy to compute.

zone 1: weeks 1-8 = 10 x 8       -> mean 10, std 0  -> threshold 10   week 9 = 11 -> HOTSPOT
zone 2: weeks 1-8 = 8,12,8,12... -> mean 10, std 2  -> threshold 14   week 9 = 14 -> not (strict >)
zone 3: same history as zone 2                                          week 9 = 15 -> HOTSPOT
zone 4: weeks 1-8 = 1 x 8        -> mean 1,  std 0  -> threshold 1    week 9 = 5  -> not (< 10 pickups)
"""
import os
import sys
import time
from datetime import datetime, timedelta

os.environ["PYSPARK_PYTHON"] = sys.executable
os.environ["TZ"] = "UTC"
time.tzset()

import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "jobs"))
from train_model import hotspot_reference, is_hotspot  # noqa: E402

T0 = datetime(2024, 1, 1, 8)
HISTORY = {1: [10] * 8, 2: [8, 12] * 4, 3: [8, 12] * 4, 4: [1] * 8}
WEEK9 = {1: 11, 2: 14, 3: 15, 4: 5}


@pytest.fixture(scope="module")
def result():
    spark = SparkSession.builder.master("local[2]").config("spark.sql.session.timeZone", "UTC").getOrCreate()
    rows = []
    for z in HISTORY:
        vals = HISTORY[z] + [WEEK9[z]]
        for h in range(9 * 168):
            v = vals[h // 168] if h % 168 == 0 else 0
            rows.append(("yellow", z, T0 + timedelta(hours=h), v))
    df = spark.createDataFrame(rows, "service string, pu_zone int, pickup_hour timestamp, pickups long")
    out = (hotspot_reference(df).filter(F.col("pickup_hour") == T0 + timedelta(weeks=8))
           .withColumn("hot", is_hotspot("pickups")).collect())
    return {r.pu_zone: r for r in out}


def test_reference_mean_std(result):
    assert (result[1].ref_mean, result[1].ref_std) == (10.0, 0.0)
    assert result[2].ref_mean == 10.0 and result[2].ref_std == pytest.approx(2.0)
    assert (result[4].ref_mean, result[4].ref_std) == (1.0, 0.0)


def test_hotspot_flags(result):
    assert {z: bool(r.hot) for z, r in result.items()} == {1: True, 2: False, 3: True, 4: False}
