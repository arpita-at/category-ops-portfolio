-- 06  Seasonality by account, and which accounts are actually flat
--
-- Question:  Which cost lines have a real shape across the year and which are
--            flat, so that a forecaster knows where a monthly average is a safe
--            assumption and where it is not?
-- Technique: a windowed AVG over each account to build a monthly index, then an
--            outer aggregate over that index to get each account's peak, trough
--            and spread. A CTE feeding a window feeding an aggregate, which is
--            the shape most "can you do this in one query" interview questions
--            are really asking for.
-- Note:      the index is each month against that account's own average, so a
--            large account and a small one can sit in the same column. The
--            spread column is what matters: an account with a spread near 1.0
--            can be forecast on an average, an account at 2.0 or more cannot.

WITH monthly AS (
    SELECT a.account,
           a.account_name,
           a.account_group,
           a.cost_type,
           c.month_index,
           c.month_name,
           SUM(s.amount) AS spend
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    JOIN dim_account a ON a.account_key = s.account_key
    GROUP BY a.account, a.account_name, a.account_group, a.cost_type,
             c.month_index, c.month_name
),
indexed AS (
    SELECT account_name,
           account_group,
           cost_type,
           month_name,
           spend,
           AVG(spend) OVER (PARTITION BY account_name) AS average_month,
           spend / AVG(spend) OVER (PARTITION BY account_name) AS seasonality_index,
           ROW_NUMBER() OVER (PARTITION BY account_name ORDER BY spend DESC)
               AS peak_rank,
           ROW_NUMBER() OVER (PARTITION BY account_name ORDER BY spend ASC)
               AS trough_rank
    FROM monthly
)
SELECT account_name,
       account_group,
       cost_type,
       ROUND(SUM(spend), 2) AS fy_spend_rs,
       ROUND(AVG(average_month), 2) AS average_month_rs,
       ROUND(MAX(seasonality_index), 2) AS peak_index,
       ROUND(MIN(seasonality_index), 2) AS trough_index,
       ROUND(MAX(seasonality_index) - MIN(seasonality_index), 2) AS spread,
       MAX(CASE WHEN peak_rank = 1 THEN month_name END) AS peak_month,
       MAX(CASE WHEN trough_rank = 1 THEN month_name END) AS trough_month,
       CASE WHEN MAX(seasonality_index) - MIN(seasonality_index) >= 1.0
            THEN 'Strongly seasonal, do not forecast on an average'
            WHEN MAX(seasonality_index) - MIN(seasonality_index) >= 0.4
            THEN 'Some shape, check the profile'
            ELSE 'Flat, an average is safe' END AS forecast_note
FROM indexed
GROUP BY account_name, account_group, cost_type
ORDER BY spread DESC;
