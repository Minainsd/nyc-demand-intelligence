# Final recording script (target about 10–11 minutes)

Deck: `slides/Final_NYC_Demand_ZifeiQu.pptx` (19 slides).
Demo: dashboard URL on slide 18. Repo: github.com/Minainsd/nyc-demand-intelligence.

**Before recording:**
- Open the dashboard once so Cloud Run is warm (the first load takes ~10 s).
- Open the repo in a second browser tab.
- Close notifications.

**Bold** = numbers to say out loud. Times are cumulative.

---

### 1. Title (0:00–0:25)
Hi, I'm Zifei. My project forecasts next-hour taxi and ride-hail pickups for every NYC taxi zone and flags demand hotspots. It processes **844 million trips** on a Spark cluster, its forecasts are **15 to 16 percent** more accurate than the best simple rule, and it runs end to end on **three cloud platforms**.

### 2. Problem (0:25–1:05)
The question: can historical trip records forecast next-hour pickups by zone and flag emerging hotspots?

The users are fleet operators and city planners deciding where cars and curb space are needed. Success means beating the simple rules people already use, like "same as last hour", on a year the model never saw.

It's a big-data problem: about **280 million trips a year**, and **13.8 million** zone-hour points to model.

### 3. Approach (1:05–1:30)
Four steps:
1. Collect three years of trips plus weather and holidays, untouched.
2. Aggregate to one row per service, zone and hour.
3. Train and test a Spark MLlib model against simple rules.
4. Serve the results in MongoDB Atlas and a dashboard, with streaming updates.

Throughout, every step is checked on a small hand-computed sample before it runs at scale.

### 4. Data sources (1:30–2:00)
Three sources:
- **TLC trip records** for yellow taxis and Uber/Lyft, 2023 to 2025: 72 files, about 20 GB.
- **Hourly weather** from Open-Meteo, with no gaps.
- **US federal holidays**, computed by rule.

We keep **99.9%** of trips after cleaning.

### 5. EDA: missing values and schema (2:00–2:35)
Before building anything, I profiled the raw data with **DuckDB** on my laptop. DuckDB reads the Parquet file footers over HTTPS, so all 72 files could be checked without downloading 20 GB.
- First check: DuckDB counts **843,752,700** raw trips, exactly what Spark counted on the cluster.
- The columns my pipeline uses (time, zone, distance, fare) have **zero** nulls. The nulls are in columns I don't use. Yellow `passenger_count` goes from **2%** missing to **28%** in 2025, so I model trip counts, not passengers.
- The schema also drifts between months: integer sizes, a renamed column, a new 2025 fee. So every file is cast to one schema before the files are combined.

### 6. EDA: outliers (2:35–3:05)
Outliers are rare, and almost all of them are in yellow: a **312,000-mile** trip, negative durations, a **$325,000** fare. Each one becomes an explicit reject rule, and every rejected trip is counted. A separate DuckDB version of the same rules keeps exactly the same number of trips as Spark: difference **zero**.

### 7. EDA to design (3:05–3:45)
Three facts about demand shaped the model:
- It's **sparse**: half of yellow zone-hours have zero pickups. So the table is zero-filled, and a hotspot needs at least 10 pickups.
- It's **concentrated**: half of yellow pickups come from **15 zones**; Uber/Lyft needs **57**. So hotspot thresholds are set per zone, never city-wide.
- It's **weekly**: commute peaks on weekdays, late nights on Friday and Saturday. So the key features are last hour, yesterday and the same hour last week.

### 8. Architecture (3:45–4:25)
Data lands byte-for-byte in Cloud Storage. Spark on Dataproc cleans it, aggregates it and trains the model, writing silver and gold tables back to storage. Results go to **MongoDB Atlas**, which serves the dashboard on **Cloud Run**. The live path is **Spark Structured Streaming**: it counts arriving trips per hour and writes a next-hour forecast to Atlas.

### 9. Layers (4:25–4:55)
Every table has one grain and one key. The core table has one row per service, zone and hour: **13.8 million** rows. The shuffle key is service, zone and hour. Spark pre-aggregates on the map side, so under **1 GB** crosses the network instead of 844 million trips.

### 10. Big data (4:55–5:25)
Same Spark job, two setups. A single 16 GB machine is **killed for running out of memory** at three months or more; I confirmed that in the system log. The 3-worker cluster does a full year in **397 seconds** and all three years in about **20 minutes**.

### 11. Validation and the data bug (5:25–6:00)
Every result is checked: hand-computed test fixtures, zero mismatches against pandas, zero mismatches between Spark and MongoDB on **192,000** zone-days, and live forecasts that match batch forecasts. The checks also caught a real bug. The new 2025 vendor writes dropoff = pickup, so I changed the rule, recovered **530,000 trips** and re-ran everything.

### 12. Model (6:00–6:25)
A gradient-boosted tree model in Spark MLlib. Every feature comes from the past. Training runs from 2023 to September 2024, validation is the last quarter of 2024, and the test is **all of 2025**.

### 13. Result (6:25–7:00)
On 2025 the error is **13.2 pickups** per zone-hour for Uber/Lyft and **4.0** for yellow. That's **15 to 16% lower** than the strongest simple rule and over **30% lower** than "same as last hour". One caveat: linear regression has a lower RMSE for Uber/Lyft, so the tree model misses more on a few very busy zone-hours.

### 14. Where it helps (7:00–7:30)
The model helps most at **turning points**: overnight and the early-morning ramp-up. Rain adds **10%** to Uber/Lyft in Manhattan, but weather doesn't improve a one-hour forecast, because the last hour already reflects the rain. Holidays are where simple rules break; the model stays stable.

### 15. Hotspots (7:30–7:55)
A flagged hotspot is real about **half** the time, but only **11 to 18%** of hotspots are caught in advance. For example, Times Square drops to zero after 6 PM on New Year's Eve for the ball drop. Past demand can't predict that.

### 16. Market (7:55–8:20)
After the January 2025 congestion toll, Uber/Lyft fell about **4%** in Manhattan's core and grew **4%** elsewhere. Yellow taxis are regaining share, from **26% to 32%** of Manhattan pickups. These are associations, not causal estimates.

### 17. Conclusions (8:20–8:50)
- Next-hour pickups: **yes**, better than simple rules on an unseen year.
- Hotspots: **partly**.
- What matters most: each zone's usual level at that hour, corrected by the last hour.
- It needs a cluster.

Limitations: pickups aren't total demand, the live feed is a replay, and the free Atlas tier holds a recent window.

### 18. Live demo (8:50–10:05) — switch to the browser
1. **Live forecast tab:** "These are the streaming job's outputs, read from Atlas: the newest hour, next-hour forecasts and predicted hotspots."
2. **Zone explorer:** type `Times` (Atlas Search autocomplete) → Times Sq → pick **2025-12-31**. "The evening drops to zero for the ball drop."
3. **Hotspots tab:** "This ranking is computed live by a MongoDB aggregation pipeline."
4. **Model & scale tab:** point at the bar chart and at the single-node vs cluster table.

### 19. Repo walk-through (10:05–10:45) — switch to GitHub
Scroll the README: who it's for, the tools table, the EDA section, how to reproduce. Then click:
- `notebooks/eda_duckdb.ipynb`
- `queries/`
- `jobs/`
- `CLAUDE.md` and `docs/AI_USAGE.md`: "these are the rules I used to control the AI assistant; every paid cloud step was approved by me."

Close with: "The findings are in FINDINGS.md. Thank you."
