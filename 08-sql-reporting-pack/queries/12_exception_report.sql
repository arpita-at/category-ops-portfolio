-- 12  One exception list for the monthly review
--
-- Question:  Out of everything the other eleven queries found, what does a
--            reviewer actually have to act on this month, in one list, worst
--            first?
-- Technique: three unrelated tests reduced to one shape and stacked with
--            UNION ALL, each branch reusing the shared params CTE. The ORDER BY
--            sits once at the end, over the whole compound select.
-- Note:      this is the only query in the pack that a manager would read. The
--            other eleven are how it was built, and they exist so that every row
--            here can be traced back to the arithmetic that produced it.

WITH params AS (
    SELECT 9 AS asof_month,
           500000.0 AS threshold_rs,
           0.05 AS threshold_pct,
           9.0 AS vendor_share_pct
),
-- 1. material adverse variance against budget
actual AS (
    SELECT s.cost_centre_key, s.account_key, SUM(s.amount) AS actual_amount
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    CROSS JOIN params p
    WHERE c.month_index <= p.asof_month
    GROUP BY s.cost_centre_key, s.account_key
),
budget AS (
    SELECT b.cost_centre_key, b.account_key, SUM(b.budget_amount) AS budget_amount
    FROM fact_budget b
    CROSS JOIN params p
    WHERE b.month_index <= p.asof_month
    GROUP BY b.cost_centre_key, b.account_key
),
variance AS (
    SELECT cc.cost_centre_name,
           cc.owner,
           a.account_name,
           b.budget_amount,
           COALESCE(x.actual_amount, 0) - b.budget_amount AS variance_amount
    FROM budget b
    JOIN dim_cost_centre cc ON cc.cost_centre_key = b.cost_centre_key
    JOIN dim_account a ON a.account_key = b.account_key
    LEFT JOIN actual x ON x.cost_centre_key = b.cost_centre_key
                      AND x.account_key = b.account_key
),
-- 2. unit cost outliers against the vendor's own norm
stats AS (
    SELECT s.doc_no,
           c.month,
           cc.cost_centre_name,
           cc.owner,
           a.account_name,
           v.vendor_name,
           s.quantity,
           s.unit_cost,
           s.amount,
           AVG(s.unit_cost) OVER (PARTITION BY s.account_key, s.vendor_key) AS mean_unit_cost,
           AVG(s.unit_cost * s.unit_cost) OVER (PARTITION BY s.account_key, s.vendor_key)
               AS mean_square_unit_cost,
           COUNT(*) OVER (PARTITION BY s.account_key, s.vendor_key) AS peer_txns
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    JOIN dim_cost_centre cc ON cc.cost_centre_key = s.cost_centre_key
    JOIN dim_account a ON a.account_key = s.account_key
    JOIN dim_vendor v ON v.vendor_key = s.vendor_key
    WHERE a.account <> '6010'
),
-- 3. vendor concentration, measured against spend that could be re-tendered.
--    Payroll is the largest single line in the ledger and is excluded here,
--    because naming your own payroll a concentration risk is a row nobody acts
--    on and it pushes the real ones off the top of the list.
vendor_share AS (
    SELECT v.vendor_name,
           v.spend_category,
           SUM(s.amount) AS spend,
           100.0 * SUM(s.amount) / (
               SELECT SUM(s2.amount) FROM fact_spend s2
               JOIN dim_account a2 ON a2.account_key = s2.account_key
               WHERE a2.account <> '6010') AS pct_of_spend
    FROM fact_spend s
    JOIN dim_vendor v ON v.vendor_key = s.vendor_key
    JOIN dim_account a ON a.account_key = s.account_key
    WHERE a.account <> '6010'
    GROUP BY v.vendor_name, v.spend_category
)
SELECT CASE WHEN ABS(v.variance_amount) >= 2000000 THEN 1 ELSE 2 END AS severity,
       'Material adverse variance' AS exception_type,
       v.cost_centre_name || ', ' || v.account_name AS subject,
       v.owner AS owner_or_vendor,
       ROUND(v.variance_amount, 2) AS amount_rs,
       'Rs ' || CAST(ROUND(v.variance_amount) AS INTEGER) || ' over a budget of Rs '
           || CAST(ROUND(v.budget_amount) AS INTEGER) || ', '
           || ROUND(100.0 * v.variance_amount / v.budget_amount, 1)
           || '% over plan for the year to date' AS detail
FROM variance v
CROSS JOIN params p
WHERE v.variance_amount >= p.threshold_rs
  AND v.variance_amount / v.budget_amount >= p.threshold_pct

UNION ALL

SELECT 2 AS severity,
       'Unit cost outlier' AS exception_type,
       s.cost_centre_name || ', ' || s.account_name AS subject,
       s.vendor_name AS owner_or_vendor,
       ROUND(s.amount - s.quantity * s.mean_unit_cost, 2) AS amount_rs,
       s.doc_no || ' in ' || s.month || ' paid Rs ' || ROUND(s.unit_cost, 2)
           || ' a unit against this vendor''s usual Rs ' || ROUND(s.mean_unit_cost, 2)
           || ', ' || ROUND(s.unit_cost / s.mean_unit_cost, 1)
           || ' times the norm' AS detail
FROM stats s
WHERE s.peer_txns >= 8
  AND (s.unit_cost - s.mean_unit_cost) * (s.unit_cost - s.mean_unit_cost)
      > 4 * (s.mean_square_unit_cost - s.mean_unit_cost * s.mean_unit_cost)

UNION ALL

SELECT 3 AS severity,
       'Vendor concentration' AS exception_type,
       vs.spend_category AS subject,
       vs.vendor_name AS owner_or_vendor,
       ROUND(vs.spend, 2) AS amount_rs,
       ROUND(vs.pct_of_spend, 1)
           || '% of all re-tenderable spend sits with this one vendor' AS detail
FROM vendor_share vs
CROSS JOIN params p
WHERE vs.pct_of_spend >= p.vendor_share_pct

ORDER BY severity, amount_rs DESC;
