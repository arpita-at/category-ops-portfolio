# Project 7: Budget Variance Analysis (Excel)

`Budget_Variance_Analysis.xlsx` takes a year of budget and actuals for a consumer business
and turns them into the pack a finance analyst is asked for every month: what the variance
is, which part of it is worth a sentence, where it came from, what the year will close at,
and a first draft of the commentary. 7 cost centres, 10 accounts, 36 cost centre and account
lines, 12 months, 1,358 transactions behind the actuals.

All cost centres, accounts, vendors and amounts are invented for practice. Nothing here
comes from a real company.

It answers four questions in order, because that is the order a reviewer asks them in:
how big is the gap, does it matter, what caused it, and what does the year close at.

## Tabs

| Tab | What it holds |
|-----|---------------|
| **Dashboard** | Opens first. Period totals, material and adverse counts, variance by cost centre, the twelve month profile, two charts |
| **Settings** | The only input cells. Period mode and as-of month, the two materiality gates, the forecast method |
| **Variance Analysis** | One row per cost centre and account: budget, actual, variance, variance %, favourable or adverse, material or not |
| **PVM Bridge** | Price, volume and mix for the two largest cost lines, each with a must-be-zero check |
| **Forecast** | Run rate against remaining budget, side by side, per cost centre |
| **Commentary** | The ten largest adverse variances, each with an auto-generated first draft sentence |
| `budget`, `actuals`, `headcount`, `freight_lanes`, `cost_centres`, `accounts`, `transactions` | Raw data, exactly as the CSVs hold it |

Four cells drive the whole workbook. Change the as-of month on Settings and the variance
table, the bridge, the forecast, the commentary and the dashboard all move together.

## The data

| File | Rows | What it is |
|------|------|-----------|
| `data/budget.csv` | 432 | Budget by cost centre, month and account |
| `data/actuals.csv` | 432 | Actuals at the same grain |
| `data/transactions.csv` | 1,358 | The invoices and payroll postings the actuals are made of |
| `data/headcount.csv` | 252 | Budget and actual heads and cost per head, by cost centre, grade and month |
| `data/freight_lanes.csv` | 48 | Budget and actual tonnes and rate per tonne, by lane and month |
| `data/cost_centres.csv` | 7 | Chart of cost centres with function, region and the owner who answers for the variance |
| `data/accounts.csv` | 10 | Chart of accounts with group, fixed or variable, and what one unit of quantity means |

The actuals are not typed in. Every actual is the sum of its own transactions, and
`Settings!B25` proves it by subtracting one from the other and showing 0. That is there
because the first question anybody asks a variance report is whether the actuals are real.

## Formulas

| Column or cell | Formula |
|----------------|---------|
| Budget for the period | `=SUMIFS(budget!F:F, cost centre, account, month_index >= from, month_index <= to)` |
| Actual for the period | the same `SUMIFS` against the `actuals` tab |
| Variance | `=actual - budget`, so a positive number is overspend |
| Variance % | `=IFERROR(variance / budget, "")` |
| Favourable or adverse | `=IF(variance>0,"Adverse",IF(variance<0,"Favourable","On budget"))` |
| Materiality | `=IF(AND(ABS(variance)>=threshold_rs, ABS(variance %)>=threshold_pct),"Material","")` |
| Period bounds | `from = IF(mode="YTD", 1, as-of)`, `to = as-of`. One pair of cells makes a month view and a YTD view the same formula |
| Rank key | `=IF(variance>0, variance + ROW()/100000, 0)`, a unique sort key so the Commentary tab can fetch rank 1 to 10 with `LARGE` and `MATCH` without a tie breaking rule |
| Run rate forecast | `=actual_to_date + (actual_to_date / months_elapsed) * months_remaining` |
| Remaining budget forecast | `=actual_to_date + (FY budget - budget_to_date)` |
| Chosen forecast | `=IF(method="Run rate", run_rate, IF(method="Remaining budget", rem_budget, MAX(both)))` |

Materiality takes two gates and not one. A variance has to be at least Rs 500,000 **and**
at least 5% of its budget to be called material. One gate alone either floods the pack with
small lines that happen to be 40% over, or hides a Rs 750,000 overspend on a large budget.
Both happen in this data, so both are visible on the tab.

### The bridge

Two SUMPRODUCT blocks, one per cost line, each segmented by the thing the mix can shift
across: salaries by grade, freight by lane.

| Component | Formula |
|-----------|---------|
| Volume variance | `(actual total qty - budget total qty) * budget weighted average rate` |
| Mix variance | `SUMPRODUCT((actual share - budget share) * actual total qty * (budget rate per segment - budget average rate))` |
| Rate variance | `SUMPRODUCT(actual qty per segment * (actual rate - budget rate))` |

The three add up to the whole variance by construction, and each block carries a
`=ROUND(budget + volume + mix + rate - actual, 2)` cell that has to read 0. If it does not,
the bridge has a hole in it and the commentary built on it is guesswork.

