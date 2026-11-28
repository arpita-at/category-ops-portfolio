# Power BI page spec: Cost Centre Spend Review

One page, built on the star schema in `schema.sql`. The page answers the question a cost
centre review opens with: where are we against budget, who owns the gap, and is it volume or
price. Everything else belongs on a second page or not at all.

All data is invented for practice. Nothing here comes from a real company.

## Why a spec and not a .pbix

A `.pbix` is a binary. Nobody can review it in a pull request, and a reader cannot tell a
measure that works from one that double counts. The model and the DAX are the part worth
showing, so they are written out here as text. The visuals are the easy half.

## The model

Import mode. Six tables, loaded straight off `output/reporting.db` or the CSVs in `output/`.

```
dim_calendar ----+
dim_cost_centre -+--> fact_spend     (one to many, single direction)
dim_account -----+--> fact_budget    (one to many, single direction)
dim_vendor ------+
```

| Relationship | Cardinality | Direction | Note |
|---|---|---|---|
| `dim_calendar[date_key]` to `fact_spend[date_key]` | 1 to many | single | `dim_calendar` marked as the date table |
| `dim_cost_centre[cost_centre_key]` to both facts | 1 to many | single | the only dimension both facts share at the same grain |
| `dim_account[account_key]` to both facts | 1 to many | single | |
| `dim_vendor[vendor_key]` to `fact_spend[vendor_key]` | 1 to many | single | budget has no vendor, so a vendor slicer must not blank the budget card |

`fact_budget` is at month grain and has no `date_key`, so it cannot join `dim_calendar`
directly. A bridge column is the wrong fix. The right one is a `dim_month` table on
`month_index` with a single direction relationship to `fact_budget` and to `dim_calendar`,
so budget and actual respond to the same month slicer without the date table pretending a
budget happened on the first of the month.

Single direction on every relationship, deliberately. Bidirectional filtering here would let
a vendor selection reach `fact_budget` through `dim_cost_centre` and silently shrink the
budget card, which is the single most common reason a Power BI variance does not match the
general ledger.

## Measures

```dax
Actual =
SUM ( fact_spend[amount] )

Budget =
SUM ( fact_budget[budget_amount] )

-- Variance is signed as a cost: positive is overspend.
Variance =
[Actual] - [Budget]

Variance % =
DIVIDE ( [Variance], [Budget] )

-- Reads "Adverse" or "Favourable" rather than a sign, because a card showing a
-- positive number next to the word Favourable is how a review loses ten minutes.
Variance Direction =
SWITCH (
    TRUE (),
    [Variance] > 0, "Adverse",
    [Variance] < 0, "Favourable",
    "On budget"
)

Actual YTD =
TOTALYTD ( [Actual], dim_calendar[date_key] )

Budget YTD =
CALCULATE (
    [Budget],
    FILTER ( ALL ( dim_month ), dim_month[month_index] <= MAX ( dim_month[month_index] ) )
)

Variance YTD =
[Actual YTD] - [Budget YTD]

-- Both gates, matching the Excel workbook in project 07. One gate alone either
-- floods the list with small lines or hides a large one.
Is Material =
VAR Gate_Rs = [Materiality Rs]
VAR Gate_Pct = [Materiality Pct]
RETURN
    IF (
        ABS ( [Variance] ) >= Gate_Rs && ABS ( [Variance %] ) >= Gate_Pct,
        1,
        0
    )

Material Lines =
SUMX ( VALUES ( dim_account[account_name] ), [Is Material] )

-- The thresholds come off what-if parameters so a reviewer can move them live.
Materiality Rs =
SELECTEDVALUE ( 'Materiality Rs'[Materiality Rs], 500000 )

Materiality Pct =
SELECTEDVALUE ( 'Materiality Pct'[Materiality Pct], 0.05 )

Adverse Variance =
SUMX (
    SUMMARIZE ( fact_budget, dim_cost_centre[cost_centre_name], dim_account[account_name] ),
    VAR V = [Variance]
    RETURN IF ( V > 0, V, 0 )
)

Share of Adverse =
DIVIDE ( [Variance], CALCULATE ( [Adverse Variance], ALLSELECTED () ) )

-- Budget burn against the calendar, the pace measure from query 04.
Pct Budget Consumed =
DIVIDE ( [Actual YTD], CALCULATE ( [Budget], ALL ( dim_month ) ) )

Pct Year Elapsed =
DIVIDE ( MAX ( dim_month[month_index] ), 12 )

Pace Gap pts =
( [Pct Budget Consumed] - [Pct Year Elapsed] ) * 100

-- Three month run rate, which is the measure that catches a step change the
-- year to date average smooths away.
Three Month Run Rate =
AVERAGEX (
    DATESINPERIOD ( dim_calendar[date_key], MAX ( dim_calendar[date_key] ), -3, MONTH ),
    CALCULATE ( [Actual] )
)

FY Forecast on Run Rate =
VAR Elapsed = MAX ( dim_month[month_index] )
RETURN [Actual YTD] + DIVIDE ( [Actual YTD], Elapsed ) * ( 12 - Elapsed )

FY Forecast on Remaining Budget =
[Actual YTD] + ( CALCULATE ( [Budget], ALL ( dim_month ) ) - [Budget YTD] )

Forecast Variance =
[FY Forecast on Run Rate] - CALCULATE ( [Budget], ALL ( dim_month ) )

-- Vendor concentration, excluding payroll, matching query 12. Payroll is the
-- largest line in the ledger and cannot be re-tendered, so leaving it in puts a
-- row nobody acts on at the top of the list.
Re-tenderable Spend =
CALCULATE ( [Actual], dim_account[account] <> "6010" )

Vendor Share of Spend =
DIVIDE (
    [Re-tenderable Spend],
    CALCULATE ( [Re-tenderable Spend], ALLSELECTED ( dim_vendor ) )
)

-- Conditional formatting rule for the variance column on the detail table.
Variance Colour =
IF ( [Is Material] = 1 && [Variance] > 0, "#C0504D", "#404040" )
```

