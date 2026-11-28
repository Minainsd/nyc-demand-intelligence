"""
Why did yellow taxi data change in 2025?  (LOCAL investigation, pandas, one month per year.)

Symptoms from the Dataproc runs:
  - bad_duration rejects: ~34k in all of 2024 vs ~600k in 2025
  - yellow pickups outside Manhattan's core +51% (2025 vs 2024), outer-borough share rising
Hypothesis to test: new vendors / trip types appear in 2025 yellow files.

Compares June 2024 with June 2025 (same month, so seasonality is equal). Downloads the two
original TLC files (~60-70 MB each) into data/raw/investigate/ if absent; never modifies them.

    .venv/bin/python scripts/investigate_yellow_2025.py
"""
import json
import os
import urllib.request

import pandas as pd

CDN = "https://d37ci6vzurychx.cloudfront.net/trip-data"
DIR = "data/raw/investigate"
MONTHS = ["2024-06", "2025-06"]
VENDORS = {1: "Creative Mobile Technologies", 2: "Curb Mobility", 6: "Myle Technologies", 7: "Helix"}
COLS = ["VendorID", "tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID", "trip_distance",
        "fare_amount", "payment_type", "RatecodeID"]

zones = pd.read_csv("data/raw/taxi_zone_lookup.csv").set_index("LocationID")
core = set(zones[(zones.Borough == "Manhattan") & (zones.service_zone == "Yellow Zone")].index)
os.makedirs(DIR, exist_ok=True)
out = {}
for m in MONTHS:
    path = f"{DIR}/yellow_tripdata_{m}.parquet"
    if not os.path.exists(path):
        print("downloading", m)
        urllib.request.urlretrieve(f"{CDN}/yellow_tripdata_{m}.parquet", path)
    df = pd.read_parquet(path, columns=COLS)
    dur = (df.tpep_dropoff_datetime - df.tpep_pickup_datetime).dt.total_seconds() / 60
    df["bad_duration"] = (dur <= 0) | (dur > 360)
    df["dur_min"] = dur
    df["area"] = df.PULocationID.map(lambda z: "Manhattan core" if z in core else
                                     ("unknown zone" if z > 263 else "rest of NYC"))
    df["vendor"] = df.VendorID.map(lambda v: f"{v} {VENDORS.get(v, '?')}")
    by_v = df.groupby("vendor").agg(
        trips=("VendorID", "size"),
        bad_duration=("bad_duration", "sum"),
        median_dur_min=("dur_min", "median"),
        median_miles=("trip_distance", "median"),
        median_fare=("fare_amount", "median"),
        share_outside_core=("area", lambda a: round((a == "rest of NYC").mean() * 100, 1)),
    )
    by_v["share_of_month_%"] = (100 * by_v.trips / len(df)).round(1)
    by_area = df.groupby(["area", "vendor"]).size().unstack(fill_value=0)
    bad = df[df.bad_duration]
    bad_kind = pd.Series({"dur<=0": int((bad.dur_min <= 0).sum()), "dur>6h": int((bad.dur_min > 360).sum())})
    print(f"\n===== {m}: {len(df):,} yellow trips =====")
    print(by_v.to_string())
    print("\npickups by area x vendor:\n" + by_area.to_string())
    print("\nbad_duration breakdown:", bad_kind.to_dict(),
          "| by vendor:", bad.groupby("vendor").size().to_dict())
    if len(bad):
        print("sample bad rows:\n" + bad[["vendor", "tpep_pickup_datetime", "tpep_dropoff_datetime",
                                          "PULocationID", "trip_distance", "fare_amount"]].head(5).to_string())
    out[m] = dict(trips=len(df), by_vendor=by_v.reset_index().to_dict("records"),
                  by_area=by_area.to_dict(), bad_kind=bad_kind.to_dict())

with open("data/out/yellow_2025_investigation.json", "w") as fh:
    json.dump(out, fh, indent=1, default=str)
print("\nsaved data/out/yellow_2025_investigation.json")
