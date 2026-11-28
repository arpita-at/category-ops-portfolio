-- 09  Payroll split into a headcount effect and a rate effect
--
-- Question:  When a cost centre's payroll moved month on month, was that more
--            people or more cost per person?
-- Technique: LAG over a named WINDOW partitioned by cost centre, then the two
--            factor split: (heads now less heads before) times the old rate, plus
--            heads now times (rate now less rate before).
-- Note:      the two effects add up to the change exactly, by construction, so
--            the check column is always zero. That is the same identity the Excel
--            price, volume and mix bridge uses in project 07. Writing it in SQL
--            as well is the point: the bridge is arithmetic, not an Excel trick.

WITH payroll AS (
    SELECT cc.cost_centre_name,
           cc.owner,
           c.month_index,
           c.month,
           SUM(s.quantity) AS heads,
           SUM(s.amount) AS payroll_cost,
           SUM(s.amount) / SUM(s.quantity) AS cost_per_head
    FROM fact_spend s
    JOIN dim_calendar c ON c.date_key = s.date_key
    JOIN dim_cost_centre cc ON cc.cost_centre_key = s.cost_centre_key
    JOIN dim_account a ON a.account_key = s.account_key
    WHERE a.account = '6010'
    GROUP BY cc.cost_centre_name, cc.owner, c.month_index, c.month
)
SELECT cost_centre_name,
       owner,
       month,
       ROUND(heads, 0) AS heads,
       ROUND(payroll_cost, 2) AS payroll_rs,
       ROUND(cost_per_head, 2) AS cost_per_head_rs,
       ROUND(LAG(heads) OVER w, 0) AS prior_heads,
       ROUND(LAG(cost_per_head) OVER w, 2) AS prior_cost_per_head_rs,
       ROUND(payroll_cost - LAG(payroll_cost) OVER w, 2) AS change_rs,
       ROUND((heads - LAG(heads) OVER w) * LAG(cost_per_head) OVER w, 2)
           AS headcount_effect_rs,
       ROUND(heads * (cost_per_head - LAG(cost_per_head) OVER w), 2)
           AS rate_effect_rs,
       ROUND((heads - LAG(heads) OVER w) * LAG(cost_per_head) OVER w
             + heads * (cost_per_head - LAG(cost_per_head) OVER w)
             - (payroll_cost - LAG(payroll_cost) OVER w), 2) AS check_must_be_zero
FROM payroll
WINDOW w AS (PARTITION BY cost_centre_name ORDER BY month_index)
ORDER BY cost_centre_name, month_index;
