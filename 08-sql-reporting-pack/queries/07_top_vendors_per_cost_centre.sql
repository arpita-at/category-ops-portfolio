-- 07  The three biggest vendors inside each cost centre
--
-- Question:  Where is a single cost centre leaning hard on one vendor?
-- Technique: ROW_NUMBER() OVER (PARTITION BY ... ORDER BY ...) to rank inside a
--            group, with SUM() OVER (PARTITION BY ...) for the group total, so
--            the rank and the share come out of the same pass.
-- Note:      ROW_NUMBER and not RANK. A tie here is meaningless and RANK would
--            return four rows under a WHERE rank <= 3, which breaks a Power BI
--            visual that expects three.

WITH cost_centre_vendor AS (
    SELECT cc.cost_centre_name,
           cc.owner,
           v.vendor_name,
           v.spend_category,
           SUM(s.amount) AS spend,
           COUNT(*) AS txn_count
    FROM fact_spend s
    JOIN dim_cost_centre cc ON cc.cost_centre_key = s.cost_centre_key
    JOIN dim_vendor v ON v.vendor_key = s.vendor_key
    GROUP BY cc.cost_centre_name, cc.owner, v.vendor_name, v.spend_category
),
ranked AS (
    SELECT cost_centre_name,
           owner,
           vendor_name,
           spend_category,
           spend,
           txn_count,
           ROW_NUMBER() OVER (PARTITION BY cost_centre_name ORDER BY spend DESC)
               AS rank_in_cost_centre,
           SUM(spend) OVER (PARTITION BY cost_centre_name) AS cost_centre_spend,
           COUNT(*) OVER (PARTITION BY cost_centre_name) AS vendors_used
    FROM cost_centre_vendor
)
SELECT cost_centre_name,
       owner,
       rank_in_cost_centre,
       vendor_name,
       spend_category,
       txn_count,
       ROUND(spend, 2) AS spend_rs,
       ROUND(100.0 * spend / cost_centre_spend, 1) AS pct_of_cost_centre_spend,
       vendors_used,
       CASE WHEN rank_in_cost_centre = 1 AND 100.0 * spend / cost_centre_spend >= 50
            THEN 'Over half the cost centre sits with one vendor'
            ELSE '' END AS concentration_note
FROM ranked
WHERE rank_in_cost_centre <= 3
ORDER BY cost_centre_name, rank_in_cost_centre;
