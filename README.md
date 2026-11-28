# Category Ops Portfolio

Nine small projects that guard the PO to GRN flow and the money behind it, built by **Arpita Tiwari** on one shared
practice data pack.

Each project protects a different step. The master checker and the pre-ASN check stop
errors before goods move, the tracker measures what actually arrived, and the planner
raises the next PO.

```
SKU master  ->  PO  ->  Invoice  ->  ASN  ->  GRN  ->  Short claim
     |          |          |                   |
     |          |          +---- P4 pre-ASN check: invoice vs PO
     |          +--------------- P3 shortfall planner: sales + stock set the next PO
     +-------------------------- P2 master checker
                |------------------------------|
                 P1 PO-to-GRN tracker: short, excess, fill rate, expiry
```

All brands, vendors, SKUs, POs and invoices are invented for practice. Nothing here comes
from a real company.

## The nine projects

| # | Project | Built with | What it answers |
|---|---------|-----------|-----------------|
| 1 | [PO-to-GRN Tracker](01-po-to-grn-tracker/) | Excel | Which brands and vendors are short, which POs are about to expire, which claims are due this week |
| 2 | [SKU Master Data Gap Checker](02-sku-master-checker/) | Python | Which SKUs will break an invoice, an ASN or a warehouse receipt, and who owns the fix |
| 3 | [Shortfall Planner](03-shortfall-planner/) | Excel | Which SKUs run out before new stock can land, and how many cases to order from which vendor |
| 4 | [Pre-ASN Invoice Check](04-pre-asn-check/) | Python | Whether an invoice matches its PO before the ASN goes out |
| 5 | [Weekly Ops Digest](05-weekly-ops-digest/) | Python | What each brand manager must act on this Monday, built from the first four |
| 6 | [Auto-Replenishment Service](06-auto-replenishment/) | FastAPI, SQLite | Runs procure to pay and order to cash, and refuses the writes that break a rule |
| 7 | [Budget Variance Analysis](07-budget-variance-analysis/) | Excel | How big the variance is, whether it matters, what drove it, and what the year closes at |
| 8 | [SQL Reporting Pack](08-sql-reporting-pack/) | SQL, SQLite | The review questions a variance table cannot answer: concentration, outliers, pace, drivers |
| 9 | [Python Finance Toolkit](09-python-finance-toolkit/) | Python, pandas | The same variance pack rebuilt in pandas, and the test that proves it equals the Excel to the rupee |

### 1. PO-to-GRN Tracker

One workbook that shows, for every PO line, what was ordered, invoiced, declared on the
ASN and accepted at GRN, and what is short, in rupees. Built over **20 POs, 150 PO lines
and 150 SKUs across 3 hardlines brands** (Toys, Baby, Home). The Tracker joins the four
documents on PO number plus EAN with SUMIFS, flags short and excess receipts, and reports
fill rate, short value at PO landing price and open PO ageing against PO expiry in brand
and vendor summaries. The Action list is the tab that opens first: short claims to raise,
POs expiring within seven days, and excess receipts.

### 2. SKU Master Data Gap Checker

A script that reads a **300 SKU** flat file and lists every data gap per SKU, with the rule
broken and the brand owner who must fix it. Twelve rules cover EAN check digits and
duplicates, HSN format, GST rate against the HSN map, MRP against landing price, selling
price and the MRP on an open PO, missing dimensions or weight, and missing case pack. It
writes a gap list, a count per brand and rule, and a short note for each brand owner
listing the SKUs they have to correct.

### 3. Shortfall Planner

A workbook that turns 30 day sales, stock on hand and open PO quantity into days of cover
and a SKU level shortfall per channel, rounds it to case pack and drafts a vendor wise PO.
Open PO quantity is counted once per SKU, on its Quick commerce row, so it is never double
counted. Two cells on the Settings tab, target cover days and lead time days, drive every
row, the vendor draft and the exceptions.

### 4. Pre-ASN Invoice Check

