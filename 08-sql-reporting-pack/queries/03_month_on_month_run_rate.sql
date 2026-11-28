-- 03  Month on month spend and the run rate
--
-- Question:  Is spend accelerating, and does a three month run rate look
--            different from the year to date average?
-- Technique: LAG for the prior month, a moving average with ROWS BETWEEN
--            2 PRECEDING AND CURRENT ROW, and a cumulative total with ROWS
--            BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW, all over one named
--            WINDOW so the frame is declared once instead of five times.
-- Note:      the two run rates are the whole point. The year to date average
--            smooths a step change out of existence, the three month average
--            keeps it. If they disagree, the forecast built on the first one is
--            already wrong.

WITH monthly AS (
    SELECT c.month_index,
           c.month,
           c.month_name,
           SUM(s.amount) AS spend,
           COUNT(*) AS txn_count
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    GROUP BY c.month_index, c.month, c.month_name
)
SELECT month,
       month_name,
       txn_count,
       ROUND(spend, 2) AS spend_rs,
       ROUND(LAG(spend) OVER w, 2) AS prior_month_rs,
       ROUND(spend - LAG(spend) OVER w, 2) AS mom_change_rs,
       ROUND(100.0 * (spend / LAG(spend) OVER w - 1), 1) AS mom_change_pct,
       ROUND(AVG(spend) OVER (ORDER BY month_index
                              ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2)
           AS three_month_run_rate_rs,
       ROUND(SUM(spend) OVER (ORDER BY month_index
                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2)
           AS ytd_spend_rs,
       ROUND(AVG(spend) OVER (ORDER BY month_index
                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2)
           AS ytd_average_rs,
       ROUND(AVG(spend) OVER (ORDER BY month_index
                              ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
             - AVG(spend) OVER (ORDER BY month_index
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2)
           AS run_rate_gap_rs
FROM monthly
WINDOW w AS (ORDER BY month_index)
ORDER BY month_index;
