# Final Project plan, revised to follow the professor's feedback (due 2026-12-11)

> Updated 2026-11-27 from the professor's Week 8 feedback and the final requirements.
> **Target: everything done by 12/09.** The university may move the deadline up a day, so 12/10–12/11 is buffer only.
> Course rules (CLAUDE.md) apply to every step:
> - Explain the plan before writing code.
> - Label local tests and Dataproc results separately.
> - Validate with hand-checked samples.
> - Check that results are the same with and without a combiner.

---

## Professor's requirements → where this plan covers them

| Requirement | Where it is covered |
|---|---|
| Scale to 2023–2025, single-node vs cluster comparison | Step 1 |
| Second data source (weather / events / holidays) | Step 1: Open-Meteo hourly weather + US federal holidays |
| Live / incremental updates | Step 3: Spark Structured Streaming + live Open-Meteo forecast |
| MLlib model + Atlas serving layer | Steps 2 and 3 |
| End-to-end in the cloud, ≥ 3 course platforms | GCS + Dataproc/Spark, MongoDB Atlas, Cloud Run (Streamlit) |
| Big data (more than one computer can handle, or streaming) | Step 1 covers both: ~840M rows / ~20 GB, plus streaming |
| ≥ 5 meaty queries in the repo, shown with results | Step 4: `queries/`, Spark SQL + Mongo aggregation |
| Findings and conclusions that close the loop | Step 4: answer "can we forecast next-hour pickups and flag hotspots?" |
| Claude / agent usage documented | Step 5: `CLAUDE.md`, `.claude/skills/`, `docs/AI_USAGE.md` |
| GitHub repo + recording (10–15 min) + zip | Step 5 |

## Architecture (target)

```
TLC Parquet (CDN) ─┐                              ┌─> gold/forecasts ─┐
Open-Meteo archive ┼─> GCS raw ─> Dataproc Spark ─┤                   ├─> MongoDB Atlas ─> Cloud Run Streamlit
US holidays ───────┘   (batch: silver → gold → MLlib GBT)              │   (Atlas Search, MCP)
                                                  └─> Structured Streaming (replay landing/) ┘
Open-Meteo forecast (live) ──────────────────────────────────────────────┘
```

---

## Step 1: Scale-up + second data source (11/27–11/30) ✅ done 11/27 (details in WORKLOG)

### 1a. Schema check (local, no cost)
- `scripts/check_schemas.py`: read only the Parquet footer of each 2023 and 2025 file, and confirm the required columns and types exist in all 36 months × 2 services.

### 1b. Code changes (local, no cost)
- `jobs/build_tables.py`:
  - Replace `--year` with `--start 2023-01 --end 2025-12` so lags cross year boundaries.
  - Persist `gold/dim_zone`, `gold/dim_hour` and `gold/dim_holiday` (holiday flag, plus day-before and day-after flags).
- New `jobs/ingest_weather.py`: Open-Meteo archive (NYC, hourly temperature, precipitation, snowfall, wind) → `raw/weather/`.
  - **Checked 2026-11-27:** 2023-01-01 to 2025-12-31 returns exactly 26,304 hours with 0 nulls. Free, no API key.
  - Join it onto `dim_hour` (one city-wide value per hour; documented as a limitation).
- Tests: add a cross-year trip and hand-check its `lag_168h`; hand-check the holiday and weather joins.
- **Done when:** pytest passes locally.

### 1c. Run on Dataproc (costs money, ask first)
- `YEAR=2023 ingest`, then `YEAR=2025 ingest`. Then build all 3 years.
- **Hard checks:**
  - gold row count = 2 × 263 × 26,304 = **13,835,904**
  - raw − rejected = clean
  - total pickups = clean trips
- **Big-data evidence:** run the same 2024 job on a single-node cluster and on a 3-worker cluster. Capture time, shuffle, spill and peak memory from the Spark UI (`scripts/collect_metrics.py`).

## Step 2: MLlib model (11/30–12/02)
- Features:
  - lags 1 / 2 / 24 / 168 h, 4-week same-hour mean
  - hour, day of week, month, holiday flags
  - **weather**
  - zone target encoding (training period only)
  - `after_congestion_pricing` flag (from 2025-01-05)
- Time split:
  - train 2023-01 to 2024-09
  - validation 2024-10 to 2024-12
  - test all of 2025
