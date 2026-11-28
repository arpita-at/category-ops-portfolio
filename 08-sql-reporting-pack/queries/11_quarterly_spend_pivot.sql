-- 11  Spend by cost centre, pivoted into quarters
--
-- Question:  Where did the shape of the year change, quarter by quarter, and
--            which cost centres grew fastest from the first quarter to the last?
-- Technique: conditional aggregation as a pivot, four SUM(CASE WHEN quarter = n)
--            columns, with SUM() OVER () for each cost centre's share of the
--            company and a self contained growth calculation.
-- Note:      SQLite has no PIVOT. Neither does most SQL. Conditional aggregation
--            is the portable answer and it is what an interviewer is checking
--            for when they ask how to turn rows into columns.

WITH quarterly AS (
    SELECT cc.cost_centre_name,
           cc.function,
           cc.region,
           SUM(CASE WHEN c.quarter = 1 THEN s.amount ELSE 0 END) AS q1,
           SUM(CASE WHEN c.quarter = 2 THEN s.amount ELSE 0 END) AS q2,
           SUM(CASE WHEN c.quarter = 3 THEN s.amount ELSE 0 END) AS q3,
           SUM(CASE WHEN c.quarter = 4 THEN s.amount ELSE 0 END) AS q4,
           SUM(s.amount) AS fy_spend
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    JOIN dim_cost_centre cc ON cc.cost_centre_key = s.cost_centre_key
    GROUP BY cc.cost_centre_name, cc.function, cc.region
)
SELECT cost_centre_name,
       function,
       region,
       ROUND(q1, 2) AS q1_rs,
       ROUND(q2, 2) AS q2_rs,
       ROUND(q3, 2) AS q3_rs,
       ROUND(q4, 2) AS q4_rs,
       ROUND(fy_spend, 2) AS fy_rs,
       ROUND(100.0 * fy_spend / SUM(fy_spend) OVER (), 1) AS pct_of_company_spend,
       ROUND(100.0 * (q4 / q1 - 1), 1) AS q4_vs_q1_pct,
       ROUND(100.0 * (q3 + q4) / (q1 + q2) - 100.0, 1) AS h2_vs_h1_pct,
       CASE WHEN q4 / q1 >= 1.15 THEN 'Accelerating into the year end'
            WHEN q4 / q1 <= 0.85 THEN 'Winding down'
            ELSE 'Steady' END AS shape
FROM quarterly
ORDER BY fy_spend DESC;
