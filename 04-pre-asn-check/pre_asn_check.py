"""Pre-ASN Invoice Check.

Checks each invoice against its PO before the ASN is created and says PASS or
FAIL, with the reason for every failed line.

Run:  python pre_asn_check.py --data ../data
"""
import argparse
import csv
import os
from collections import defaultdict

PRICE_TOLERANCE = 0.50   # rupees per unit, per the buyer's PO terms
TOTAL_TOLERANCE = 1.00   # rupees on the invoice header, to allow for rounding

CHECKS = {
    "C1": "Invoice price differs from the PO landing price by more than Rs 0.50",
    "C2": "Invoice qty is more than the PO's open qty",
    "C3": "MRP in the SKU master differs from the PO's MRP",
    "C4": "Invoice price is above MRP",
    "C5": "Invoiced SKU is not on the PO",
    "C6": "EAN missing for an invoiced SKU",
    "C7": "Invoice header total differs from the sum of its lines",
    "C8": "GST rate on the SKU does not match its HSN",
}


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def build_context(data_dir=None, po_lines=None, master=None, hsn_map=None, asn_lines=None):
    """Everything the eight checks need besides the invoice itself.

    Pass a data_dir to read the CSV pack, or pass the pieces directly, which is what
    the Project 6 API does when it checks one customer ASN against live tables.
    """
    if data_dir is not None:
        po_lines = read_csv(os.path.join(data_dir, "po_lines.csv"))
        asn_lines = read_csv(os.path.join(data_dir, "asn_lines.csv"))
        master = {r["sku"]: r for r in read_csv(os.path.join(data_dir, "sku_master.csv"))}
        hsn_map = {r["hsn_prefix"]: num(r["gst_rate"])
                   for r in read_csv(os.path.join(data_dir, "hsn_gst_map.csv"))}

    # Quantity already declared to the buyer on ASNs raised before this invoice.
    asn_order = defaultdict(list)
    for row in asn_lines or []:
        asn_order[(row["po_no"], row["ean"])].append(
            (row["invoice_no"], num(row["asn_qty"]) or 0.0))

    return {
        "po_by_key": {(r["po_no"], r["sku"]): r for r in (po_lines or [])},
        "asn_order": asn_order,
        "master": master or {},
        "hsn_map": hsn_map or {},
    }


def check_invoice(head, lines, ctx):
    """Run C1 to C8 against one invoice. Returns a list of failed-line dicts."""
    po_by_key, asn_order = ctx["po_by_key"], ctx["asn_order"]
    master, hsn_map = ctx["master"], ctx["hsn_map"]

    invoice_no = head["invoice_no"]
    po_no = head["po_no"]
    line_total = round(sum((num(r["inv_qty"]) or 0) * (num(r["inv_price"]) or 0)
                           for r in lines), 2)
    header_total = num(head["invoice_total"]) or 0.0
    failures = []

    def fail(check, sku, found, expected, fix):
        failures.append({
            "invoice_no": invoice_no, "po_no": po_no, "sku": sku, "check": check,
            "check_text": CHECKS[check], "invoice_value": found,
            "expected_value": expected, "suggested_fix": fix,
        })

    # C7 is a header check, so it runs once per invoice.
    if abs(header_total - line_total) > TOTAL_TOLERANCE:
        fail("C7", "", f"header {header_total:,.2f}", f"sum of lines {line_total:,.2f}",
             f"Re-issue the invoice header at {line_total:,.2f} or add the missing line")

    for line in lines:
        sku = line["sku"]
        inv_qty = num(line["inv_qty"]) or 0.0
        inv_price = num(line["inv_price"]) or 0.0
        po_line = po_by_key.get((po_no, sku))

        if po_line is None:
            fail("C5", sku, f"{sku} on invoice", f"not on {po_no}",
                 f"Remove {sku} from the invoice, or ask the buyer to add it to {po_no}")
            continue

        po_price = num(po_line["landing_price"])
        po_mrp = num(po_line["mrp"])
        po_qty = num(po_line["po_qty"]) or 0.0
        ean = (line.get("ean") or "").strip()
        master_row = master.get(sku, {})
        master_mrp = num(master_row.get("mrp"))
        master_ean = (master_row.get("ean") or "").strip()
        hsn = (master_row.get("hsn") or "").strip()
        gst = num(master_row.get("gst_rate"))

        # C1 price against the PO
        if po_price is not None and abs(inv_price - po_price) > PRICE_TOLERANCE:
            fail("C1", sku, f"{inv_price:,.2f}", f"{po_price:,.2f}",
                 f"Re-price {sku} to the PO landing price {po_price:,.2f}, "
                 f"or get the buyer to revise {po_no}")

        # C2 quantity against what is still open on the PO
        already = sum(qty for inv, qty in ctx["asn_order"].get((po_no, ean), [])
                      if inv < invoice_no)
        open_qty = po_qty - already
        if inv_qty > open_qty:
            fail("C2", sku, f"invoiced {inv_qty:g}", f"open {open_qty:g} (PO {po_qty:g})",
                 f"Cut {sku} to {open_qty:g} units, or raise the PO quantity")

        # C3 master MRP against the PO's MRP
        if master_mrp is not None and po_mrp is not None and master_mrp != po_mrp:
            fail("C3", sku, f"master MRP {master_mrp:g}", f"PO MRP {po_mrp:g}",
                 f"Update MRP for {sku} from {master_mrp:g} to {po_mrp:g}")

        # C4 price against MRP
        mrp_for_check = master_mrp if master_mrp else po_mrp
        if mrp_for_check and inv_price > mrp_for_check:
            fail("C4", sku, f"{inv_price:,.2f}", f"MRP {mrp_for_check:g}",
                 f"Price {sku} at or below MRP {mrp_for_check:g}")

        # C6 EAN present in the master
        if not master_ean:
            fail("C6", sku, "blank in master", "13-digit EAN",
                 f"Add the EAN for {sku} to the item master before the ASN")

        # C8 GST against the HSN map
        if hsn[:4] in hsn_map and gst is not None and gst != hsn_map[hsn[:4]]:
            fail("C8", sku, f"{gst:g}% on HSN {hsn}", f"{hsn_map[hsn[:4]]:g}%",
                 f"Set GST for {sku} to {hsn_map[hsn[:4]]:g}% to match HSN {hsn}")

    return failures


