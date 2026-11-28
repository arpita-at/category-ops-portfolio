# Project 9: Python Finance Toolkit (pandas)

The same monthly variance pack as project 07, rebuilt in pandas instead of Excel, over
exactly the same CSVs. Budget against actual by cost centre and account, two materiality
gates, a price, volume and mix bridge on the two largest cost lines, a full year forecast
on two methods, the ten largest adverse variances, and three charts.

All cost centres, accounts, vendors and amounts are invented for practice. Nothing here
comes from a real company.

## The point: two tools, one answer

The Excel pack in `07-budget-variance-analysis/` and this toolkit read the same seven CSVs
and have to produce the same figures. Not approximately. To the rupee.

`tests/test_matches_excel.py` is that comparison written down. Every expected number in it
was copied out of the console output of `07-budget-variance-analysis/verify_workbook.py`,
not out of this project's own output, because a test that checks code against itself checks
nothing. If the pandas code gets Rs 21,213,281 where Excel gets Rs 21,213,280, the test
fails and one of the two is wrong.

| Figure | Excel (project 07) | Python (this project) |
|--------|--------------------|-----------------------|
| Total budget, YTD to Sep | Rs 387,160,500 | Rs 387,160,500 |
| Total actual | Rs 408,373,780 | Rs 408,373,780 |
| Total variance | Rs 21,213,280 adverse | Rs 21,213,280 adverse |
| Lines, adverse, material | 36, 25, 11 | 36, 25, 11 |
| Salary bridge, volume / mix / rate | 1,488,504 / -466,971 / 2,515,867 | 1,488,504 / -466,971 / 2,515,867 |
| Freight bridge, volume / mix / rate | 3,765,117 / 159,983 / 1,740,690 | 3,765,117 / 159,983 / 1,740,690 |
| Both bridges close to | 0 | 0 |
| Largest adverse | Supply Chain freight, Rs 5,665,790 | Supply Chain freight, Rs 5,665,790 |
| Full year run rate forecast | Rs 544,498,374 | Rs 544,498,374 |
| Full year remaining budget forecast | Rs 548,367,280 | Rs 548,367,280 |

That matters for a reason that is not about Python. A finance pack is believed because
somebody checked it, and the usual check is a second pair of eyes on the same spreadsheet,
which catches typing and misses logic. Two independent builds of the same calculation catch
logic, because a formula pointing at the wrong column and a `groupby` on the wrong key do
not fail the same way. Excel is where the pack is reviewed; Python is where it is proved.

## What each file does

| File | What it does |
|------|-------------|
| `variance.py` | Loads the CSVs, builds the variance table, applies both materiality gates, splits salaries and freight into volume, mix and rate, ranks the top ten adverse. Writes `output/variance.csv`, `output/material_lines.csv`, `output/pvm_bridge.csv` |
| `forecast.py` | Run rate against remaining budget, per cost centre, with the error each method made against the year that actually closed. Writes `output/forecast.csv` |
| `charts.py` | Three PNGs into `output/charts/`: the ten largest adverse variances, budget against actual by cost centre, and cumulative budget against cumulative actual across the year |
| `cli.py` | One entry point. Runs any part or all of it, prints the summary, exits non-zero if a self-check fails |
| `tests/test_matches_excel.py` | 21 pytest cases asserting the figures equal project 07's |

## Running it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r 09-python-finance-toolkit/requirements.txt

cd 09-python-finance-toolkit
python3 cli.py --all          # variance, forecast and charts
python3 cli.py --variance     # just the variance table and the bridge
python3 cli.py --forecast
python3 cli.py --charts

