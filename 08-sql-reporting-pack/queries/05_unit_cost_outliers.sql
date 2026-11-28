-- 05  Unit cost outliers against the vendor's own norm
--
-- Question:  Which invoices were paid at a unit cost well off what that vendor
--            normally charges for that account, and what did the gap cost?
-- Technique: windowed AVG of unit_cost and of unit_cost squared per account and
--            vendor, which gives the variance without a second pass, then a
--            squared deviation test against four times the variance. That is
--            the same test as two standard deviations, written without SQRT
--            because not every SQLite build ships the maths functions.
-- Note:      payroll is excluded on purpose. Its unit cost is a salary grade, and
--            a senior manager costing four times an executive is not an
--            exception, it is the pay scale. An outlier test that does not know
--            what a unit means produces a list nobody reads twice.

WITH stats AS (
    SELECT s.txn_id,
           s.doc_no,
           c.month,
           cc.cost_centre_name,
           cc.owner,
           a.account_name,
           a.uom,
           v.vendor_name,
           s.quantity,
           s.unit_cost,
           s.amount,
           AVG(s.unit_cost) OVER (PARTITION BY s.account_key, s.vendor_key)
               AS mean_unit_cost,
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
scored AS (
    SELECT *,
           mean_square_unit_cost - mean_unit_cost * mean_unit_cost AS peer_variance,
           (unit_cost - mean_unit_cost) * (unit_cost - mean_unit_cost) AS squared_deviation
    FROM stats
)
SELECT month,
       cost_centre_name,
       owner,
       account_name,
       vendor_name,
       doc_no,
       uom,
       ROUND(quantity, 2) AS quantity,
       ROUND(unit_cost, 2) AS unit_cost_rs,
       ROUND(mean_unit_cost, 2) AS vendor_mean_unit_cost_rs,
       ROUND(unit_cost / mean_unit_cost, 2) AS times_the_mean,
       ROUND(amount, 2) AS amount_rs,
       ROUND(amount - quantity * mean_unit_cost, 2) AS excess_over_mean_rate_rs,
       peer_txns
FROM scored
WHERE peer_txns >= 8
  AND squared_deviation > 4 * peer_variance
ORDER BY excess_over_mean_rate_rs DESC;
