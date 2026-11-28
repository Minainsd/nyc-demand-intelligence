"""
Load the serving documents (jobs/export_serving.py output) into MongoDB Atlas, build indexes and an
Atlas Search index, then cross-check Spark vs MongoDB aggregation.

Credentials: MDB_URI (and optional MDB_DB, default nyc_demand) in Final Project/.env (git-ignored).

    .venv/bin/python scripts/load_mongo.py reset                                  # drop our 4 collections
    .venv/bin/python scripts/load_mongo.py load       --src data/out/serving      # JSON lines dir
    .venv/bin/python scripts/load_mongo.py search-index
    .venv/bin/python scripts/load_mongo.py crosscheck --src data/out/serving
    .venv/bin/python scripts/load_mongo.py stats
"""
import argparse
import csv
import glob
import json
import os
import sys
import time

from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient, ReplaceOne
from pymongo.operations import SearchIndexModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))
COLLECTIONS = ["zones", "zone_daily", "forecasts_daily", "hotspots"]
# Free Atlas M0 = 512 MB shared by every database on the cluster (data + indexes). The full export
# (3 years of zone_daily, all of 2025 forecasts/hotspots) does not fit, so the serving layer holds a
# recent window; the full history stays in GCS/Spark (gold tables, queries/results).
ZONE_DAILY_SINCE = "2025-01-01"      # zone_daily: all of 2025 (the test year)
SERVE_SINCE = "2025-10-01"           # forecasts_daily + hotspots: last quarter (dashboard + live demo)
DROP_FIELDS = {"forecasts_daily": ["last_hour"]}   # = actual shifted by one hour; recomputed in the app
INDEXES = {
    "zone_daily": [[("zone_id", ASCENDING), ("service", ASCENDING), ("date", ASCENDING)]],
    "forecasts_daily": [[("zone_id", ASCENDING), ("service", ASCENDING), ("date", ASCENDING)]],
    "hotspots": [[("date", ASCENDING), ("service", ASCENDING)]],
    "zones": [],
}


def db():
    uri = os.environ.get("MDB_URI", "").strip().strip('"').strip("'")
    if not uri or "<" in uri:
        sys.exit("MDB_URI missing or still a placeholder in Final Project/.env")
    return MongoClient(uri, serverSelectionTimeoutMS=20000)[os.environ.get("MDB_DB", "nyc_demand")]


def since(name):
    return {"zone_daily": ZONE_DAILY_SINCE, "forecasts_daily": SERVE_SINCE, "hotspots": SERVE_SINCE}.get(name)


def docs(src, name):
    lo = since(name)
    for f in sorted(glob.glob(os.path.join(src, name, "*.json"))):
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                doc = json.loads(line)
                if lo and doc["date"] < lo:          # ISO dates compare correctly as strings
                    continue
                for k in DROP_FIELDS.get(name, []):
                    doc.pop(k, None)
                yield doc


def reset(d, everything=False):
    """Drop the batch-derived collections before a reload (allowed even when writes are blocked by
    the quota). By default keeps `zones` (+ its Atlas Search index) and the streaming job's
    live_forecasts / live_status; --all drops those too."""
    names = ["zone_daily", "forecasts_daily", "hotspots"]
    if everything:
        names += ["zones", "live_forecasts", "live_status"]
    for name in names:
        d[name].drop()
    print("RESET dropped:", names)


def plan(src):
    """Count documents and JSON bytes that a load would send, without touching Atlas."""
    for name in COLLECTIONS:
        n = b = 0
        for doc in docs(src, name):
            n += 1; b += len(json.dumps(doc))
        print(f"PLAN {name}: {n} docs, ~{b / 1e6:.1f} MB JSON (since {since(name) or 'all'})")


def load(d, src, batch=2000):
    for name in COLLECTIONS:
        t, n, buf = time.time(), 0, []
        for doc in docs(src, name):
            buf.append(ReplaceOne({"_id": doc["_id"]}, doc, upsert=True))   # idempotent re-runs
            if len(buf) == batch:
                d[name].bulk_write(buf, ordered=False); n += len(buf); buf = []
        if buf:
            d[name].bulk_write(buf, ordered=False); n += len(buf)
        for keys in INDEXES.get(name, []):
            d[name].create_index(keys)
        print(f"LOAD {name}: {n} docs upserted, {d[name].estimated_document_count()} in collection, "
              f"{time.time() - t:.0f}s")


