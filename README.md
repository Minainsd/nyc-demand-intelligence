# NYC Urban Mobility Demand Intelligence

Forecast **next-hour pickups for every NYC taxi zone** (263 zones, yellow taxi + Uber/Lyft) and
flag **demand hotspots**, from 3 years of TLC trip records (844M trips), hourly weather and US
holidays. Built on Spark (Dataproc), MongoDB Atlas and Cloud Run, with DuckDB for local EDA.

Final project for ADSP 32030 Scalable Data Systems (UChicago).

**Live dashboard:** https://nyc-demand-dashboard-875391735355.us-east1.run.app
**Findings and conclusions:** [FINDINGS.md](FINDINGS.md)

| Headline | |
|---|---|
| Trips processed | 843,752,700 raw → 842,934,781 clean (2023–2025, 72 monthly files, 19.7 GB) |
| Modelling table | 13,835,904 rows = 2 services × 263 zones × 26,304 hours, zero-filled |
| Forecast accuracy (test = all of 2025) | GBT MAE 13.2 (HVFHV) / 3.95 (yellow): 15–16% better than the strongest naive rule, 31–36% better than "last hour" |
| Scale | 1 machine: killed (out of memory) at ≥ 3 months · 3-worker cluster: full year 397 s, 3 years 1,177 s |
| Validation | hand-checked fixtures (10 tests), Spark vs pandas 0 mismatches, Spark vs MongoDB 0 mismatches in 191,990 zone-days, live vs batch forecast Δ 0.06 |

## Who it is for and what a good answer changes

- **Fleet operators (yellow taxi fleets, ride-hail driver programs).** A reliable next-hour forecast per zone tells them where
  to send idle cars before demand shows up, instead of reacting to the last hour.
- **City transportation planners (TLC, DOT).** Hotspot flags and the market queries show where curb space and
  enforcement are needed, and how demand shifted after congestion pricing.
- A good answer means beating the rules these users already use ("last hour", "same hour last week") on a year the
  model never saw. If it can't, they should keep the simple rule. The project measures exactly that.

---

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    TLC[TLC trip records<br/>yellow + HVFHV, monthly Parquet]
    WX[Open-Meteo<br/>hourly weather]
    HOL[US federal holidays<br/>rule-based]
  end
  subgraph GCP["Google Cloud (us-east1)"]
    RAW[(GCS raw/<br/>byte-for-byte copies)]
    SPARK[Dataproc · Spark 3.5<br/>clean → aggregate → features<br/>MLlib GBT · Spark SQL queries]
    SILVER[(silver/trips_clean)]
    GOLD[(gold/ zone_hour_demand,<br/>features, dims, forecasts, hotspots)]
    STREAM[Spark Structured Streaming<br/>hourly windows → next-hour forecast]
    RUN[Cloud Run<br/>Streamlit dashboard]
  end
  ATLAS[(MongoDB Atlas<br/>zone_daily · forecasts · hotspots<br/>live_forecasts · Atlas Search)]
  TLC --> RAW
  WX --> RAW
  HOL --> SPARK
  RAW --> SPARK --> SILVER --> SPARK --> GOLD
  GOLD -->|export JSON| ATLAS
  RAW -->|replayed trips| STREAM
  GOLD -->|model + history| STREAM --> ATLAS
  ATLAS --> RUN
