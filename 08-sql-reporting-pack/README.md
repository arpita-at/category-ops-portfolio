# Project 8: SQL Reporting Pack (SQLite)

Twelve analysis queries over a small star schema, each one answering a question a cost
centre review actually asks. 6 tables, 1,358 transactions, 432 budget rows, 12 months, and
314 rows of output written to CSV by one command.

Same invented business as project 7. The workbook in `07-budget-variance-analysis/` reports
the same year in Excel, and the two agree to the rupee, because the actuals in both are the
sum of the same transaction ledger. All cost centres, accounts, vendors and amounts are
invented for practice. Nothing here comes from a real company.

Project 7 answers what the variance is. This one answers the questions that follow, the ones
that need a join and a window function rather than a bigger SUMIFS: which vendors the spend
is concentrated in, which invoices were paid off the vendor's own norm, whether spend is
accelerating, and which cost centres are burning budget faster than the year is passing.

## The schema

```
dim_calendar      365 rows, one per day, with month_index, quarter, month end flags
dim_cost_centre     7 rows, with function, region and the owner who answers for the variance
dim_account        10 rows, with group, fixed or variable, and what one unit of quantity means
dim_vendor         24 rows, with spend category, payment terms and city

fact_spend      1,358 rows, transaction grain: date, cost centre, account, vendor,
                       quantity, unit cost, amount
fact_budget       432 rows, month grain: cost centre, account, month_index, budget amount
```

The two facts do not share a grain, and that is the one modelling decision in here worth
defending out loud. Spend is a document on a date. A budget is a number agreed for a month.
Pushing the budget onto a daily calendar would invent precision nobody agreed to, so
`fact_budget` carries `month_index` and every comparison aggregates spend up to the month
before it joins. Joining the two at their own grains is how a variance report quietly
doubles or halves.

`fact_spend` carries `quantity` and `unit_cost` and not just `amount`, which is what makes
query 05 possible at all. An amount on its own can only ever look large. It can never look
wrong.

`dim_vendor` has 24 rows but only 23 appear in the Pareto, because one vendor in the master
never received an invoice. That is what a dimension table looks like in real life and the
query does not pretend otherwise.

## The queries

| # | File | Question | Technique |
|---|------|----------|-----------|
| 01 | `01_variance_by_cost_centre.sql` | Which lines are overspent, by how much, and who owns it | Two CTEs at different grains, `SUM() OVER ()` for each line's share of the whole |
| 02 | `02_vendor_spend_pareto.sql` | How few vendors carry 80% of the spend | Running total with `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`, `ROW_NUMBER` |
| 03 | `03_month_on_month_run_rate.sql` | Is spend accelerating, and does a three month run rate disagree with the year to date average | `LAG`, a moving average over `ROWS BETWEEN 2 PRECEDING`, a named `WINDOW` clause |
| 04 | `04_budget_burn_vs_elapsed.sql` | Who has spent more of the year's budget than the year has spent of itself | A params CTE, two aggregates, a `CASE` that turns the pace gap into a call |
| 05 | `05_unit_cost_outliers.sql` | Which invoices were paid off the vendor's own unit cost norm, and what the gap cost | Windowed `AVG` of the value and of its square, which gives the variance in one pass, then a two sigma test without `SQRT` |
| 06 | `06_account_seasonality_trend.sql` | Which cost lines have a real shape across the year and which are flat | A CTE feeding a window feeding an aggregate, `ROW_NUMBER` to name the peak month |
| 07 | `07_top_vendors_per_cost_centre.sql` | Where is one cost centre leaning hard on one vendor | `ROW_NUMBER() OVER (PARTITION BY ...)` with `SUM() OVER (PARTITION BY ...)` for the share |
| 08 | `08_account_mix_shift_h1_h2.sql` | The total went up, but did the shape change and who took the share | Conditional aggregation as a pivot, `SUM() OVER ()` twice for the two half year shares |
| 09 | `09_salary_cost_per_head.sql` | Was the payroll move more people or more cost per person | `LAG` over a partitioned named window, then the two factor split, with a check column that must be zero |
| 10 | `10_freight_volume_rate_split.sql` | Was the freight increase tonnage or rate, and on which carrier | The same two factor split plus a cumulative rate effect, so a rate step shows as a cost that repeats |
| 11 | `11_quarterly_spend_pivot.sql` | How did the shape of the year change quarter by quarter | Conditional aggregation as a pivot, because SQLite has no `PIVOT` and neither does most SQL |
| 12 | `12_exception_report.sql` | Out of all of the above, what has to be acted on this month | Three unrelated tests reduced to one shape and stacked with `UNION ALL`, one `ORDER BY` over the compound select |

