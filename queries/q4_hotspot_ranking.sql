-- Q4. Which zones are hotspots most often in 2025, and does the model see them coming?
--     Hotspot = pickups > zone's same-hour mean of the previous 8 weeks + 2 sigma, and >= 10.
SELECT h.service, z.borough, z.zone_name,
       SUM(IF(h.hotspot_actual, 1, 0))                     AS hotspot_hours,
       SUM(IF(h.hotspot_actual AND h.hotspot_pred, 1, 0))  AS caught_by_model,
       ROUND(100 * SUM(IF(h.hotspot_actual AND h.hotspot_pred, 1, 0))
             / SUM(IF(h.hotspot_actual, 1, 0)), 1)          AS recall_pct,
       ROUND(AVG(IF(h.hotspot_actual, h.pickups / h.ref_mean, NULL)), 2) AS avg_x_normal
FROM hotspots h JOIN dim_zone z ON h.pu_zone = z.zone_id
GROUP BY h.service, z.borough, z.zone_name
HAVING SUM(IF(h.hotspot_actual, 1, 0)) > 0
ORDER BY hotspot_hours DESC LIMIT 20