def search_index(d):
    """Atlas Search: autocomplete on zone names (dashboard search box) + borough facet."""
    model = SearchIndexModel(name="zone_search", definition={
        "mappings": {"dynamic": False, "fields": {
            "zone_name": [{"type": "autocomplete", "tokenization": "edgeGram", "minGrams": 2, "maxGrams": 15},
                          {"type": "string"}],
            "borough": [{"type": "string"}, {"type": "token"}]}}})
    existing = [i["name"] for i in d.zones.list_search_indexes()]
    if "zone_search" in existing:
        d.zones.update_search_index("zone_search", model.document["definition"])
    else:
        d.zones.create_search_index(model)
    for _ in range(60):
        st = [i for i in d.zones.list_search_indexes() if i["name"] == "zone_search"][0]
        if st.get("queryable"):
            break
        time.sleep(5)
    q = [{"$search": {"index": "zone_search", "autocomplete": {"query": "times sq", "path": "zone_name"}}},
         {"$limit": 3}, {"$project": {"_id": 0, "zone_id": 1, "zone_name": 1, "borough": 1}}]
    print("SEARCH status:", st.get("status"), "| 'times sq' ->", list(d.zones.aggregate(q)))


def crosscheck(d, src):
    """Same metric, two engines: daily pickups per service x zone x day.
    Spark: SUM(pickups) GROUP BY service, zone, date on the hourly gold table (export_serving.py).
    Mongo: $sum over the 24 embedded hourly counts in zone_daily (aggregation pipeline)."""
    spark = {}
    for f in glob.glob(os.path.join(src, "zone_daily_check", "*.csv")):
        with open(f) as fh:
            for r in csv.DictReader(fh):
                if r["date"] >= ZONE_DAILY_SINCE:      # same window as loaded into Mongo
                    spark[(r["service"], int(r["pu_zone"]), r["date"])] = int(r["spark_total"])
    pipe = [{"$project": {"_id": 0, "service": 1, "zone_id": 1, "date": 1, "mongo_total": {"$sum": "$hours"},
                          "n_hours": {"$size": "$hours"}}}]
    mongo = {(r["service"], r["zone_id"], r["date"]): (r["mongo_total"], r["n_hours"])
             for r in d.zone_daily.aggregate(pipe, allowDiskUse=True)}
    keys = set(spark) | set(mongo)
    diff = [k for k in keys if k not in spark or k not in mongo or spark[k] != mongo[k][0]]
    bad_len = sum(1 for v in mongo.values() if v[1] != 24)
    res = dict(spark_rows=len(spark), mongo_docs=len(mongo), keys_compared=len(keys), mismatches=len(diff),
               docs_without_24_hours=bad_len, spark_sum=sum(spark.values()),
               mongo_sum=sum(v[0] for v in mongo.values()), sample_mismatches=[list(k) for k in diff[:5]])
    print("CROSSCHECK", json.dumps(res))
    with open(os.path.join(ROOT, "data/out/mongo_crosscheck.json"), "w") as fh:
        json.dump(res, fh, indent=1)


def stats(d):
    s = d.command("dbStats")
    print(json.dumps({"db": s["db"], "collections": s["collections"], "objects": s["objects"],
                      "data_mb": round(s["dataSize"] / 1e6, 1), "storage_mb": round(s["storageSize"] / 1e6, 1),
                      "index_mb": round(s["indexSize"] / 1e6, 1)}))
    for name in COLLECTIONS:
        c = d.command("collStats", name)
        print(f"  {name}: {c['count']} docs, storage {c['storageSize'] / 1e6:.1f} MB, "
              f"indexes {c['totalIndexSize'] / 1e6:.1f} MB")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["plan", "reset", "load", "search-index", "crosscheck", "stats"])
    p.add_argument("--src", default=os.path.join(ROOT, "data/out/serving"))
    p.add_argument("--all", action="store_true", help="reset: also drop zones and live collections")
    a = p.parse_args()
    if a.cmd == "plan":
        plan(a.src); sys.exit()
    d = db()
    {"reset": lambda: reset(d, a.all), "load": lambda: load(d, a.src), "search-index": lambda: search_index(d),
     "crosscheck": lambda: crosscheck(d, a.src), "stats": lambda: stats(d)}[a.cmd]()