A script that checks each invoice against its PO before the ASN is created and says PASS or
FAIL, with the reason for every failed line. Eight checks cover invoice price against PO
landing price and against MRP, invoice quantity against the PO's open quantity, stale MRP in
the item master, SKUs not on the PO, missing EANs, header totals that do not match the sum
of the lines, and GST that does not match the HSN. Each failed line carries a plain English
fix.

## Running everything

Python 3.9 or newer. The two scripts use only the standard library. Rebuilding the two
workbooks needs `openpyxl`.

```bash
# 1. check every project against the answer key
python verify.py

# 2. the SKU master checker
cd 02-sku-master-checker && python checker.py --data ../data

# 3. the pre-ASN invoice check
cd 04-pre-asn-check && python pre_asn_check.py --data ../data

# 4. rebuild the workbooks from the CSVs (optional, both are committed)
pip install openpyxl
cd 01-po-to-grn-tracker && python build_tracker.py --data ../data
cd 03-shortfall-planner && python build_planner.py --data ../data
```

## How the numbers are checked

`data/answer_key.csv` holds 75 planted findings: 10 for project 1, 40 for project 2, 8 for
project 3 and 17 for project 4. `verify.py` recomputes all four and compares:

```
PASS  P1 PO-to-GRN tracker        expected 10, found 10
PASS  P2 SKU master checker       expected 40, found 40
PASS  P3 Shortfall planner        expected  8, found  8
PASS  P4 Pre-ASN invoice check    expected 17, found 17

All 75 answer-key rows matched: 75 found against 75 expected.
```

The two workbooks hold live formulas, which Python cannot evaluate, so `verify.py`
recomputes the same arithmetic the sheets do. If the verifier passes and a sheet disagrees,
the sheet has a formula bug, not the data.

The answer key assumes today is **30 November 2026**. Both workbooks take that date from a
Settings cell rather than `TODAY()`, so the acceptance checks are repeatable. Set
`Settings!B3` to `=TODAY()` in the tracker to run it live.

## Terms

| Term | Meaning |
|------|---------|
| PO | Purchase order from the buyer: SKU, quantity, landing price, MRP, expiry date |
| Landing price (TP) | Price per unit the buyer pays, tax included |
| MRP | Maximum retail price printed on the pack. No price may exceed it |
| Invoice | What the seller bills. Must equal what physically ships |
| ASN | Advance shipping notice: the invoice's lines declared to the buyer before delivery |
| GRN | Goods receipt note: what the buyer actually accepted at the warehouse |
| Short / excess | Invoiced minus accepted (short), or accepted minus invoiced (excess) |
| Fill rate | Accepted quantity divided by PO quantity |
| EAN / HSN | 13 digit barcode that joins PO lines to the catalog / tax code that sets the GST rate |
| Days of cover | Stock plus open PO quantity, divided by daily sales |

## Data pack

| File | Rows | Used by |
|------|------|---------|
| `sku_master.csv` | 300 SKUs, 3 brands | P2, P3, P4 |
| `hsn_gst_map.csv` | 6 HSN prefixes and their GST rate | P2, P4 |
| `po_lines.csv` | 20 POs, 150 lines | P1, P3, P4 |
| `invoice_lines.csv` / `invoice_headers.csv` | 18 invoices | P1, P4 |
| `asn_lines.csv` | one ASN per invoice | P1, P3, P4 |
| `grn_lines.csv` | 136 GRN lines | P1 |
| `sales_30d.csv` / `stock_on_hand.csv` | 150 SKUs x 2 channels | P3 |
| `answer_key.csv` | 75 expected findings | all |

## Automation