python3 -m pytest tests/ -v   # 21 tests, all comparing against Excel
```

The toolkit reads `../07-budget-variance-analysis/data/` and never writes to it. There is
no second copy of the CSVs, because two copies of a file drift apart the moment one is
edited, and then the cross-check is comparing two different datasets and passing.

## The parts worth explaining

**Both materiality gates.** A variance is material only if it is at least Rs 500,000 **and**
at least 5% of its own budget. The rupee gate alone floods the pack with small lines that
happen to be 40% over; the percent gate alone hides a Rs 750,000 overspend sitting on a
large budget. Both cases are in this data. Supply Chain salaries is Rs 751,800 adverse,
ninth largest in the year, and not material, because it is 3.7% of a Rs 20 million budget.
One of the tests exists purely to prove that line still behaves that way.

**Why the bridge is not just a subtraction.** Salaries came in Rs 3.54 million over. A total
does not say whether that is more people, a different blend of grades, or a higher price per
head, and those three have different owners and different fixes. Splitting it gives volume
Rs 1.49 million, mix Rs -0.47 million and rate Rs 2.52 million: appraisals were planned at
4% and landed at 7%, and the grade mix actually moved slightly in the company's favour,
which a summary table would never have shown. Freight is the other way round, mostly tonnage
with a rate step underneath.

The three components add back to the variance by construction, so the code carries a check
that must read zero, and two tests assert it. If it is not zero, something is driving the
cost that the three components do not name, and anything said about the cause is guesswork.

**Why the forecast has two columns and not one.** Run rate carries the average month so far
forward. Remaining budget assumes the overspend stops the day the report is written. At
month nine they say Rs 544.5 million and Rs 548.4 million, against a full year budget of
Rs 527.2 million. The year closed at Rs 562.6 million, so **both are low**, the run rate by
3.2%. Neither is bad arithmetic. Both assume the second half looks like the first, and in
this data the overspend accelerates after September. A single forecast number hides that
assumption; two forecast numbers force a conversation about it.

## 60 second walkthrough

1. `python3 cli.py --all`. It prints the pack and exits 0.
2. Point at the top block. Rs 21.2 million adverse on Rs 387 million of budget, 5.5% over
   plan, 11 material lines out of 36.
3. Point at the ledger tie-out line reading Rs 0.0000. The actuals are not typed in. Every
   one is the sum of its own 1,358 transactions, and that is checked before anything else
   on the page is believed.
4. The bridge. Salaries Rs 3.54 million adverse, of which Rs 2.52 million is rate, not
   headcount. The check line reads zero, so the three components are the whole variance.
5. The forecast. Both methods came in under the year that closed. Say why: they assume the
   second half looks like the first.
6. `python3 -m pytest tests/ -v`. 21 tests, every one comparing a pandas figure against the
   figure the Excel workbook's verifier printed. That is the proof the code is right.

## What I learned building this

I have spent four years in Excel and could already do all of this in a workbook. Rebuilding
it in pandas taught me what the two tools are each good at, which is more useful than the
syntax.

The thing that took longest to get right was the grain. My first variance table was wrong by
a lot, and the reason was that I merged budget and actuals first and summed afterwards. Both
sides have twelve monthly rows per cost centre and account, so every budget row matched nine
actual rows and the total came out multiplied. In Excel a SUMIFS quietly does the summing
first and you never meet this problem. In pandas you have to decide the grain before the
join, and once I had been bitten by it I understood why project 08's SQL README makes such a
point of the two facts not sharing a grain. It is the same bug in three languages.

The second thing was that reading the CSVs the obvious way turned account 6010 into the
number 6010, and it stopped matching the string `"6010"` used everywhere else. Nothing
errored. The salary bridge simply tied to zero rows. That is the kind of failure Excel does
not have, and it is why I now pass `dtype={"account": str}` and say in a comment that an
account is a code and not a quantity.

What Python gave me over the workbook: the whole pack reruns in under a second, the
materiality rule is one line I can read rather than a nested IF across 36 rows, and the
tests mean I find out immediately if a change breaks a figure. What the workbook still gives
me: somebody can open it and change the as-of month without installing anything, which is
most of why finance runs on Excel. I would not replace the pack with this. I would run both
and make them agree, which is what the test file does.

Where I am honestly at: I can load, clean, group, join, reshape and chart data in pandas,
and I can explain every line in these four files. I have not built anything with a database
connection behind it, I have not used pandas on data too large to fit in memory, and I have
not written a pipeline that runs on a schedule. Those are the next three things.

## Not built

Pulling the as-of month and the materiality gates in as command line arguments, which would
make the toolkit a tool rather than a rebuild of one period. It is left out on purpose: the
whole value of this project is that it reproduces the committed workbook exactly, and a
toolkit that can be pointed at any period is harder to prove against a workbook that is
built for one. Also not built: a driver based forecast, which is the obvious next step given
that both methods here miss, and which needs the budget loaded with headcount and tonnage
for all twelve months rather than just a rate and a volume.
