"""Nightly replenishment: project 3 logic, run through the API.

Days of cover from 30-day sales, live stock and open PO quantity. Target 21 days,
lead time 7. Rounds to case pack and raises one PO per vendor, idempotent on
vendor plus ISO week, so running it twice in a week creates nothing the second time.
"""
import argparse
import csv
import math
import os
from collections import defaultdict

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data")
TARGET_DAYS, LEAD_DAYS = 21, 7


def read(name, folder=None):
    with open(os.path.join(folder or DATA, name), newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def plan(client, data_dir=None, target_days=TARGET_DAYS, lead_days=LEAD_DAYS):
    """Work out what to order. Returns a list of plan rows, highest need first."""
    sold = defaultdict(float)
    for row in read("sales_30d.csv", data_dir):
        sold[row["sku"]] += num(row["units_30d"])

    stock = {r["sku"]: r["on_hand"] for r in client.get("/stock").json()}
    open_po = defaultdict(float)
    for po in client.get("/purchase-orders", params={"status": "open"}).json():
        for line in po["lines"]:
            open_po[line["sku"]] += max(0.0, line["open_qty"] or 0.0)

    master = {r["sku"]: r for r in read("sku_master.csv", data_dir)}
    rows = []
    for sku, row in master.items():
        case_pack = int(num(row["case_pack"]))
        if case_pack <= 0:
            continue                      # project 2 rule R12 blocks ordering it
        daily = sold.get(sku, 0.0) / 30
        if daily <= 0:
            continue                      # no sales, nothing to replenish
        on_hand = stock.get(sku, 0.0)
        open_qty = open_po.get(sku, 0.0)
        need = daily * (target_days + lead_days) - on_hand - open_qty
        shortfall = max(0.0, need)
        if shortfall <= 0:
            continue
        order_qty = math.ceil(shortfall / case_pack) * case_pack
        rows.append({
            "sku": sku, "vendor": row["vendor"], "case_pack": case_pack,
            "daily_rate": round(daily, 3),
            "days_of_cover": round((on_hand + open_qty) / daily, 2),
            "shortfall_qty": round(shortfall, 2), "order_qty": order_qty,
            "order_value": round(order_qty * num(row["landing_price"]), 2),
        })
    rows.sort(key=lambda r: r["days_of_cover"])
    return rows


def run(client, data_dir=None, as_of=None, limit_skus=None):
    """Raise one PO per vendor. Returns a summary dict."""
    rows = plan(client, data_dir)
    if limit_skus is not None:
        rows = [r for r in rows if r["sku"] in set(limit_skus)]

    by_vendor = defaultdict(list)
    for row in rows:
        by_vendor[row["vendor"]].append(row)

    created, skipped, errors = [], [], []
    for vendor, lines in sorted(by_vendor.items()):
        body = {"vendor": vendor,
                "lines": [{"sku": l["sku"], "qty": l["order_qty"]} for l in lines]}
        if as_of:
            body["po_date"] = as_of
        response = client.post("/purchase-orders", json=body)
        if response.status_code == 201:
            data = response.json()
            (created if data["created"] else skipped).append(
                {"vendor": vendor, "po_no": data["po_no"], "lines": len(lines),
                 "value": round(sum(l["order_value"] for l in lines), 2)})
        else:
            errors.append({"vendor": vendor, "status": response.status_code,
                           "detail": response.json().get("detail")})

    return {"skus_below_target": len(rows), "vendors": len(by_vendor),
            "pos_created": created, "pos_skipped_idempotent": skipped, "errors": errors}


def main():
    import httpx
    parser = argparse.ArgumentParser(description="Raise replenishment POs through the API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--data", default=None)
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        summary = run(client, args.data)
    print(f"SKUs below target: {summary['skus_below_target']} across "
          f"{summary['vendors']} vendors")
    for po in summary["pos_created"]:
        print(f"  created {po['po_no']}  {po['vendor']:<24} {po['lines']:>3} lines  "
              f"Rs {po['value']:>12,.2f}")
    for po in summary["pos_skipped_idempotent"]:
        print(f"  skipped {po['po_no']}  {po['vendor']:<24} already raised this week")


if __name__ == "__main__":
    main()
