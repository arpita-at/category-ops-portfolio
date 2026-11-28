-- 04  Budget burn against time elapsed
--
-- Question:  Which cost centres have spent more of the year's budget than the
--            year has spent of itself?
-- Technique: a params CTE carrying the as-of month, two aggregates at different
--            grains, and a CASE that turns the pace gap into a call.
-- Note:      burn against elapsed time only works where spend is roughly even.
--            Advertising is seasonal here, so Sales & Marketing will look slow
--            at month nine and then spend hard in the festive quarter. The
--            query says so in the seasonality column rather than letting a
--            reader draw the wrong conclusion from the pace alone.

WITH params AS (
    SELECT 9 AS asof_month, 12 AS months_in_year, 2.0 AS pace_tolerance_pts
),
fy_budget AS (
    SELECT cost_centre_key, SUM(budget_amount) AS fy_budget
    FROM fact_budget
    GROUP BY cost_centre_key
),
ytd AS (
    SELECT s.cost_centre_key,
           SUM(s.amount) AS ytd_actual
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    CROSS JOIN params p
    WHERE c.month_index <= p.asof_month
    GROUP BY s.cost_centre_key
),
seasonality AS (
    SELECT b.cost_centre_key,
           MAX(m.month_budget) / (SUM(m.month_budget) / 12.0) AS peak_to_average
    FROM (SELECT cost_centre_key, month_index, SUM(budget_amount) AS month_budget
          FROM fact_budget GROUP BY cost_centre_key, month_index) m
    JOIN fy_budget b ON b.cost_centre_key = m.cost_centre_key
    GROUP BY b.cost_centre_key
)
SELECT cc.cost_centre_name,
       cc.function,
       cc.owner,
       ROUND(f.fy_budget, 2) AS fy_budget_rs,
       ROUND(y.ytd_actual, 2) AS ytd_actual_rs,
       ROUND(100.0 * y.ytd_actual / f.fy_budget, 1) AS pct_budget_consumed,
       ROUND(100.0 * p.asof_month / p.months_in_year, 1) AS pct_year_elapsed,
       ROUND(100.0 * y.ytd_actual / f.fy_budget
             - 100.0 * p.asof_month / p.months_in_year, 1) AS pace_gap_pts,
       ROUND(y.ytd_actual / p.asof_month * p.months_in_year, 2) AS fy_run_rate_rs,
       ROUND(y.ytd_actual / p.asof_month * p.months_in_year - f.fy_budget, 2)
           AS run_rate_variance_rs,
       CASE WHEN 100.0 * y.ytd_actual / f.fy_budget
                 - 100.0 * p.asof_month / p.months_in_year > p.pace_tolerance_pts
            THEN 'Spending ahead of the calendar'
            WHEN 100.0 * p.asof_month / p.months_in_year
                 - 100.0 * y.ytd_actual / f.fy_budget > p.pace_tolerance_pts
            THEN 'Spending behind the calendar'
            ELSE 'On pace' END AS pace,
       ROUND(sn.peak_to_average, 2) AS budget_peak_to_average,
       CASE WHEN sn.peak_to_average >= 1.4
            THEN 'Seasonal budget, read the pace with care'
            ELSE 'Roughly even budget' END AS seasonality
FROM fy_budget f
JOIN dim_cost_centre cc ON cc.cost_centre_key = f.cost_centre_key
JOIN ytd y ON y.cost_centre_key = f.cost_centre_key
JOIN seasonality sn ON sn.cost_centre_key = f.cost_centre_key
CROSS JOIN params p
ORDER BY pace_gap_pts DESC;