**05-weekly-ops-digest/** turns the other four projects into one action list per brand manager: short claims to raise (with the claim-by date), POs expiring with stock unshipped, invoices that will fail the ASN, master data to fix, and stock-out or dead-stock SKUs. Run `python weekly_digest.py --data ../data --asof 2026-11-30`.

**06-auto-replenishment/** is the only project that writes rather than reports: a FastAPI service of 19 endpoints over one SQLite stock ledger that runs procure to pay and order to cash, with the twelve master data rules and the eight pre-ASN checks imported from projects 2 and 4 and enforced at the point of writing. `python jobs/run_day.py` plays one simulated day. See its [README](06-auto-replenishment/).

**.github/workflows/ops-checks.yml** runs on every push and every Monday at 09:00 IST: it reruns the master checker and the pre-ASN check, rebuilds both workbooks, verifies all four projects against the answer key (the run fails if any finding is missed), builds the digest, shows the digest table on the run page, runs the seven acceptance tests and the simulated day for the replenishment service, and saves every report as a downloadable artifact.

### 7. Budget Variance Analysis

A monthly finance pack for an invented consumer business, built over **7 cost centres, 10
accounts and 12 months**, 36 cost centre and account lines in all. Four cells on the
Settings tab drive everything: the period mode, the as-of month, and the two materiality
gates, Rs 500,000 and 5% of budget. One gate alone either floods the pack with small lines
that happen to be 40% over, or hides a Rs 750,000 overspend on a large budget. Both cases
are in this data. A price, volume and mix bridge splits the two largest cost lines into the
three things a total variance hides, each block carrying its own must-be-zero check, and the
Commentary tab drafts a sentence for the ten largest adverse variances from the numbers, then
names the owner who has to supply the cause. The actuals are not typed in: every one is the
sum of its own transactions, and a Settings cell proves it. `verify_workbook.py` recomputes
all of it in plain Python and asserts that each derived cell really is a formula pointing at
the right column, so the numbers hold up without Excel.

### 8. SQL Reporting Pack

The same invented year, read through SQL instead of Excel. A six table star schema,
**1,358 spend transactions at document grain against 432 monthly budget lines**, and twelve
numbered queries that each open with the question they answer and the technique they use.
The two facts deliberately do not share a grain, because spend is a document on a date and a
budget is a number agreed for a month, and joining them at their own grains is how a variance
report quietly doubles. The queries cover a vendor Pareto, month on month run rate, budget
burn against elapsed time, unit cost outliers scored against each vendor's own norm,
seasonality by account, a two factor volume and rate split, a quarterly pivot by conditional
aggregation, and an exception report that stacks three unrelated tests with UNION ALL.
`python3 run_queries.py` rebuilds the database from the committed SQL, runs all twelve and
writes 314 rows of CSV with no dependencies beyond the standard library. `dashboard-spec.md`
is the Power BI page that sits on top: the model, every DAX measure written out, the slicers,
and the reason each visual earns its place.

### 9. Python Finance Toolkit

The project 07 pack again, this time in pandas, reading the same seven CSVs rather than a
copy of them. `variance.py` builds the cost centre and account table, applies both
materiality gates and splits salaries and freight into volume, mix and rate. `forecast.py`
runs the two full year methods side by side. `charts.py` writes three plain matplotlib PNGs.
`cli.py` runs any part or all of it and exits non-zero if a self-check fails.

The reason it exists is the test file. `tests/test_matches_excel.py` holds 21 cases whose
expected values were copied out of the console of
`07-budget-variance-analysis/verify_workbook.py`, not out of this project's own output, and
asserts that the pandas figures match to the rupee: **Rs 387,160,500 of budget,
Rs 21,213,280 adverse, 11 material lines of 36, both bridges closing to zero, and the top
ten adverse ranking in the same order**. A SUMIFS pointing at the wrong column and a
`groupby` on the wrong key do not fail the same way, so two independent builds of one
calculation catch logic that a second read of one spreadsheet does not. Excel is where the
pack is reviewed. Python is where it is proved.

## Running it yourself

```bash
git clone https://github.com/arpita-at/category-ops-portfolio.git
cd category-ops-portfolio
pip install -r requirements.txt
python verify.py
```
