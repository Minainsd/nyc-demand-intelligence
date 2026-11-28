"""
Step 1a: before scaling to 2023-2025, confirm that every monthly TLC file has the columns
build_tables.py needs, with castable types.

Reads only each file's Parquet footer via HTTP range requests (a few KB per file), so
nothing is downloaded in full. Local, read-only, no cost.

    .venv/bin/python scripts/check_schemas.py --years 2023,2024,2025
"""
import argparse
import io
import json
import urllib.request

import pyarrow.parquet as pq

CDN = "https://d37ci6vzurychx.cloudfront.net/trip-data"
NEEDED = {
    "yellow": ["tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID", "DOLocationID",
               "trip_distance", "fare_amount"],
    "fhvhv": ["pickup_datetime", "dropoff_datetime", "PULocationID", "DOLocationID",
              "trip_miles", "base_passenger_fare"],
}
PREFIX = {"yellow": "yellow_tripdata", "fhvhv": "fhvhv_tripdata"}


class HTTPRangeFile(io.RawIOBase):
    """Minimal seekable file over HTTP; pyarrow only needs seek/tell/read for the footer."""

    def __init__(self, url):
        self.url, self.pos = url, 0
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req) as r:
            self.size = int(r.headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        if n == 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}"})
        with urllib.request.urlopen(req) as r:
            data = r.read()
        self.pos += len(data)
        return data

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--years", default="2023,2025")
    p.add_argument("--out", default="data/out/schema_check.json")
    a = p.parse_args()
    rows, problems = [], []
    for year in [int(y) for y in a.years.split(",")]:
        for svc, cols in NEEDED.items():
            for m in range(1, 13):
                name = f"{PREFIX[svc]}_{year}-{m:02d}.parquet"
                f = HTTPRangeFile(f"{CDN}/{name}")
                schema = pq.ParquetFile(f).schema_arrow
                types = {c: str(schema.field(c).type) for c in cols if c in schema.names}
                missing = [c for c in cols if c not in schema.names]
                rows.append(dict(file=name, bytes=f.size, rows=pq.ParquetFile(f).metadata.num_rows,
                                 types=types, missing=missing,
                                 extra=sorted(set(schema.names) - set(cols))))
                if missing:
                    problems.append((name, missing))
                print(f"{name:34s} {f.size/1e6:8.1f} MB  rows={rows[-1]['rows']:>11,}  "
                      f"missing={missing or '-'}")
    # Distinct type signatures per service: the job casts every column, so differences are
    # fine as long as each is a timestamp / integer / floating type.
    for svc in NEEDED:
        sigs = {json.dumps(r["types"], sort_keys=True) for r in rows if r["file"].startswith(PREFIX[svc])}
        print(f"\n{svc}: {len(sigs)} distinct type signature(s)")
        for s in sigs:
            print("  ", s)
    with open(a.out, "w") as fh:
        json.dump(rows, fh, indent=1)
    print(f"\n{len(rows)} files checked, {len(problems)} with missing columns -> {a.out}")
    print("total rows:", f"{sum(r['rows'] for r in rows):,}", " total GB:", round(sum(r['bytes'] for r in rows) / 1e9, 2))


if __name__ == "__main__":
    main()