### The commentary

Each sentence is one formula over the numbers already on the Variance Analysis tab. It
states the amount, the percentage, the share of total adverse variance, the monthly pace
against the monthly plan, and then names the owner who has to supply the cause. It does not
name a cause itself, because a cause the numbers do not show is the first thing a review
catches. For the two lines that have a bridge it points at the bridge instead.

What the top line reads as, at the committed settings:

> Freight & Logistics in Supply Chain is Rs 5,665,790 adverse for YTD to Sep 2026, against
> a budget of Rs 76,653,500. That is 7.4% over plan and 22.9% of all adverse variance in the
> period. Spend ran at Rs 9,146,588 a month against a plan of Rs 8,517,056 a month, and the
> PVM Bridge tab splits that into tonnes and rate per tonne. Devika Menon to confirm the
> driver and the full year effect before this goes in the pack.

## What the numbers say

At the committed settings, YTD to September 2026, materiality Rs 500,000 and 5%:

| | |
|---|---|
| Budget | Rs 387,160,500 |
| Actual | Rs 408,373,780 |
| Variance | Rs 21,213,280 adverse, 5.48% over plan |
| Lines | 36, of which 25 adverse and 11 material |
| Adverse total | Rs 24,747,307, against a favourable offset of Rs 3,534,027 |
| Largest adverse | Freight & Logistics in Supply Chain, Rs 5,665,790, 7.4% over plan |

The bridge splits the two largest lines:

| Cost line | Variance | Volume | Mix | Rate |
|-----------|----------|--------|-----|------|
| Salaries and wages | Rs 3,537,400 | Rs 1,488,504 | Rs -466,971 | Rs 2,515,867 |
| Freight and logistics | Rs 5,665,790 | Rs 3,765,117 | Rs 159,983 | Rs 1,740,690 |

Two thirds of the salary overspend is rate, not headcount: appraisals were planned at 4% and
landed at 7%. The grade mix moved slightly in favour, which a summary table would never have
shown. Freight is the other way round, mostly tonnage, with a rate step underneath it.

The forecast is the part worth arguing about. At month nine, run rate forecasts the year at
Rs 544,498,374 and remaining budget at Rs 548,367,280, against a full year budget of
Rs 527,154,000. The year actually closed at Rs 562,636,727, so **both methods understate it**,
the run rate by 3.2%. Neither is wrong arithmetic. Both assume the second half looks like the
first, and here the overspend accelerates after September. That is the argument for
forecasting off drivers, which is what the bridge is for, rather than off a nine month
average.

## Rebuilding and checking

```bash
pip install openpyxl
cd 07-budget-variance-analysis
python3 build_workbook.py
python3 verify_workbook.py

# a single month instead of the year to date
python3 build_workbook.py --asof 6 --mode Month
```

`verify_workbook.py` is the answer to "how do I know the sheet is right". openpyxl stores a
formula, not its result, so the script does two separate things. It recomputes every headline
figure from the CSVs in plain Python and asserts the identities that have to hold. Then it
reads the workbook and asserts that each derived cell really is a formula pointing at the
right column of the right tab, which catches the one bug a recomputation cannot: a formula
that calculates cleanly off the wrong column.

32 checks, including the ledger tie-out, both bridges closing to the rupee, and all 252
derived cells on the variance table being formulas rather than pasted values.

Note that openpyxl writes formulas but does not calculate them, so open the file in Excel
once after a rebuild. The two charts stay empty until it has.

## 60 second walkthrough

1. Open on the Dashboard. Rs 21.2 million adverse on Rs 387 million of budget, 5.5% over
   plan, 11 lines material out of 36.
2. Go to Settings and change the as-of month from 9 to 6. Every number on the dashboard,
   the bridge and the commentary moves. Change it back.
3. Variance Analysis, sorted by variance. Point at the Supply Chain freight line, Rs 5.67
   million adverse, then at the Supply Chain salary line, Rs 751,800 adverse but not
   material because it is only 3.7% of its budget. Two gates, not one.
4. PVM Bridge, salaries block. Rs 3.54 million adverse, of which Rs 2.52 million is rate.
   Appraisals were budgeted at 4% and paid at 7%. The check cell reads 0, so the three
   components are the whole variance and nothing is hiding.
5. Commentary. The ten sentences are formulas, not typing. They stop at the numbers and hand
   the cause to the owner.
6. Forecast. Both methods came in low against the full year. Say why: they assume the second
   half looks like the first.

## Not built

A driver based forecast, which is the obvious next step given that the two methods here both
miss. It needs the budget to be loaded with its drivers, headcount and tonnage, for all
twelve months rather than just a rate and a volume, and that is a bigger data change than a
formula change. Also not built: a per cost centre materiality threshold, which large
businesses do use, and a prior year column, since the practice pack is one year long.
