# Project 3: Shortfall Planner (Excel)

`Shortfall_Planner.xlsx` turns 30 day sales, stock on hand and open PO quantity into days
of cover and a SKU level shortfall per channel, rounds it to case pack and groups it into a
draft PO per vendor. 150 SKUs across 2 channels, 300 rows.

It answers two questions: which SKUs will run out before new stock can arrive, and how much
to order of each.

## Tabs

| Tab | What it holds |
|-----|---------------|
| **Exceptions** | Opens first. Stock-out risks and dead stock, each with a one line reason |
| **Settings** | Target cover days (21) and lead time days (7), plus a live count of exceptions |
| **Plan** | One row per SKU and channel, sorted by days of cover, lowest first |
| **Vendor PO draft** | Order qty and order value by vendor and SKU, ready to copy into a PO |
| `po_lines`, `asn_lines`, `sales_30d`, `stock_on_hand`, `sku_master` | Raw data |

## Formulas per SKU and channel

| Column | Formula |
|--------|---------|
| Daily rate | `=units_30d / 30` |
| Days of cover | `=IFERROR((on_hand + open_po_qty) / daily_rate, 999)` |
| Need | `=daily_rate * (target_days + lead_days) - on_hand - open_po_qty` |
| Shortfall qty | `=MAX(0, need)` |
| Order qty | `=CEILING(shortfall_qty, case_pack)`, with a guard so a case pack of 0 does not error |
| Order value Rs | `=order_qty * landing_price` |
| Flag | Dead stock if no sales in 30 days and stock on hand, else Stock-out risk if days of cover is below the lead time |

Open PO quantity is `MAX(0, po_qty - asn_qty)` per PO line, summed per SKU on the
`po_lines` tab, and pulled onto the **Quick commerce** row only, so it is never counted
twice. Brand, vendor, case pack and landing price are `VLOOKUP`s against the `sku_master`
tab, so a fix found by project 2 flows straight into the order quantity.

## Acceptance checks

- Three SKUs checked by hand give the same order quantity as the sheet.
- No negative order quantities. Every order is a whole number of cases.
- Changing target days on the Settings tab updates every row and the vendor draft.
- The stock-out and dead-stock SKUs in `answer_key.csv` are flagged: **5 stock-out risks on
  Quick commerce, 3 dead stock on Marketplace**.

Run `python ../verify.py` from the repo root to confirm the last one against the answer key.

## Rebuilding

```bash
pip install openpyxl
python build_planner.py --data ../data
python build_planner.py --data ../data --target-days 14 --lead-days 5
```

## Two minute demo

Show the five SKUs with the lowest cover, explain one row's maths out loud, change target
days from 21 to 14 on the Settings tab and show the vendor draft shrink.

## Not built

A separate target per channel, and a chart of the next four weeks of cover for the top 10
SKUs. Both were listed as stretch in the PRD. Add the per-channel target first if quick
commerce starts turning faster than the marketplace.
