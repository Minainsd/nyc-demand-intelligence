-- Q3. Where does the MLlib model beat the best naive baseline?  2025 test period, MAE by hour of
--     day, GBT vs "same as last hour", with the relative gain.
SELECT service, hour_of_day,
       ROUND(AVG(pickups), 2)                         AS mean_actual,
       ROUND(AVG(ABS(pickups - gbt)), 3)              AS mae_gbt,
       ROUND(AVG(ABS(pickups - lag_1h)), 3)           AS mae_last_hour,
       ROUND(100 * (1 - AVG(ABS(pickups - gbt)) / AVG(ABS(pickups - lag_1h))), 1) AS gain_pct
FROM forecasts WHERE split = 'test'
GROUP BY service, hour_of_day ORDER BY service, hour_of_day
