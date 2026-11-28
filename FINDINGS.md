# Findings and conclusions

**Question.** Can historical NYC taxi and ride-hail trip records forecast next-hour pickups by
taxi zone and flag emerging demand hotspots?

**Short answer.** Yes, for the forecast: a Spark MLlib gradient-boosted tree model predicts
next-hour pickups for all 263 zones clearly better than every naive rule, including the
strongest one. Only partly, for hotspots: when the model flags a hotspot it is right about half
the time, but it catches only 11–18% of them in advance. Most surges are driven by events
(holidays, closures, weather shocks) that past demand alone does not anticipate.

All numbers come from the Dataproc runs on 2023-01 … 2025-12 (843.8M raw trips, 842.9M after
cleaning). Model metrics are on a held-out test year (all of 2025) that the model never saw.

---

## 1. Forecasting next-hour pickups

Test set: every service × zone × hour of 2025 (4.6M rows). Trained on 2023-01-29 … 2024-09-30,
with 2024 Q4 used for validation. MAE is in pickups per zone-hour.

| Model | HVFHV MAE (mean 105.7) | Yellow MAE (mean 21.1) |
|---|---|---|
| **GBT, all features (MLlib)** | **13.22** | **3.95** |
| GBT, no weather features | 13.15 | 3.94 |
| Linear regression (MLlib) | 13.58 | 4.25 |
| 4-week same-hour mean (strongest naive rule) | 15.58 | 4.70 |
| Same hour last week | 18.20 | 5.34 |
| Last hour | 20.57 | 5.74 |
| Same hour yesterday | 25.41 | 6.71 |

- **The model beats the strongest naive rule by 15% (HVFHV) and 16% (yellow)**, and the
  Week 8 baselines (last hour / yesterday / last week) by 26–48%.
- **Where it helps most:** turning points. Against "last hour", the gain is 40–68% between
  midnight and 8 AM, when demand ramps up or down fast. It is only 3–27% from noon to 10 PM,
  when demand is flatter and last hour is already a good guess (`queries/q3`).
- **What the model relies on:** the 4-week same-hour mean carries 80% of the GBT's feature
  importance, followed by last hour (4%) and hour of day (3%). The model essentially learns
  *"the usual level for this zone at this hour, corrected by what is happening right now"*.
- **Caveat (RMSE):** for HVFHV, linear regression has a lower RMSE than GBT (25.1 vs 28.3). GBT
  makes smaller typical errors, but larger ones on a few very busy zone-hours. A deeper model or
  a log-scale target could address this.

## 2. Did the second data source help?

The professor asked for more than lags. We added **hourly weather** (Open-Meteo, 26,304 hours, no
gaps) and **US federal holidays**, including the day before and after.

- **Weather does not improve next-hour forecasts.** The GBT with and without weather is within
  0.07 MAE overall. In rainy hours it helps HVFHV slightly (15.80 vs 15.88).
- **Weather does change demand** (`queries/q2`). Rain raises HVFHV pickups by 10% in
  Manhattan and 7% in Brooklyn, while yellow taxis stay flat (Bronx −12.5%). The reason it
  does not help the forecast: by the time we predict hour *t*, the rain has already shown up in
  hour *t−1*'s demand. Weather would matter more for forecasts several hours ahead.
- **Holidays matter a lot.** On holidays, "same hour last week" fails badly (HVFHV MAE 32.9),
  while the GBT stays at 16.6. Daily demand on Christmas is −27% for HVFHV and **−58% for
  yellow**; Thanksgiving −11% / −47%; July 4th −16% / −43% (`queries/q6`). Yellow demand is far
  more holiday-sensitive, consistent with more commuter and business riders.

## 3. Hotspots

Hotspot = pickups above the zone's same-hour mean over the previous 8 weeks + 2σ, and ≥ 10
pickups (rule validated by a hand-checked test).

| 2025 | Actual hotspot zone-hours | Precision of predicted hotspots | Recall |
|---|---|---|---|
| HVFHV | 171,057 | 49% | 18% |
| Yellow | 64,974 | 53% | 11% |

- HVFHV hotspots cluster in residential Queens and Brooklyn (Corona, Elmhurst, East New York,
  Bushwick). The model catches 13–47% of these.
- Yellow hotspots are in upper Manhattan, Harlem and Astoria, typically 2–3× the usual level, and
  the model catches only 4–12% (`queries/q4`).
