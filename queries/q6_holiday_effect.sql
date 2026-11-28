-- Q6. Holiday effect: daily pickups on each federal holiday vs the average of the same weekday in
--     the 4 surrounding weeks (2 before, 2 after) — why "same hour last week" fails on holidays.
WITH daily AS (
  SELECT d.service, h.date, h.dow, h.holiday_name, SUM(d.pickups) AS pickups
  FROM zone_hour_demand d JOIN dim_hour h ON d.pickup_hour = h.pickup_hour
  GROUP BY d.service, h.date, h.dow, h.holiday_name
), ref AS (
  SELECT x.service, x.date, x.holiday_name, x.pickups,
         AVG(y.pickups) AS normal_same_weekday
  FROM daily x JOIN daily y
    ON x.service = y.service AND y.holiday_name IS NULL
   AND datediff(y.date, x.date) IN (-14, -7, 7, 14)
  WHERE x.holiday_name IS NOT NULL
  GROUP BY x.service, x.date, x.holiday_name, x.pickups
)
SELECT service, holiday_name, COUNT(*) AS n_days,
       ROUND(AVG(100 * (pickups / normal_same_weekday - 1)), 1) AS vs_normal_pct
FROM ref GROUP BY service, holiday_name ORDER BY service, vs_normal_pct