```

**Course platforms and why each one is used**

| Tool | Role | Why this tool |
|---|---|---|
| **GCS + Dataproc (Spark)** | Batch pipeline, MLlib, Structured Streaming | 844M trips do not fit one machine (a 16 GB node is killed at ≥ 3 months); Spark spreads the shuffle over 3 workers |
| **MongoDB Atlas** | Serving layer: aggregation pipelines, Atlas Search | The dashboard reads one zone-day document (24 hours embedded) per request; Atlas Search gives zone-name autocomplete |
| **DuckDB** (local) | EDA and an independent second count | Plain SQL straight on Parquet, on a laptop, with no cluster; reads file footers over HTTPS, so all 72 raw files can be profiled without downloading 19.7 GB |
| **Cloud Run** | Public Streamlit dashboard | Containerised and scales to zero; the Atlas secret comes from Secret Manager |

## Data model

| Layer | Table | Grain (one row =) | Key |
|---|---|---|---|
| raw (GCS) | TLC monthly Parquet | one recorded trip, untouched | file |
| silver | `trips_clean` | one cleaned trip | partitioned by service / year / month |
| gold | `dim_zone` | one taxi zone (1–263) | `zone_id` |
| gold | `dim_hour` | one hour: calendar, holiday flags, weather | `pickup_hour` |
| gold | `dim_holiday` | one holiday date (actual + observed) | `holiday_date` |
| gold | `zone_hour_demand` | service × zone × hour, **zero-filled** | `(service, pu_zone, pickup_hour)` |
| gold | `features_zone_hour` | same + lags 1/2/24/168 h, 4-week mean, calendar, weather | same |
| gold | `forecasts`, `hotspots` | service × zone × hour (valid + test) | same + `model_version` |
| Atlas | `zone_daily` | service × zone × day, 24 hourly counts embedded | `"svc\|zone\|date"` |
| Atlas | `forecasts_daily`, `hotspots`, `live_forecasts`, `zones` | see `jobs/export_serving.py` | |

**Why zero-fill:** with a dense grid, "168 rows back" is exactly "one week back", so window lags
are correct.

**What crosses the shuffle:** the intermediate key is `(service, pu_zone, pickup_hour)`. Spark
aggregates map-side first (the combiner), so only partial counts/sums cross the network (0.9 GB
for 844M trips). Averages travel as (sum, count).

## Exploratory data analysis (`notebooks/eda_duckdb.ipynb`)

Local DuckDB, run before trusting the pipeline. It profiles all 72 raw files (footer statistics plus a column scan
where the footers have none), 3 sample months, and the 3-year gold table. Figures are in `figures/eda1`–`eda7`.

**Cross-checks against Spark on Dataproc:**
- raw rows 843,752,700: equal;
- cleaned counts for 3 sample months: difference 0;
- gold rows 13,835,904 and Σ pickups 842,934,781: equal.

| Finding | Design decision |
|---|---|
| The 6 columns the pipeline uses have 0 nulls. Yellow `passenger_count` nulls grow from 2% (2023) to 28% (2025) | Model trip counts, not passengers |
| Schema drift: INT32/INT64 zone ids, `Airport_fee`/`airport_fee`, new `cbd_congestion_fee` (2025) | Read each monthly file, cast to one schema, then union |
| Rare but extreme values, almost all in yellow (312,722 miles, $325,478 fare, negative durations) | Explicit reject rules; every rejected trip is counted in a quality report |
| New 2025 vendor Helix: dropoff = pickup on 100% of its trips, yet 98% have distance and fare | Keep these trips (`kept_no_dropoff_time`) and set duration to null |
| 52% of yellow zone-hours are 0, 81% are < 10 | Zero-filled grid; a hotspot also needs ≥ 10 pickups |
| Half of yellow pickups come from 15 zones; HVFHV needs 57 | Hotspot thresholds per service × zone × hour |
| Strong weekly rhythm | Lags 1 h / 24 h / 168 h and a 4-week same-hour mean |

## Repository layout

| Path | What it is |
|---|---|
| `jobs/ingest.py` | Spark job: copy 24 TLC files per year from the CDN to GCS in parallel |
| `jobs/ingest_weather.py` | Open-Meteo hourly weather → CSV (second data source) |
| `jobs/build_tables.py` | main pipeline: clean (5 reject rules + missing-dropoff rule) → silver → dims → zero-filled gold → features → baselines |
| `jobs/train_model.py` | MLlib GBT (± weather), linear regression, 4 baselines, hotspots, metrics |
| `jobs/run_queries.py` + `queries/*.sql` | 7 analysis queries in Spark SQL; results in `queries/results/` |
| `jobs/export_serving.py` | gold → MongoDB documents (+ Spark totals for the cross-check) |
| `jobs/replay.py`, `jobs/stream_forecast.py` | live path: replayed trips → Structured Streaming → forecasts → Atlas |
| `jobs/collect_metrics.py` | Spark History Server → shuffle / spill / memory per job |
| `scripts/dataproc.sh` | every cloud step: `create, ingest, weather, build, train, queries, export, stream, metrics, delete` |
| `scripts/load_mongo.py` | load Atlas, indexes, Atlas Search index, Spark-vs-Mongo cross-check |
| `scripts/deploy_cloudrun.sh` | build and deploy the dashboard (secret via Secret Manager) |
| `scripts/check_schemas.py`, `scripts/investigate_yellow_2025.py`, `scripts/local_checks.py` | data checks |
| `notebooks/eda_duckdb.ipynb`, `figures/` | EDA with DuckDB (nulls, schema drift, outliers, zone-hour distribution) and its figures |
| `slides/` | final deck (`Final_NYC_Demand_ZifeiQu.pptx`, 11 slides), its generator `build_final_deck.js`, recording script |
| `tests/` | hand-checked fixtures: pipeline rules, cross-year lags, holidays, weather, hotspot rule |
| `app/` | Streamlit dashboard + Dockerfile |
| `FINDINGS.md`, `WORKLOG.md`, `PLAN.md` | conclusions, step-by-step log of every run, plan |
| `CLAUDE.md`, `.claude/skills/`, `docs/AI_USAGE.md` | how the AI assistant was instructed and controlled |

## Reproduce from scratch

Requirements:
- a GCP project with billing
- `gcloud`
- Python 3.12
- a MongoDB Atlas cluster: copy `.env.example` to `.env` and fill in `MDB_URI`

Edit `PROJECT` in `scripts/dataproc.sh` and `scripts/deploy_cloudrun.sh`.

```bash
python3.12 -m venv .venv && .venv/bin/pip install pyspark==3.5.3 pandas pyarrow pytest setuptools pymongo python-dotenv streamlit altair duckdb matplotlib nbconvert ipykernel
.venv/bin/python -m pytest tests -q                      # local: hand-checked fixtures
.venv/bin/python scripts/check_schemas.py --years 2023,2024,2025

./scripts/dataproc.sh create                             # 1 master + 3 workers, auto-delete after 30 min idle
for y in 2023 2024 2025; do YEAR=$y ./scripts/dataproc.sh ingest; done
./scripts/dataproc.sh weather                            # Open-Meteo → GCS
./scripts/dataproc.sh build                              # 3 years, ~20 min
./scripts/dataproc.sh train                              # ~55 min
./scripts/dataproc.sh queries                            # results → queries/results/
./scripts/dataproc.sh export                             # Mongo documents → data/out/serving
.venv/bin/python scripts/load_mongo.py load
.venv/bin/python scripts/load_mongo.py search-index
.venv/bin/python scripts/load_mongo.py crosscheck        # expect 0 mismatches
./scripts/dataproc.sh stream                             # live demo, ~12 min
./scripts/dataproc.sh metrics && ./scripts/dataproc.sh delete
./scripts/deploy_cloudrun.sh                             # prints the dashboard URL
```

EDA notebook (local, about 30 s once the caches exist; the first run scans 36 raw files over HTTPS):

```bash
mkdir -p data/out/dataproc
gcloud storage cp -r gs://$PROJECT-adsp32030-east1/final/gold/zone_hour_demand data/out/dataproc/zone_hour_demand_3yr
.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 notebooks/eda_duckdb.ipynb
```

Benchmark: `CLUSTER=nyc-single SINGLE=1 ./scripts/dataproc.sh create`, then
`CLUSTER=nyc-single START=2024-01 END=2024-12 OUT=gs://…/bench/single ./scripts/dataproc.sh build`.

## Analysis queries (`queries/`)

| # | Question |
|---|---|
| q1 | Congestion pricing: change in pickups inside vs outside Manhattan's core, by service |
| q2 | Rain vs dry hours, by borough (holding hour and weekday fixed) |
| q3 | Where the model beats "last hour", by hour of day |
| q4 | Zones most often in hotspot state in 2025, and how many the model caught |
| q5 | Airport share of pickups and peak hours, by year |
| q6 | Holiday effect vs the same weekday in surrounding weeks |
| q7 | Yellow vs ride-hail market share by borough and year |

Each `.sql` file runs on the gold tables with Spark SQL. Its output is saved as CSV in
`queries/results/`. The dashboard's Hotspots tab adds a MongoDB aggregation pipeline (`$group`).

## Validation

- **Local** (Spark local mode): hand-checked fixtures cover every reject rule, hour boundaries,
  zero-filled hours, cross-year lags, holidays, the weather join, missing dropoff times and the
  hotspot threshold (`pytest`, 10 tests).
  - An independent pandas reimplementation agrees with the Spark output: 0 mismatches.
  - Results with and without a combiner are identical.
- **Dataproc:** every run checks that raw − rejected = clean, that the gold row count equals the
  grid exactly, and that Σ pickups = clean trips.
  - Spark vs MongoDB: 0 mismatches in 191,990 zone-days.
  - Streaming forecasts match the batch forecasts (mean |Δ| 0.06 pickups).

## Cost and cleanup

The whole project used about $5 of GCP credit (estimate from cluster hours; Atlas is the free
M0 tier). Clusters are deleted after each run.

After grading:
- `./scripts/deploy_cloudrun.sh delete`
- delete `gs://…-adsp32030-east1/final/`
- remove the Atlas IP rule `0.0.0.0/0` and the `nyc_demand_app` user

## Notes

- Data is not in the repo.
- **Data sources and terms:**
  - NYC TLC trip records are public data published by the NYC Taxi & Limousine Commission:
    https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
  - Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed CC BY 4.0. It is based on ERA5 reanalysis
    (Copernicus Climate Change Service).
  - Taxi zones come from the TLC zone lookup.
  - US federal holidays are computed by rule (5 U.S.C. 6103).
  - Atlas and the dashboard hold only aggregates (zone × hour / zone × day counts), never individual trips.
- Secrets live only in a git-ignored `.env` and in GCP Secret Manager.
- How Claude Code was used and controlled: [docs/AI_USAGE.md](docs/AI_USAGE.md).
