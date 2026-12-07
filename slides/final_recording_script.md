# Final recording script (slides about 8 minutes; with demo and repo about 9.5 minutes)

Deck: `slides/Final_NYC_Demand_ZifeiQu.pptx` (11 slides). The same text is in each slide's speaker notes.
Demo: dashboard URL on slide 11. Repo: github.com/Minainsd/nyc-demand-intelligence.

**Before recording:**
- Open the dashboard once so Cloud Run is warm (the first load takes ~10 s).
- Open the repo in a second browser tab.
- Close notifications.

## Timing

| # | Slide | Time | Cumulative |
|---|---|---|---|
| 1 | Title | 0:20 | 0:20 |
| 2 | Problem | 0:45 | 1:05 |
| 3 | Data sources | 0:40 | 1:45 |
| 4 | EDA: raw data quality | 0:50 | 2:35 |
| 5 | EDA → design | 0:45 | 3:20 |
| 6 | Architecture | 0:50 | 4:10 |
| 7 | Scale and correctness | 0:50 | 5:00 |
| 8 | Model | 0:50 | 5:50 |
| 9 | Results: gains, hotspots, weather, holidays | 0:50 | 6:40 |
| 10 | Market queries | 0:35 | 7:15 |
| 11 | Conclusions | 0:40 | 7:55 |
| — | Live demo + repo (browser) | 1:30 | 9:25 |

About 35 seconds of buffer under 10 minutes. **Bold** = numbers to say out loud.

---

### 1. Title (0:20)
Hi, I'm Zifei. My project forecasts next-hour taxi and ride-hail pickups for every NYC taxi zone and flags zones that are about to get unusually busy. It processes **844 million trips** with Spark, and its forecasts have **15 to 16 percent** lower error than the best simple rule.

### 2. Problem (0:45)
The question: can historical trip records forecast next-hour pickups by zone and flag emerging hotspots?
- **Users:** fleet operators, who decide where to send idle cars, and city planners, who manage curb space.
- **Success:** beating the simple rules people already use, on a year the model never saw.
- **Why it needs a cluster:** about **280 million trips a year** and **13.8 million** zone-hour rows.

### 3. Data sources (0:40)
Three sources:
- **TLC trip records** for yellow taxis and Uber/Lyft, 2023 to 2025: 72 files, about 20 GB.
- **Hourly weather** from Open-Meteo, with no gaps.
- **US federal holidays**, computed by rule.

After cleaning we keep **99.9 percent** of trips. Everything is aggregated into one table with one row per service, zone and hour.

### 4. EDA: raw data quality (0:50)
Before building anything, I profiled the raw data with **DuckDB** on my laptop. It reads the Parquet footers over HTTPS, so all 72 files could be checked without downloading them.
- Its row count matches Spark **exactly**.
- The columns the pipeline uses have **no nulls**. Passenger count gets worse every year, so I model trip counts, not passengers.
- The schema drifts between months, so every file is cast to one schema.
- Outliers are rare but extreme, almost all in yellow: a **312,722-mile** trip, a **$325,478** fare, negative durations. Each gets a reject rule, and every reject is counted.
- A new 2025 vendor writes the dropoff time equal to the pickup time on **every** trip.

### 5. EDA → design (0:45)
Three facts about demand shaped the model:
- **Sparse:** half of yellow zone-hours have zero pickups. So the table is zero-filled, and a hotspot needs at least 10 pickups.
- **Concentrated:** **15 zones** carry half of all yellow pickups. So hotspot thresholds are set per zone.
- **Weekly:** you can see it in the heatmap. So the key features are last hour, yesterday and the same hour last week.

### 6. Architecture (0:50)
Data lands byte-for-byte in Cloud Storage. Spark on Dataproc cleans it, aggregates it, trains the model and runs the SQL queries. Results go to **MongoDB Atlas**, which serves the dashboard on **Cloud Run**. The live path replays trips hour by hour into **Spark Structured Streaming**, which writes a next-hour forecast to Atlas.

Each tool has one job: Spark for scale, Atlas for serving and search, Cloud Run for the public app, and DuckDB for EDA and a second count.

### 7. Scale and correctness (0:50)
Same Spark job, two setups. One 16 GB machine is **killed for running out of memory** at three months of data. The 3-worker cluster does a full year in **397 seconds** and all three years in about **20 minutes**. Spark aggregates on the map side, so under **1 GB** crosses the network.

Every result is checked against a second method, with zero mismatches. The checks also caught a real bug: the new vendor's trips were being thrown away. I fixed the rule, recovered **530,000 trips** and re-ran everything.

### 8. Model (0:50)
Gradient-boosted trees in Spark MLlib, using only past information. Trained on 2023 to September 2024, tested on **all of 2025**. On the test year:
- The error is **13.2** pickups per zone-hour for Uber/Lyft and **3.9** for yellow taxis.
- That is **15 to 16 percent** lower than the strongest simple rule, and over **30 percent** lower than "same as last hour".
- One caveat: linear regression has a lower RMSE for Uber/Lyft, so the trees miss more on a few very busy hours.

### 9. Results: gains, hotspots, weather, holidays (0:50)
- The model helps most at **turning points**: overnight and in the early-morning ramp-up.
- **Hotspots** are harder. A flagged hotspot is real about **half** the time, but only **11 to 18 percent** of hotspots are caught an hour ahead.
- **Rain** adds **10 percent** to Uber/Lyft in Manhattan, but weather does not improve a one-hour forecast.
- **Holidays** are where simple rules break; the model stays stable.

### 10. Market queries (0:35)
After the January 2025 congestion toll, Uber/Lyft pickups fell about **4 percent** in Manhattan's core and grew **4 percent** elsewhere. Yellow taxis are regaining share, from **26 to 32 percent** of Manhattan pickups. The excerpt is query 6: a self-join that compares each holiday with the same weekday one and two weeks around it. All seven queries run on the gold table in **under 20 seconds** each. These are associations, not causal estimates.

### 11. Conclusions (0:40)
- Next-hour pickups: **yes**, clearly better than simple rules on an unseen year.
- Hotspots: **partly**.
- What drives the forecast is each zone's usual level for that hour, corrected by the last hour.
- It needs a cluster.

Limitations: pickups are not total demand, and the live feed is a replay. Now a quick look at the dashboard and the repository.

### Live demo + repo (1:30) — switch to the browser
1. **Live forecast tab (15 s):** "The streaming job's outputs, read from Atlas: the newest hour, next-hour forecasts and predicted hotspots."
2. **Zone explorer (30 s):** type `Times` (Atlas Search autocomplete) → Times Sq → pick **2025-12-31**. "The evening drops to zero for the ball drop."
3. **Hotspots tab (15 s):** "This ranking is computed live by a MongoDB aggregation pipeline."
4. **Repo (30 s):** README (tools table, EDA, how to reproduce) → `notebooks/eda_duckdb.ipynb` → `queries/` → `docs/AI_USAGE.md`.

Close with: "The findings are in FINDINGS.md. Thank you."
