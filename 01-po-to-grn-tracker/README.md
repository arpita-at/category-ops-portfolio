# Project 1: PO-to-GRN Tracker (Excel)

`PO_to_GRN_Tracker.xlsx` shows, for every PO line, what was ordered, invoiced, declared on
the ASN and accepted at GRN, and what is short, in rupees. 20 POs, 150 PO lines, 150 SKUs,
3 brands.

A category ops person opens it on Monday and knows which brands and vendors are short,
which POs are about to expire, and which short claims must be raised this week.

## Tabs

| Tab | What it holds |
|-----|---------------|
| **Action list** | Opens first. Short claims, POs expiring within 7 days, excess receipts, with the claim-by date and what to do |
| **Settings** | As-of date, claim window in working days, fill rate warning threshold |
| **Tracker** | One row per PO line. Key is `po_no & "|" & ean` |
| **Brand summary** | PO qty, accepted qty, fill rate, short qty, short value, sorted worst first |
| **Vendor summary** | The same, by vendor |
| `po_lines`, `invoice_lines`, `asn_lines`, `grn_lines` | Raw data, pasted as is |

## Tracker columns

| Column | Formula |
|--------|---------|
| Invoiced / ASN / Accepted / Rejected qty | `SUMIFS` on PO number plus EAN, wrapped in `IFERROR` so a missing line reads 0, never `#N/A` |
| Last GRN date | `SUMPRODUCT(MAX(...))` over the GRN tab |
| Short qty | `=MAX(0, invoiced - accepted)` |
| Excess qty | `=MAX(0, accepted - invoiced)` |
| Fill rate % | `=IFERROR(accepted / po_qty, 0)` |
| Short value Rs | `=short_qty * landing_price` |
| Open qty | `=MAX(0, po_qty - asn_qty)` |
| Days to expiry | `=expiry_date - Settings!$B$3` |
| PO status | Closed if open qty is 0, Expired if days to expiry is below 0, Expiring if 7 or fewer, else Open |
| Claim by | `=WORKDAY(last_grn_date, Settings!$B$5)` when short qty is above 0 |

`SUMIFS` matches on two criteria rather than a helper key column, so pasting a new GRN row
at the bottom of the `grn_lines` tab updates the Tracker, both summaries and the Action
list with no extra step. The summaries are `SUMIF` over whole Tracker columns, so they
behave like a pivot but need no refresh.

## Acceptance checks

- Total accepted on the Tracker equals the sum of `grn_lines.accepted_qty`: **8,160 units**.
- Every short, excess, expiring and expired case in `answer_key.csv` appears on the Action
  list, and nothing else does: **6 short, 2 excess, PO26005 expired, PO26019 expiring**.
- No `#N/A` or `#DIV/0!` anywhere. Every lookup is wrapped in `IFERROR`, and fill rate
  divides inside `IFERROR`.
- The summaries recalculate when a new GRN row is pasted in.

Run `python ../verify.py` from the repo root to confirm the first two against the answer key.

## Rebuilding

```bash
pip install openpyxl
python build_tracker.py --data ../data            # as of 30 Nov 2026
python build_tracker.py --data ../data --asof 2026-12-15
```

## Two minute demo

Open the Brand summary, take the brand with the lowest fill rate, drill into its worst
vendor, show the short SKUs with their rupee value and claim-by date, then show one PO
about to expire.