- **Example of what history cannot predict.** Times Square HVFHV pickups on 2025-12-31 collapse
  to near zero after 6 PM (the area is closed for the ball drop), while citywide demand that day
  is the highest of the year's last week. Demand moves to neighbouring zones. Anticipating that
  needs an events feed, not more lags.

**Conclusion:** the system is useful for flagging "this zone will be unusually busy next hour"
with roughly even odds. It is not a reliable early-warning system for most surges.

## 4. What the data shows about the market (2023–2025)

- **Congestion pricing (toll from 2025-01-05)** (`queries/q1`, 2025 vs 2024 for the same dates;
  Manhattan core = TLC Yellow Zone, a proxy for the tolled area):
  - HVFHV pickups fell 3.9% in Manhattan's core and rose 4.3% in the rest of NYC, a gap of
    about 8 points consistent with the per-trip surcharge.
  - Yellow taxis grew in both: core +13.5%, rest of NYC +52%.
  - These are associations, not causal estimates.
- **Yellow taxis are regaining share:** 26.4% → 28.1% → 31.7% of Manhattan pickups
  (2023 → 2025). Outer-borough yellow pickups grow fast from a tiny base (Brooklyn 0.5% → 2.6%)
  (`queries/q7`).
  - In June 2025 the established vendors' share of trips outside the core rose from 13% to 19%.
    This is a real shift, not a data artefact.
- **Airports** (`queries/q5`): yellow's JFK share falls (5.3% → 4.2%) while HVFHV's LaGuardia
  share rises (1.9% → 2.0%). Yellow airport pickups peak mid-afternoon (2–4 PM); HVFHV peaks late
  evening (10–11 PM).
- HVFHV is 85% of all trips and has a weekday 8 AM commute peak. Yellow peaks at 6 PM.

## 5. Data quality finding: a broken timestamp in 2025

The quality report showed yellow "bad duration" rejects jumping from about 34k (2024) to about
640k (3 years incl. 2025).

Tracing it to the raw files: a new 2025 vendor (**VendorID 7, "Helix"**) records
**dropoff time = pickup time on every trip**, while distance and fare are normal. That is
67,573 trips in June 2025 alone.

We changed the cleaning rule: zero duration *with* a distance and a fare is kept, with duration
set to null. That recovered **529,619 real trips** (about 1.6% of 2025 yellow, mostly in
Manhattan's core), and we re-ran the whole pipeline. The fix raised the yellow congestion-pricing
estimate for the core from +12.1% to +13.5%; model accuracy was essentially unchanged.

## 6. Scale: why this needs a cluster

Same Spark job, Dataproc 2.2, default settings:

| Input | 1 machine (4 vCPU, 16 GB) | 1 master + 3 workers |
|---|---|---|
| 1 month | 164 s | – |
| 3 / 6 / 12 months | killed by the OS (out of memory) | 12 months: 397 s |
| 3 years, 844M trips | – | 1,177 s |

The 3-year run reads 78 GB across stages and spills 4.1 GB to disk. Thanks to map-side partial
aggregation (the combiner), only 0.9 GB crosses the shuffle, versus 844M raw trips.

## 7. Limitations

- **Pickups are completed trips, not demand.** Unmet requests are not in TLC data.
- **Weather is a single city-wide series** (Central Park). Neighbourhood showers are invisible.
- **The live feed is a replay.** TLC publishes monthly with a ~2-month lag, so the streaming demo
  replays recorded December 2025 trips through Spark Structured Streaming. The forecasting path
  is real; the data source is simulated.
  - When two hours complete in the same micro-batch, only the newest hour is forecast.
- **The serving layer holds a recent window.** Atlas free tier = 512 MB shared, so it holds
  zone_daily for 2025 and forecasts/hotspots for 2025 Q4. The full history stays in GCS/Spark.
- The single-node comparison uses default settings. A tuned single node might finish slowly.
- Congestion-pricing and market-share results are descriptive; no causal design.

## 8. If we continued

1. Add an events feed (NYC permitted events, sports and concert schedules) for hotspot recall.
2. Forecast 3–6 hours ahead, where weather forecasts should start to help.
3. Model log-pickups or use per-borough models to reduce large-zone errors (RMSE).
4. Forecast every completed hour in a micro-batch, and replace the replay with the TLC API if a
   near-real-time feed becomes available.
