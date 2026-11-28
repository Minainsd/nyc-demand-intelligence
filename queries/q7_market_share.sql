-- Q7. Ride-hail vs yellow taxi market share by borough and year.
WITH b AS (
  SELECT z.borough, year(d.pickup_hour) AS yr,
         SUM(IF(d.service = 'fhvhv', d.pickups, 0))  AS hvfhv,
         SUM(IF(d.service = 'yellow', d.pickups, 0)) AS yellow
  FROM zone_hour_demand d JOIN dim_zone z ON d.pu_zone = z.zone_id
  WHERE z.borough NOT IN ('Unknown', 'N/A')
  GROUP BY z.borough, year(d.pickup_hour)
)
SELECT borough, yr AS year, hvfhv, yellow,
       ROUND(100 * yellow / (hvfhv + yellow), 2) AS yellow_share_pct
FROM b ORDER BY borough, year
