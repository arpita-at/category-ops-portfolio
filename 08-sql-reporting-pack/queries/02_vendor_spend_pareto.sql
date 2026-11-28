-- 02  Vendor spend concentration, a Pareto list
--
-- Question:  How few vendors account for 80% of the spend, and which ones?
-- Technique: a running total with SUM() OVER (ORDER BY ... ROWS BETWEEN
--            UNBOUNDED PRECEDING AND CURRENT ROW), ROW_NUMBER for the rank, and
--            SUM() OVER () for the denominator, so the whole Pareto is one pass.
-- Note:      the band test looks at the cumulative total BEFORE each vendor, not
--            after. Testing after it puts the vendor that crosses the line in the
--            tail, which is the off-by-one that makes a Pareto chart disagree
--            with the table under it.

WITH vendor_spend AS (
    SELECT v.vendor_key,
           v.vendor_name,
           v.spend_category,
           v.payment_terms_days,
           SUM(s.amount) AS spend,
           COUNT(*) AS txn_count
    FROM fact_spend s
    JOIN dim_vendor v ON v.vendor_key = s.vendor_key
    GROUP BY v.vendor_key, v.vendor_name, v.spend_category, v.payment_terms_days
),
ranked AS (
    SELECT vendor_name,
           spend_category,
           payment_terms_days,
           spend,
           txn_count,
           ROW_NUMBER() OVER (ORDER BY spend DESC) AS rank_by_spend,
           SUM(spend) OVER (ORDER BY spend DESC
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
               AS cumulative_spend,
           SUM(spend) OVER () AS total_spend,
           COUNT(*) OVER () AS vendor_count
    FROM vendor_spend
)
SELECT rank_by_spend,
       vendor_name,
       spend_category,
       payment_terms_days,
       txn_count,
       ROUND(spend, 2) AS spend_rs,
       ROUND(100.0 * spend / total_spend, 2) AS pct_of_spend,
       ROUND(100.0 * cumulative_spend / total_spend, 1) AS cumulative_pct,
       CASE WHEN cumulative_spend - spend < 0.8 * total_spend
            THEN 'Leading 80%' ELSE 'Long tail' END AS pareto_band,
       ROUND(100.0 * rank_by_spend / vendor_count, 1) AS pct_of_vendor_count
FROM ranked
ORDER BY rank_by_spend;
