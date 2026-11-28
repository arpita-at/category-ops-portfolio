-- 08  Mix shift between the two halves of the year
--
-- Question:  The total went up, but did the shape of the spend change, and which
--            account group took the share?
-- Technique: conditional aggregation, SUM(CASE WHEN ...), to pivot two halves
--            into two columns without a second scan, then SUM() OVER () twice
--            to turn each half into shares and subtract them.
-- Note:      share points and growth percent answer different questions. A group
--            can grow and still lose share. The pack needs the share column,
--            because that is the one that says where the money moved.

WITH halves AS (
    SELECT a.account_group,
           SUM(CASE WHEN c.month_index <= 6 THEN s.amount ELSE 0 END) AS h1_spend,
           SUM(CASE WHEN c.month_index > 6 THEN s.amount ELSE 0 END) AS h2_spend,
           SUM(CASE WHEN c.month_index <= 6 THEN 1 ELSE 0 END) AS h1_txns,
           SUM(CASE WHEN c.month_index > 6 THEN 1 ELSE 0 END) AS h2_txns
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    JOIN dim_account a ON a.account_key = s.account_key
    GROUP BY a.account_group
)
SELECT account_group,
       ROUND(h1_spend, 2) AS h1_spend_rs,
       ROUND(h2_spend, 2) AS h2_spend_rs,
       h1_txns,
       h2_txns,
       ROUND(100.0 * h1_spend / SUM(h1_spend) OVER (), 1) AS h1_share_pct,
       ROUND(100.0 * h2_spend / SUM(h2_spend) OVER (), 1) AS h2_share_pct,
       ROUND(100.0 * h2_spend / SUM(h2_spend) OVER ()
             - 100.0 * h1_spend / SUM(h1_spend) OVER (), 1) AS share_shift_pts,
       ROUND(100.0 * (h2_spend / h1_spend - 1), 1) AS h2_growth_pct,
       ROUND(h2_spend - h1_spend, 2) AS absolute_change_rs,
       CASE WHEN 100.0 * h2_spend / SUM(h2_spend) OVER ()
                 - 100.0 * h1_spend / SUM(h1_spend) OVER () > 0
            AND h2_spend > h1_spend THEN 'Grew and took share'
            WHEN h2_spend > h1_spend THEN 'Grew but lost share'
            ELSE 'Shrank' END AS direction
FROM halves
ORDER BY share_shift_pts DESC;
