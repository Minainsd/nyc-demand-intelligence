-- Q5. Airports (JFK 132, LaGuardia 138, Newark 1): share of each service's pickups by year, and
--     the busiest hour of the day.
WITH a AS (
  SELECT service, year(pickup_hour) AS yr, pu_zone, hour_of_day, SUM(pickups) AS pickups
  FROM zone_hour_demand GROUP BY service, year(pickup_hour), pu_zone, hour_of_day
), tot AS (SELECT service, yr, SUM(pickups) AS all_pickups FROM a GROUP BY service, yr),
peak AS (
  SELECT service, yr, pu_zone, hour_of_day AS peak_hour,
         ROW_NUMBER() OVER (PARTITION BY service, yr, pu_zone ORDER BY pickups DESC) AS rk
  FROM a WHERE pu_zone IN (1, 132, 138)
)
SELECT a.service, a.yr AS year, z.zone_name AS airport, SUM(a.pickups) AS pickups,
       ROUND(100 * SUM(a.pickups) / MAX(t.all_pickups), 2) AS share_pct, MAX(p.peak_hour) AS peak_hour
FROM a JOIN tot t ON a.service = t.service AND a.yr = t.yr
       JOIN dim_zone z ON a.pu_zone = z.zone_id
       JOIN peak p ON p.service = a.service AND p.yr = a.yr AND p.pu_zone = a.pu_zone AND p.rk = 1
WHERE a.pu_zone IN (1, 132, 138)
GROUP BY a.service, a.yr, z.zone_name ORDER BY a.service, airport, year
