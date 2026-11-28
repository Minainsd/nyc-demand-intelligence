"""
Big-data evidence: pull per-application metrics from the cluster's Spark History Server REST API
(http://<cluster>-m:18080/api/v1) and save one JSON per cluster to GCS.

Submitted as a Dataproc job so that the driver (on the master) can reach the history server
without opening any ports. ACTUAL cluster execution only.

    gcloud dataproc jobs submit pyspark jobs/collect_metrics.py --cluster C ... -- \
        --history http://C-m:18080 --out gs://.../final/metrics/C.json --label "3 workers"
"""
import argparse
import json
import subprocess
import tempfile
import urllib.request

p = argparse.ArgumentParser()
p.add_argument("--history", required=True)
p.add_argument("--out", required=True)
p.add_argument("--label", default="")
a = p.parse_args()


def get(path):
    with urllib.request.urlopen(f"{a.history}/api/v1{path}", timeout=60) as r:
        return json.load(r)


apps = []
for app in get("/applications?status=completed"):
    if app["name"] in ("collect_metrics.py",):
        continue
    att = app["attempts"][-1]
    base = f"/applications/{app['id']}" + (f"/{att['attemptId']}" if att.get("attemptId") else "")
    stages = get(f"{base}/stages")
    execs = get(f"{base}/allexecutors")
    tot = lambda k: sum(s.get(k, 0) for s in stages)
    peak_heap = max((e.get("peakMemoryMetrics", {}).get("JVMHeapMemory", 0) for e in execs), default=0)
    apps.append(dict(
        app_id=app["id"], name=app["name"], duration_sec=round(att["duration"] / 1000, 1),
        n_stages=len(stages), n_tasks=tot("numTasks"),
        executors=len([e for e in execs if e["id"] != "driver"]),
        max_cores=sum(e.get("totalCores", 0) for e in execs if e["id"] != "driver"),
        input_gb=round(tot("inputBytes") / 1e9, 3),
        shuffle_write_gb=round(tot("shuffleWriteBytes") / 1e9, 3),
        shuffle_read_gb=round(tot("shuffleReadBytes") / 1e9, 3),
        spill_memory_gb=round(tot("memoryBytesSpilled") / 1e9, 3),
        spill_disk_gb=round(tot("diskBytesSpilled") / 1e9, 3),
        executor_run_time_hours=round(tot("executorRunTime") / 3.6e6, 2),
        peak_executor_heap_gb=round(peak_heap / 1e9, 2),
        top_shuffle_stages=sorted(
            [dict(stage=s["stageId"], name=s["name"][:80], tasks=s["numTasks"],
                  shuffle_write_mb=round(s.get("shuffleWriteBytes", 0) / 1e6, 1),
                  shuffle_read_mb=round(s.get("shuffleReadBytes", 0) / 1e6, 1),
                  spill_disk_mb=round(s.get("diskBytesSpilled", 0) / 1e6, 1))
             for s in stages], key=lambda d: -d["shuffle_write_mb"])[:5],
    ))

doc = dict(label=a.label, history=a.history, applications=apps)
print("METRICS " + json.dumps(doc, indent=1))
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
    json.dump(doc, fh, indent=1)
subprocess.run(["gcloud", "storage", "cp", fh.name, a.out], check=True)
