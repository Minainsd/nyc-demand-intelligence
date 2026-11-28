---
name: dataproc-run
description: Run a pipeline step on the course Dataproc cluster safely — cost check, create, submit, verify, pull, delete.
---

# Running a step on Dataproc

1. **Cost check first.** Say which cluster shape and roughly how long; get the user's OK if it
   was not already approved. n2-standard-4 1+3 ≈ $1/hour.
2. Create: `./scripts/dataproc.sh create` (or `CLUSTER=nyc-single SINGLE=1 ...` for the benchmark).
3. Submit with the wrapper so logs land in `data/out/dataproc/`:
   `ingest`, `build`, `train`, `queries`, `metrics`, with `START/END/OUT` env vars.
4. **Verify before reporting** — hard identities, not eyeballing:
   - ingest: every file `ok`, byte size == TLC size (`data/out/schema_check.json`)
   - build: `zone_hour_rows == grid_expected`, raw − rejected == clean, Σpickups == clean rows
   - train: model beats or loses to baselines — report either honestly
5. `./scripts/dataproc.sh metrics` (Spark History Server → GCS JSON) **before** deleting.
6. `./scripts/dataproc.sh delete` and confirm `status` shows no clusters.
7. Label every number in the write-up as Dataproc.
