# Week 8 check-in: speaker script (about 5–6 minutes)

> About 2–4 sentences per slide. **Bold** marks the numbers to say out loud. Slides 9–11 can be shortened if time is tight.

---

**1. Title**
Hi, I'm Zifei. My project is NYC Urban Mobility Demand Intelligence: forecasting next-hour pickups for each NYC taxi zone. So far I've processed **280 million trips** from 2024 on the course Dataproc cluster and turned them into a zone-by-hour table of **4.6 million rows**, in about **six and a half minutes**.

**2. Question and status**
The question: can historical taxi and ride-hail records forecast next-hour pickups by zone and flag demand hotspots? The users are fleet and city planners. The data model, the 2024 pipeline, EDA and validation are done. The forecasting model and the MongoDB serving layer come next.

**3. Data model: four layers**
Data moves through four layers. **Raw** is the TLC Parquet files in GCS, never modified. **Silver** is one row per cleaned trip. **Gold** is one row per service, zone and hour. That's the modelling table, about fifty times smaller than raw. **Serving**, in MongoDB, is planned and will hold only summaries and forecasts, never trips.

**4. Grain and key**
Every table has one grain and one key. The important one is `zone_hour_demand`, keyed by **service, pickup zone and pickup hour**. That is also my forecast target. The grey rows are designed but not built yet.

**5. Why this model is sufficient**
Three design choices. First, the grid is **zero-filled**: an hour with no pickups is a row with 0, not a missing row. Without that, "168 rows back" would not mean "one week back", and the lag features would be wrong. Second, the shuffle key is (service, zone, hour). Spark pre-aggregates on the map side, so only partial counts cross the shuffle, not 280 million trips. I checked that results are identical with and without the combiner. Third, Spark runs in UTC, so daylight-saving changes create no gaps or duplicate hours.

**6. Pipeline**
The pipeline is five Spark steps: parallel ingest, cleaning with five reject rules, aggregation onto the full grid, lag features at 1 hour, 24 hours and 1 week, and baseline evaluation. All of 2024 ran on one master plus three workers.

**7. Validation**
I don't trust it until it's checked. Locally, a **12-trip hand-computed fixture** passes 5 of 5 tests. On January yellow taxi data, Spark matches an independent pandas implementation with **0 mismatches in 76,000 cells**. On the actual Dataproc run, all 24 file sizes match TLC, and the gold row count equals **2 × 263 × 8,784** exactly.

**8. Data quality**
We keep **99.93%** of trips. Yellow loses most rows to unknown pickup zones. Ride-hail is very clean. One caveat: pickups are completed trips, not total demand.

**9. Weekly volume**
Ride-hail is **85%** of all trips and steady through the year. The dips are holidays: New Year, July 4th, Thanksgiving, Christmas.

**10. Hourly rhythm**
The two services behave differently. On weekdays, ride-hail peaks at **8 AM** for the commute, and yellow taxis peak at **6 PM**. On weekends both run late into the night. So hour and weekday must be model features.

**11. Top zones**
Yellow taxis are concentrated: the top 10 zones, mostly Manhattan and the airports, carry **38%** of pickups. Ride-hail is spread across the city, at **13%**.

**12. Baselines**
This is my first result: the bar the model has to beat. On a December holdout, "same as last hour" is the best naive forecast, with an error of **20.5** pickups per zone-hour for ride-hail and **4.9** for yellow. In January, "same hour last week" was best instead, which tells me holidays break the weekly pattern.

**13. What isn't working**
Four gaps. Only 2024 is processed so far. Holidays break seasonality. Pickups are not true demand. And my big-data evidence is still thin. Each has a fix on the slide: run 2023 to 2025, add holiday features, state the demand limitation clearly, and compare one node against three workers with Spark UI metrics.

**14. Plan**
Next week I scale up to three years. Then I train a gradient-boosted tree model in MLlib to beat these baselines. In early December I load the results into MongoDB Atlas with search and MCP, and finish with a Streamlit dashboard showing forecasts and hotspots. Thank you, happy to take questions.

---

## Likely questions (short answers)

- **Why zero-fill?** So that a row offset equals a time offset. Otherwise lag_168h would skip back more than a week for quiet zones.
- **What crosses the shuffle?** Partial counts and partial sums per (service, zone, hour) from each partition, not raw trips. Averages travel as (sum, count) and are divided only after the shuffle.
- **Why not just use last hour?** It's strong on average but lags behind sudden changes like holidays and events. The model adds calendar context.
- **Local vs cluster?** The fixture, pandas and combiner checks ran locally in Spark local mode. All 2024 numbers came from the Dataproc run.
