-- Q2. How does rain change demand?  For each service x borough, compare mean pickups per
--     zone-hour in rainy hours (>= 0.5 mm) vs dry hours, holding hour-of-day and weekday/weekend
--     fixed (ratio computed per cell, then averaged so the mix of hours does not bias it).
WITH cell AS (
  SELECT f.service, z.borough, f.hour_of_day, f.is_weekend,
         AVG(IF(f.is_rain, f.pickups, NULL))     AS rain_mean,
         AVG(IF(NOT f.is_rain, f.pickups, NULL)) AS dry_mean,
         SUM(IF(f.is_rain, 1, 0))                AS rain_zone_hours
  FROM features_zone_hour f JOIN dim_zone z ON f.pu_zone = z.zone_id
  WHERE z.borough NOT IN ('Unknown', 'N/A') AND f.is_rain IS NOT NULL
  GROUP BY f.service, z.borough, f.hour_of_day, f.is_weekend
)
SELECT service, borough,
       ROUND(100 * (AVG(rain_mean / dry_mean) - 1), 1) AS rain_vs_dry_pct,
       SUM(rain_zone_hours)                            AS rain_zone_hours
FROM cell WHERE dry_mean > 0.5 AND rain_mean IS NOT NULL
GROUP BY service, borough ORDER BY service, rain_vs_dry_pct DESC
