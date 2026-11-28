-- 01  Budget versus actual by cost centre and account
--
-- Question:  Which cost centre and account lines are overspent for the year to
--            date, how much of the total overspend sits in each, and who has to
--            answer for it?
-- Technique: two CTEs at different grains joined on surrogate keys, SUM() OVER ()
--            to turn each line into a share of the whole, CASE for the two
--            materiality gates.
-- Note:      spend is a document on a date, budget is a number agreed for a
--            month, so the actuals are aggregated up to the month before the
--            join. Joining the two at their own grains is how a variance report
--            quietly doubles or halves.

WITH params AS (
    SELECT 9 AS asof_month, 500000.0 AS threshold_rs, 0.05 AS threshold_pct
),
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
           a.account,
           a.account_name,
           a.cost_type,
           b.budget_amount,
           COALESCE(x.actual_amount, 0) AS actual_amount,
           COALESCE(x.actual_amount, 0) - b.budget_amount AS variance_amount
    FROM budget b
    JOIN dim_cost_centre cc ON cc.cost_centre_key = b.cost_centre_key
    JOIN dim_account a ON a.account_key = b.account_key
    LEFT JOIN actual x ON x.cost_centre_key = b.cost_centre_key
                      AND x.account_key = b.account_key
)
SELECT v.cost_centre_name,
       v.owner,
       v.account,
       v.account_name,
       v.cost_type,
       ROUND(v.budget_amount, 2) AS budget_rs,
       ROUND(v.actual_amount, 2) AS actual_rs,
       ROUND(v.variance_amount, 2) AS variance_rs,
       ROUND(100.0 * v.variance_amount / v.budget_amount, 1) AS variance_pct,
       CASE WHEN v.variance_amount > 0 THEN 'Adverse'
            WHEN v.variance_amount < 0 THEN 'Favourable'
            ELSE 'On budget' END AS direction,
       ROUND(100.0 * v.variance_amount
             / SUM(CASE WHEN v.variance_amount > 0 THEN v.variance_amount ELSE 0 END)
               OVER (), 1) AS pct_of_total_adverse,
       CASE WHEN ABS(v.variance_amount) >= p.threshold_rs
             AND ABS(v.variance_amount) / v.budget_amount >= p.threshold_pct
            THEN 'Material' ELSE '' END AS materiality
FROM variance v
CROSS JOIN params p
ORDER BY v.variance_amount DESC;
