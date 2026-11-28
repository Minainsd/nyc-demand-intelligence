-- Q1. Did Manhattan's congestion pricing (toll from 2025-01-05) shift pickups between yellow taxis
--     and ride-hail?  Year-over-year change, Jan 5 - Dec 31 of 2025 vs the same dates of 2024,
--     inside vs outside Manhattan's core (TLC "Yellow Zone" = Manhattan below ~96th St; a proxy
--     for the toll zone, which is below 60th St).  Difference-in-differences style comparison.
WITH tagged AS (
  SELECT d.service, year(d.pickup_hour) AS yr,
         CASE WHEN z.borough = 'Manhattan' AND z.service_zone = 'Yellow Zone'
              THEN 'Manhattan core' ELSE 'rest of NYC' END AS area,
         d.pickups
  FROM zone_hour_demand d JOIN dim_zone z ON d.pu_zone = z.zone_id
  WHERE year(d.pickup_hour) IN (2024, 2025)
    AND date_format(d.pickup_hour, 'MM-dd') >= '01-05'
), agg AS (
  SELECT service, area, SUM(IF(yr = 2024, pickups, 0)) AS pickups_2024,
                        SUM(IF(yr = 2025, pickups, 0)) AS pickups_2025
  FROM tagged GROUP BY service, area
)
SELECT service, area, pickups_2024, pickups_2025,
       ROUND(100 * (pickups_2025 - pickups_2024) / pickups_2024, 2) AS yoy_change_pct
FROM agg ORDER BY service, area