Every file opens with a comment block naming the question, the technique and the one thing
about it that is easy to get wrong. Each one also carries a `params` CTE at the top, so
changing the as-of month or a threshold is one line at the top of the file rather than a
search through the body.

## What they found

| | |
|---|---|
| FY budget | Rs 527,154,000 |
| FY actual | Rs 562,636,727, 6.73% over plan |
| Material adverse lines, YTD to September | 11 of 36 |
| Vendors carrying the leading 80% of spend | 12 of 23 |
| Largest single vendor | Internal Payroll, 30.9% of all spend |
| Unit cost outliers past two sigma of the vendor's own norm | 25 invoices out of 1,106 non payroll transactions, 2.3% |
| Largest single outlier | an advertising insertion at 3.13 times the vendor's usual rate, Rs 2,914,151 above it |
| Rows on the exception report | 37: 9 material variances, 25 unit cost outliers, 3 vendor concentrations |

Four findings that the Excel workbook cannot reach, because they need the transaction grain:

**The rate steps are datable.** Query 10 names the exact month each carrier's rate moved:
Bluewave and Konkan in July, Deccan and Eastline in October. A rate step is not one bad
month. It is a cost that repeats from that month on, which is why the query carries a
cumulative rate effect column and not just a monthly one.

**The payroll split closes to zero on all 77 comparable rows.** Query 09 splits every
month on month payroll change into a headcount effect and a rate effect. The two add up to
the change exactly, by construction, and the check column proves it. That is the same
identity the Excel price, volume and mix bridge uses in project 7. Writing it in SQL as well
is the point: the bridge is arithmetic, not an Excel trick.

**Seasonality tells you where a monthly average is safe.** Query 06 indexes each month
against the account's own average. Advertising runs 0.61 to 1.68, software subscriptions
0.90 to 1.10. A forecast built on an average is fine for one of those and useless for the
other, and the query says which without anyone having to look at twelve charts.

**Payroll dominates the Pareto and has to be taken out of the concentration test.** It is
31% of spend and the largest single payee in the ledger, which is true and worth knowing.
But it cannot be re-tendered, so query 12 measures vendor concentration against spend that
can be, and then the real exposures surface: three carriers and a utility between 9% and 10%
each.

## Running it

```bash
cd 08-sql-reporting-pack
python3 run_queries.py
```

Standard library only, no `pip install`. The script drops and rebuilds the database from
`schema.sql` and `seed.sql` on every run, so the output cannot drift from the committed SQL,
then runs all twelve queries, writes `output/<name>.csv` and prints each query's question,
technique, row count and a preview.

```bash
python3 run_queries.py --query 05      # one query by its number
python3 run_queries.py --rows 12       # a longer preview

sqlite3 output/reporting.db            # the database is left behind to poke at
```

## 60 second walkthrough

1. `python3 run_queries.py`. Twelve queries, 314 rows, no dependencies. Point out that the
   database is rebuilt every run so there is nothing stale to trust.
2. Query 01. The variance table, same figures as the Excel workbook in project 7, because
   both read the same ledger. Say that out loud: two tools, one number.
3. Query 02. Twelve of twenty three vendors carry 80% of the spend, and the largest payee is
   payroll. Note that the dimension has 24 vendors and one has never been invoiced.
4. Query 05. The outlier test. Explain the trick: the variance comes from the average of the
   square less the square of the average, in one window pass, and the two sigma test is
   written as squared deviation against four times the variance so it needs no `SQRT`. Then
   explain why payroll is excluded, because a senior manager costing four times an executive
   is the pay scale, not an exception.
5. Query 09 or 10, the two factor split, and the check column that reads zero on every row.
6. Query 12. The one page a manager reads. Everything on it traces back to one of the other
   eleven queries.

## Not built

A vendor payment terms and ageing analysis, which the `payment_terms_days` column on
`dim_vendor` is already there for. It needs an invoice date and a payment date on the fact
table, and the practice pack has only the posting date, so adding the column without the
dates would be a query that cannot be checked.

Also not built: a `dim_month` table. Every query here groups on `month_index` directly, which
is fine in SQL but not in Power BI, where `fact_budget` needs something to join to. The
`dashboard-spec.md` note says where it goes and why it matters there and not here.
