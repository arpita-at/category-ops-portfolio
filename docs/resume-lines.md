# Resume lines

Nine lines, one per project, with the counts the repo actually produces.
Repo: `github.com/arpita-at/category-ops-portfolio`

**PO-to-GRN Tracker.** Built an Excel PO-to-GRN tracker for 20 POs and 150 SKUs across 3
hardlines brands (Toys, Baby, Home) that joins PO, invoice, ASN and GRN lines on EAN with
SUMIFS. Flags short and excess receipts, and reports fill rate, short value at PO landing
price and open-PO ageing against PO expiry by brand and vendor.

**SKU Master Data Gap Checker.** Built a checker over a 300 SKU flat file that validates
EAN check digits and duplicates, HSN-to-GST rate, MRP against PO MRP and selling price, and
missing dimensions or weight. Produces a gap list per brand with an owner for each fix, so
brand managers can close master data gaps before POs and ASNs are raised. Catches all 40
planted errors with no false positives.

**Shortfall Planner.** Built a planner that turns 30 day sales rate, stock on hand and open
PO quantity into days of cover and SKU level shortfall by channel, rounds to case pack and
drafts a vendor-wise PO. Surfaced 5 stock-out risks and 3 dead-stock SKUs across 300 SKU
channel rows.

**Pre-ASN Invoice Check.** Built a check that compares invoice price and quantity with the
PO's landing price, MRP and open quantity, catching the mismatches that get ASNs rejected
and lead to short GRNs. Eight checks over 18 invoices, each failure carrying a plain English
fix.

**Weekly Ops Digest (automation).** Automated a Monday action list for each brand manager, covering short claims due, POs about to expire, invoices that would fail the ASN, master data gaps and stock-out risks, run by GitHub Actions together with checks that verify every project against a 75-case answer key on each change.

**Auto-Replenishment Service (API).** Built a FastAPI service of 19 endpoints that runs procure to pay and order to cash over one SQLite stock ledger: days of cover across 300 SKUs raises one idempotent PO per vendor per week in whole case packs (16 SKUs below target, 6 POs a run), short GRNs open claims dated 7 working days out, and accepted customer claims are netted off cash applied. The 12 master data rules and 8 pre-ASN checks are imported from the earlier projects and enforced at the point of writing, not reported after, and 7 pytest acceptance tests plus the 75-case answer key run on every push.

**Budget Variance Analysis (Excel).** Built a budget versus actual workbook over 7 cost centres, 10 accounts and 12 months, with 432 budget lines reconciled to the 1,358 transactions behind the actuals. Flags material variances on two gates, Rs 500,000 and 5% of budget, bridges the two largest cost lines into volume, mix and rate, forecasts the year on run rate against remaining budget, and drafts the commentary for the top ten adverse lines from the numbers alone. Found Rs 21.2 million adverse on Rs 387 million of year to date budget, 11 material lines of 36, and showed that Rs 2.52 million of the Rs 3.54 million salary overspend was rate and not headcount.

**SQL Reporting Pack (SQL, SQLite).** Built a 6 table star schema over 1,358 spend transactions and 432 budget lines, with 12 commented window function and CTE queries answering the review questions a variance table cannot: vendor concentration (12 of 23 vendors carry 80% of spend), unit cost outliers against each vendor's own norm, budget burn against elapsed time, seasonality by account, and a month on month volume and rate split that dates every carrier's rate increase to the month. One standard library command rebuilds the database and writes 314 rows of CSV, and dashboard-spec.md specifies the Power BI page on top of it with the DAX written out.

**Python Finance Toolkit (Python, pandas).** Rebuilt the Excel budget variance pack in pandas over the same 432 budget lines, 432 actual lines and 1,358 transactions, as four modules behind one argparse entry point: variance with both materiality gates, a volume, mix and rate bridge on the two largest cost lines, a two method full year forecast, and three matplotlib charts. 21 pytest cases assert the pandas figures equal the figures the Excel verifier prints, to the rupee, across the Rs 387 million budget, the Rs 21.2 million adverse variance, all 11 material lines, both bridges closing to zero and the full top ten adverse ranking. Two independent builds of the same calculation catch the logic errors a second pair of eyes on one spreadsheet does not.
