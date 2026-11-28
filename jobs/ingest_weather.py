"""
Second data source: hourly NYC weather from the Open-Meteo historical archive (ERA5-based,
free, no API key). One city-wide series (Central Park coordinates), local wall-clock hours,
the same convention TLC uses for pickup times, so it joins 1:1 onto the hour spine.

Output CSV columns: weather_hour (YYYY-MM-DD HH:00), temp_c, precip_mm, snow_cm, wind_kmh

    .venv/bin/python jobs/ingest_weather.py --start 2023-01-01 --end 2025-12-31 \
        --out data/raw/weather/nyc_weather_hourly.csv
    gcloud storage cp data/raw/weather/nyc_weather_hourly.csv gs://.../final/raw/weather/

Small (26k rows), so it runs on the laptop; Spark only reads the result.
"""
import argparse
import csv
import json
import os
import urllib.parse
import urllib.request

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
LAT, LON = 40.7812, -73.9665        # Central Park
VARS = {"temperature_2m": "temp_c", "precipitation": "precip_mm",
        "snowfall": "snow_cm", "wind_speed_10m": "wind_kmh"}


def fetch(start, end):
    q = urllib.parse.urlencode(dict(latitude=LAT, longitude=LON, start_date=start, end_date=end,
                                    hourly=",".join(VARS), timezone="America/New_York"))
    with urllib.request.urlopen(f"{ARCHIVE}?{q}", timeout=120) as r:
        return json.load(r)["hourly"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2023-01-01")
    p.add_argument("--end", default="2025-12-31")
    p.add_argument("--out", default="data/raw/weather/nyc_weather_hourly.csv")
    a = p.parse_args()
    h = fetch(a.start, a.end)
    times = h["time"]
    assert len(times) == len(set(times)), "duplicate wall-clock hours in the weather series"
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    nulls = {v: 0 for v in VARS.values()}
    with open(a.out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["weather_hour", *VARS.values()])
        for i, t in enumerate(times):
            vals = [h[k][i] for k in VARS]
            for k, v in zip(VARS.values(), vals):
                nulls[k] += v is None
            w.writerow([t.replace("T", " "), *vals])
    print(json.dumps(dict(rows=len(times), first=times[0], last=times[-1], nulls=nulls, out=a.out)))


if __name__ == "__main__":
    main()
