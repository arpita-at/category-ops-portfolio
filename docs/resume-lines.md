# Resume lines

Six lines, one per project, with the counts the repo actually produces.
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

**Auto-Replenishment Service (API).** Built a FastAPI service of 18 endpoints that runs procure to pay and order to cash over one SQLite stock ledger: days of cover across 300 SKUs raises one idempotent PO per vendor per week in whole case packs (16 SKUs below target, 6 POs a run), short GRNs open claims dated 7 working days out, and accepted customer claims are netted off cash applied. The 12 master data rules and 8 pre-ASN checks are imported from the earlier projects and enforced at the point of writing, not reported after, and 7 pytest acceptance tests plus the 75-case answer key run on every push.
