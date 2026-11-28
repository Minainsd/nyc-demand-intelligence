# NYC Urban Mobility Demand Intelligence — instructions for Claude Code

Final project for ADSP 32030 (Scalable Data Systems). Claude Code was used as a pair programmer;
these are the standing rules it worked under. They are checked in so the instructor can see how
the agent was controlled.

## Project
- Forecast next-hour pickups per NYC taxi zone (yellow taxi + HVFHV) and flag demand hotspots.
- Code: `jobs/` (Spark jobs), `scripts/` (runners, loaders), `tests/`, `queries/`, `app/`, `slides/`.
- Data is never committed: `data/` is git-ignored; raw data lives in GCS.

## Rules
- Explain the plan before editing code. Show and explain code changes.
- Never modify original input files (TLC Parquet in `raw/` is copied byte-for-byte).
- Validate every transformation with a small hand-checked fixture (`tests/`) before running at scale.
- Check results are identical with and without a combiner; explain the shuffle key.
- Always label results as **local** (Spark local mode on the laptop) or **Dataproc** (cluster).
- Ask before anything that costs money (creating clusters, Cloud Run deploys). Delete clusters after
  each run (`--max-idle 30m` as a safety net).
- Never print, paste or commit credentials. Atlas URI lives only in `.env` (git-ignored).
- When reporting "done", state what was verified and what was not.

## Environment
- GCP project `project-87dfb9d5-1269-40d5-a17`, region `us-east1`; always pass `--project`.
- Dataproc 2.2 (Spark 3.5) needs `--public-ip-address` to reach the TLC CDN.
- Local: `.venv` (Python 3.12, pyspark 3.5.3). Tests set `TZ=UTC` and `PYSPARK_PYTHON`.