- Models: GBTRegressor as the main model, compared with LinearRegression.
  - Report MAE and RMSE overall, and broken out by service, borough and hour.
  - Compare against the 3 baselines.
  - **Ablation: with vs without weather.** This answers whether the second source helps.
- Hotspots: actual or predicted > the zone's same-hour mean over the last 4 weeks + 2σ. Validate the rule with a hand-checked test.
- Save the model to `gs://…/final/models/gbt_v1`.

## Step 3: Live/incremental + Atlas serving layer (12/02–12/05)
- **Streaming (Spark Structured Streaming on Dataproc):**
  - `scripts/replay.py` writes the last few days of 2025-12 trips into `gs://…/landing/` in hourly batches. This simulates live arrival: TLC publishes monthly with a ~2-month lag, and the recording will say so.
  - `jobs/stream_forecast.py`:
    - file source → 1-hour window with watermark → update zone-hour counts
    - load the GBT model in `foreachBatch` → predict the next hour
    - flag hotspots → upsert into Atlas
- Live weather: fetch the next few hours from the Open-Meteo forecast API in each micro-batch and use it as a feature.
- **Atlas (M0, 512 MB):**
  - `zones` (263), with an Atlas Search autocomplete index
  - `zone_daily` (one document per zone-day, 24 hours embedded)
  - `forecasts` (2025 test period + streaming output)
  - `hotspots`
  - Measure the size with 1 month of data first.
- Cross-check: daily pickups per zone, computed with Spark SQL vs a Mongo aggregation. Expect 0 differences.
- MCP: read-only MongoDB MCP; record 3 natural-language questions.

## Step 4: Dashboard + queries + findings (12/05–12/07)
- `app/streamlit_app.py`, deployed to **Cloud Run** (public URL; min instances = 0, so it costs almost nothing when idle):
  - zone search → actual vs predicted
  - hotspot map
  - model metrics + big-data evidence
- `queries/`: at least 5 meaty queries. Each file contains the query text + saved results (CSV / markdown). Candidates:
  1. Congestion pricing effect: yellow vs HVFHV change in Manhattan CBD zones, 2025 vs 2024 (same weeks)
  2. Rain effect: pickup change by borough and hour for rainy vs dry hours
  3. Model vs baseline error by hour and by borough: where the model gains most
  4. Weekly hotspot frequency ranking (Mongo aggregation)
  5. Airport (JFK / LGA / EWR) pickup share and peak hours, year over year
  6. Holiday effect: holiday vs normal day, same weekday
- Findings: answer the opening question directly. Can we forecast next-hour pickups (how much better than baseline)? Can we flag hotspots? Which external signals help?

## Step 5: Repo, documentation, recording (12/07–12/09)
- New GitHub repo with only `Final Project/` contents (data / .env / credentials excluded):
  - README: problem → architecture diagram → how to reproduce → results
  - `CLAUDE.md` + `.claude/skills/*.md` + `docs/AI_USAGE.md`: how Claude was directed, what rules it followed, what it got wrong and was corrected on
- Final deck (extend `build_deck.js`), story order:
  1. problem
  2. approach
  3. data sources
  4. architecture
  5. layers + model
  6. analysis
  7. conclusions
  8. demo
  9. repo walkthrough
- Recording: 10–12 minutes. Then the zip.
- After grades: delete the GCS `final/` data and the Cloud Run service.

## Cost estimate
- Dataproc: ~$1/hour × ~10–12 hours (3-year build, single-node comparison, training, streaming demo) ≈ **$10–15**
- GCS: ~25 GB ≈ $0.5/month
- Cloud Run: ≈ $0 when idle
- Atlas M0: free
- Every cluster gets `--max-idle 30m` and is deleted right after use.

## Risks
| Risk | Response |
|---|---|
| 3-year build OOM / too slow | Add workers (quota 32 vCPU); shuffle partitions 400; write silver per year |
| Model doesn't beat last-hour | Report it honestly; focus on holidays / rain / night; predict the change instead |
| Atlas 512 MB too small | Load only 2025, or only HVFHV |
| Streaming hard to debug | Fall back to trigger(availableNow) incremental batches, which still count as incremental |
| Short on time | Priority: model > Atlas + Cloud Run end-to-end > queries / findings > streaming > MCP |