## The page

Six visuals. Nothing on this page exists to fill space.

| # | Visual | Fields | Why it earns its place |
|---|--------|--------|------------------------|
| 1 | Four KPI cards, top row | `Budget`, `Actual`, `Variance`, `Variance %` | The first question in the room. A reviewer should not have to read a chart to get the headline |
| 2 | Clustered bar, variance by cost centre | Axis `dim_cost_centre[cost_centre_name]`, value `Variance`, colour by `Variance Colour` | Bar and not column, because seven cost centre names do not fit under a column chart without rotating. Sorted by variance so the eye lands on the worst first |
| 3 | Line and clustered column, by month | Axis `dim_calendar[month_name]`, columns `Budget` and `Actual`, line `Three Month Run Rate` | Shows whether the gap is drift or a step change. The run rate line is the one that says which |
| 4 | Table, variance detail | `cost_centre_name`, `owner`, `account_name`, `Budget`, `Actual`, `Variance`, `Variance %`, `Share of Adverse`, `Is Material` | The only visual a reviewer exports. The `owner` column is on it because a variance without a name against it does not get fixed |
| 5 | Scatter, budget burn against time elapsed | X `Pct Year Elapsed`, Y `Pct Budget Consumed`, size `Actual YTD`, play axis `month_index`, detail `cost_centre_name` | A 45 degree reference line makes "spending ahead of the calendar" visible without a single number. The play axis shows who drifted and when |
| 6 | Decomposition tree | Analyse `Variance`, explain by `account_group`, `account_name`, `cost_centre_name`, `vendor_name` | Replaces the five drill questions that follow every variance table. The one visual on the page that answers a question not asked in advance |

Not on this page, on purpose: a pie chart of spend by cost centre, because a bar does the
same job and can be read; a gauge against budget, because it shows one number in the space
four cards fit; and a map, because region is in the model but nobody reviews cost by map.

## Slicers

| Slicer | Field | Default | Note |
|--------|-------|---------|------|
| Month | `dim_month[month_index]`, between slider | 1 to 9 | A range, not a dropdown, so a reviewer can look at one month or the year to date with the same control |
| Cost centre | `dim_cost_centre[cost_centre_name]`, dropdown multi select | all | |
| Account group | `dim_account[account_group]`, tile | all | Four values, so tiles are faster than a dropdown |
| Fixed or variable | `dim_account[cost_type]`, tile | all | The split that decides which forecast method applies |
| Materiality Rs | what-if parameter, 0 to 2,000,000 step 100,000 | 500,000 | Letting a reviewer move the gate live settles the "is that material" argument in the meeting rather than after it |
| Materiality % | what-if parameter, 0 to 0.25 step 0.01 | 0.05 | |

A vendor slicer is deliberately not on this page. `fact_budget` has no vendor, so a vendor
selection would filter the actual and leave the budget whole, and every variance on the page
would be wrong in a way that looks plausible. Vendor analysis gets its own page, built on
`fact_spend` only, with no budget measure anywhere on it.

## How this maps to the SQL

Each visual is a query in `queries/` that already runs and already has its output checked.

| Visual | Query |
|--------|-------|
| KPI cards, variance detail table | `01_variance_by_cost_centre.sql` |
| Variance by cost centre bar | `01` grouped to cost centre |
| Monthly column and run rate line | `03_month_on_month_run_rate.sql` |
| Budget burn scatter | `04_budget_burn_vs_elapsed.sql` |
| Decomposition tree | `08_account_mix_shift_h1_h2.sql` and `11_quarterly_spend_pivot.sql` are the same cut by hand |
| Vendor page, separate | `02_vendor_spend_pareto.sql`, `07_top_vendors_per_cost_centre.sql` |
| Exception list, separate page | `12_exception_report.sql` |

Writing the SQL first is not a detour. It is how the measures get tested before anything is
plotted, because a number that is wrong in SQL is obvious and the same number wrong in a DAX
measure just looks like a chart.
