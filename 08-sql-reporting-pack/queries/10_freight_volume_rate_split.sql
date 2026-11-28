-- 10  Freight split into tonnes moved and rate paid, by carrier
--
-- Question:  Freight cost rose through the second half. Was that more tonnage or
--            a higher rate per tonne, and on which carrier?
-- Technique: the same two factor split as query 09, over a window partitioned by
--            carrier, plus a cumulative rate effect so the fuel surcharge shows
--            as a running cost rather than one month's noise.
-- Note:      each lane runs with one carrier here, so the carrier is the lane.
--            On this data every month comes out volume led, and that is the
--            finding, not a flaw: tonnage moves every month while a rate change
--            happens once and then stays. So the month a rate step lands is
--            worth a flag of its own, and the cumulative rate column is what
--            actually belongs in the forecast, because that cost repeats every
--            month from the step onward whether anybody notices or not.

WITH freight AS (
    SELECT v.vendor_name AS carrier,
           v.city AS lane_hub,
           c.month_index,
           c.month,
           SUM(s.quantity) AS tonnes,
           SUM(s.amount) AS freight_cost,
           SUM(s.amount) / SUM(s.quantity) AS rate_per_tonne
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    JOIN dim_vendor v ON v.vendor_key = s.vendor_key
    JOIN dim_account a ON a.account_key = s.account_key
    WHERE a.account = '6100'
    GROUP BY v.vendor_name, v.city, c.month_index, c.month
),
split AS (
    SELECT carrier,
           lane_hub,
           month_index,
           month,
           tonnes,
           freight_cost,
           rate_per_tonne,
           freight_cost - LAG(freight_cost) OVER w AS change_rs,
           (tonnes - LAG(tonnes) OVER w) * LAG(rate_per_tonne) OVER w AS volume_effect,
           tonnes * (rate_per_tonne - LAG(rate_per_tonne) OVER w) AS rate_effect
    FROM freight
    WINDOW w AS (PARTITION BY carrier ORDER BY month_index)
)
SELECT carrier,
       lane_hub,
       month,
       ROUND(tonnes, 1) AS tonnes,
       ROUND(rate_per_tonne, 2) AS rate_per_tonne_rs,
       ROUND(freight_cost, 2) AS freight_rs,
       ROUND(change_rs, 2) AS change_rs,
       ROUND(volume_effect, 2) AS volume_effect_rs,
       ROUND(rate_effect, 2) AS rate_effect_rs,
       ROUND(SUM(COALESCE(rate_effect, 0)) OVER (PARTITION BY carrier
                                                 ORDER BY month_index
                                                 ROWS BETWEEN UNBOUNDED PRECEDING
                                                          AND CURRENT ROW), 2)
           AS cumulative_rate_effect_rs,
       CASE WHEN rate_effect IS NULL THEN 'Opening month'
            WHEN ABS(rate_effect) > ABS(COALESCE(volume_effect, 0))
            THEN 'Rate led' ELSE 'Volume led' END AS larger_effect,
       CASE WHEN rate_effect IS NULL THEN 'Opening month'
            WHEN ABS(rate_effect) > 0.01 * freight_cost
            THEN 'Rate step landed this month, it repeats from here'
            WHEN ABS(volume_effect) > 0.01 * freight_cost THEN 'Tonnage moved'
            ELSE 'Flat month' END AS event
FROM split
ORDER BY carrier, month_index;
