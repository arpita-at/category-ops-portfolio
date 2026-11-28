"""Monday ops digest: one action list per brand manager, built from the other four projects.

For each brand it lists, most urgent first:
  1. short receipts whose claim window is closing (from the PO-to-GRN logic)
  2. POs expired or expiring with nothing shipped
  3. invoices that would fail the pre-ASN check
  4. SKU master data gaps to fix
  5. stock-out risks and dead stock (from the shortfall logic)

Run:  python weekly_digest.py --data ../data --asof 2026-11-30
Writes output/<brand>.md and output/summary.md (the summary is what GitHub Actions shows).
"""
import argparse
import csv
import datetime as dt
import os
import re
from collections import defaultdict

TARGET_DAYS, LEAD_DAYS, CLAIM_DAYS = 21, 7, 7


def read(folder, name):
    with open(os.path.join(folder, name), newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def add_workdays(day, n):
    while n:
        day += dt.timedelta(days=1)
        if day.weekday() < 5:
            n -= 1
    return day


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")


def build(data, root, asof):
    master = {r["sku"]: r for r in read(data, "sku_master.csv")}
    po = read(data, "po_lines.csv")
    po_brand = {r["po_no"]: r["brand"] for r in po}
    inv, asn, grn, grn_day = defaultdict(float), defaultdict(float), defaultdict(float), {}
    for r in read(data, "invoice_lines.csv"):
        inv[(r["po_no"], r["ean"])] += num(r["inv_qty"])
    for r in read(data, "asn_lines.csv"):
        asn[(r["po_no"], r["ean"])] += num(r["asn_qty"])
    for r in read(data, "grn_lines.csv"):
        k = (r["po_no"], r["ean"])
        grn[k] += num(r["accepted_qty"])
        grn_day[k] = max(grn_day.get(k, r["grn_date"]), r["grn_date"])

    items = defaultdict(lambda: defaultdict(list))   # brand -> section -> lines
    po_open = defaultdict(float)
    po_status = {}
    for r in po:
        k = (r["po_no"], r["ean"])
        short = inv[k] - grn[k]
        if short > 0 and grn[k] > 0:
            claim_by = add_workdays(dt.date.fromisoformat(grn_day[k]), CLAIM_DAYS)
            left = (claim_by - asof).days
            value = short * num(r["landing_price"])
            items[r["brand"]]["claims"].append((left, f'{r["po_no"]} {r["sku"]}: {short:g} units short (Rs {value:,.0f}), claim by {claim_by:%d %b}'
                                                      + (" - OVERDUE" if left < 0 else f" ({left} days left)")))
        open_qty = max(0.0, num(r["po_qty"]) - asn[k])
        po_open[r["sku"]] += open_qty
        days = (dt.date.fromisoformat(r["expiry_date"]) - asof).days
        po_status.setdefault(r["po_no"], [r["brand"], 0.0, days])[1] += open_qty
    for p, (brand, open_qty, days) in sorted(po_status.items()):
        if open_qty > 0 and days < 0:
            items[brand]["expiry"].append((days, f"{p}: expired {-days} days ago with {open_qty:g} units unshipped - ask the buyer to extend or cancel"))
        elif open_qty > 0 and days <= 7:
            items[brand]["expiry"].append((days, f"{p}: expires in {days} days with {open_qty:g} units unshipped - book dispatch now"))

    for r in read(os.path.join(root, "04-pre-asn-check", "output"), "failed_lines.csv"):
        brand = master.get(r["sku"], {}).get("brand") or po_brand.get(r["po_no"], "Unknown")  # invoice-level checks carry no SKU
        items[brand]["pre_asn"].append((0, f'{r["invoice_no"]} {r["sku"]} {r["check"]}: {r["suggested_fix"]}'))
    for r in read(os.path.join(root, "02-sku-master-checker", "output"), "gaps.csv"):
        items[r["brand"]]["master"].append((0, f'{r["sku"]} {r["rule"]} {r["rule_text"]}'))

    stock = {(r["sku"], r["channel"]): num(r["on_hand"]) for r in read(data, "stock_on_hand.csv")}
    for r in read(data, "sales_30d.csv"):
        units, on_hand = num(r["units_30d"]), stock[(r["sku"], r["channel"])]
        brand = master[r["sku"]]["brand"]
        open_qty = po_open[r["sku"]] if r["channel"] == "Quick commerce" else 0.0
        if units == 0 and on_hand > 0:
            items[brand]["stock"].append((999, f'{r["sku"]} {r["channel"]}: no sales in 30 days, {on_hand:g} on hand - plan a liquidation or return'))
        elif units > 0:
            cover = (on_hand + open_qty) / (units / 30)
            if cover < LEAD_DAYS:
                items[brand]["stock"].append((cover, f'{r["sku"]} {r["channel"]}: {cover:.1f} days of cover, below the {LEAD_DAYS}-day lead time - raise a PO'))

    owners = {m["brand"]: m["brand_owner"] for m in master.values()}
    titles = [("claims", "Short claims to raise"), ("expiry", "POs expiring or expired"), ("pre_asn", "Invoices that will fail the ASN"),
              ("master", "Master data to fix"), ("stock", "Stock-out risk and dead stock")]
    summary = [f"# Weekly ops digest - {asof:%d %b %Y}", "", "| Brand | Owner | " + " | ".join(t for _, t in titles) + " |",
               "| --- | --- | " + " | ".join("---" for _ in titles) + " |"]
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out, exist_ok=True)
    for brand in sorted(items):
        doc = [f"# {brand} - actions for the week of {asof:%d %b %Y}", "", f"For {owners.get(brand, 'the brand owner')}.", ""]
        for key, title in titles:
            rows = sorted(items[brand][key])
            doc += [f"## {title} ({len(rows)})", ""] + ([f"- {text}" for _, text in rows] or ["- Nothing this week."]) + [""]
        with open(os.path.join(out, f"{slug(brand)}.md"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(doc))
        summary.append(f"| {brand} | {owners.get(brand, '')} | " + " | ".join(str(len(items[brand][k])) for k, _ in titles) + " |")
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(summary) + "\n")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", default="../data")
    parser.add_argument("--asof", default="2026-11-30", help="the day the digest is for (YYYY-MM-DD)")
    args = parser.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    out = build(os.path.join(here, args.data) if not os.path.isabs(args.data) else args.data, os.path.dirname(here), dt.date.fromisoformat(args.asof))
    print(open(os.path.join(out, "summary.md"), encoding="utf-8").read())


if __name__ == "__main__":
    main()