def run(data_dir):
    """Check every invoice in the data pack against its PO."""
    ctx = build_context(data_dir)
    inv_lines = read_csv(os.path.join(data_dir, "invoice_lines.csv"))
    inv_heads = read_csv(os.path.join(data_dir, "invoice_headers.csv"))

    failures, status = [], {}
    for head in inv_heads:
        invoice_no = head["invoice_no"]
        lines = [r for r in inv_lines if r["invoice_no"] == invoice_no]
        failed_lines = check_invoice(head, lines, ctx)
        failures.extend(failed_lines)
        value_at_risk = round(sum((num(r["inv_qty"]) or 0) * (num(r["inv_price"]) or 0)
                                  for r in lines
                                  if any(f["sku"] == r["sku"] for f in failed_lines)), 2)
        status[invoice_no] = {
            "invoice_no": invoice_no, "po_no": head["po_no"],
            "result": "FAIL" if failed_lines else "PASS",
            "failed_lines": len(failed_lines),
            "invoice_total": f'{num(head["invoice_total"]) or 0.0:.2f}',
            "value_at_risk": f"{value_at_risk:.2f}",
        }

    return status, failures


def main():
    parser = argparse.ArgumentParser(description="Check invoices against their POs before the ASN.")
    parser.add_argument("--data", default="../data")
    parser.add_argument("--out", default="output")
    args = parser.parse_args()

    status, failures = run(args.data)
    os.makedirs(args.out, exist_ok=True)

    with open(os.path.join(args.out, "invoice_status.csv"), "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["invoice_no", "po_no", "result",
                                                "failed_lines", "invoice_total", "value_at_risk"])
        writer.writeheader()
        for row in sorted(status.values(), key=lambda r: r["invoice_no"]):
            writer.writerow(row)

    with open(os.path.join(args.out, "failed_lines.csv"), "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["invoice_no", "po_no", "sku", "check",
                                                "check_text", "invoice_value",
                                                "expected_value", "suggested_fix"])
        writer.writeheader()
        for row in sorted(failures, key=lambda r: (r["invoice_no"], r["check"], r["sku"])):
            writer.writerow(row)

    passed = sum(1 for r in status.values() if r["result"] == "PASS")
    failed = len(status) - passed
    at_risk = sum(float(r["value_at_risk"]) for r in status.values())
    print(f"Invoices checked: {len(status)}   passed: {passed}   failed: {failed}")
    print(f"Value at risk on failed lines: Rs {at_risk:,.2f}")
    by_check = defaultdict(int)
    for f in failures:
        by_check[f["check"]] += 1
    for code in sorted(by_check):
        print(f"  {code}  {CHECKS[code]:<62} {by_check[code]}")
    print(f"Written to {args.out}/invoice_status.csv and {args.out}/failed_lines.csv")


if __name__ == "__main__":
    main()
