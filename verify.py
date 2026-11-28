"""Check all four projects against data/answer_key.csv.

The two Excel projects hold live formulas, which Python cannot evaluate, so this
script recomputes the same arithmetic the sheets do and compares the result with
the answer key. If this passes and a sheet disagrees, the sheet has a formula bug.

Run:  python verify.py
"""
import csv
import datetime as dt
import importlib.util
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
ASOF = dt.date(2026, 11, 30)       # the date the answer key assumes
TARGET_DAYS, LEAD_DAYS = 21, 7


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read(path):
    with open(os.path.join(DATA, path), newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def p1():
    """PO-to-GRN tracker: short, excess, expired and expiring lines."""
    inv, asn, grn = defaultdict(float), defaultdict(float), defaultdict(float)
    for r in read("invoice_lines.csv"):
        inv[(r["po_no"], r["ean"])] += num(r["inv_qty"])
    for r in read("asn_lines.csv"):
        asn[(r["po_no"], r["ean"])] += num(r["asn_qty"])
    for r in read("grn_lines.csv"):
        grn[(r["po_no"], r["ean"])] += num(r["accepted_qty"])

    found, seen_po = set(), set()
    for r in read("po_lines.csv"):
        key = (r["po_no"], r["ean"])
        line = f'{r["po_no"]}|{r["ean"]}'
        short = max(0.0, inv[key] - grn[key])
        excess = max(0.0, grn[key] - inv[key])
        open_qty = max(0.0, num(r["po_qty"]) - asn[key])
        days = (dt.date.fromisoformat(r["expiry_date"]) - ASOF).days
        if short > 0:
            found.add((line, "SHORT"))
        if excess > 0:
            found.add((line, "EXCESS"))
        if open_qty > 0 and days <= 7 and r["po_no"] not in seen_po:
            seen_po.add(r["po_no"])
            found.add((r["po_no"], "EXPIRED" if days < 0 else "EXPIRING"))
    return found


def p2():
    checker = load("checker", os.path.join(ROOT, "02-sku-master-checker", "checker.py"))
    return {(g["sku"], g["rule"]) for g in checker.check_master(DATA)}


def p3():
    """Shortfall planner: stock-out risks and dead stock at the default settings."""
    asn = defaultdict(float)
    for r in read("asn_lines.csv"):
        asn[(r["po_no"], r["ean"])] += num(r["asn_qty"])
    open_po = defaultdict(float)
    for r in read("po_lines.csv"):
        open_po[r["sku"]] += max(0.0, num(r["po_qty"]) - asn[(r["po_no"], r["ean"])])
    sold = {(r["sku"], r["channel"]): num(r["units_30d"]) for r in read("sales_30d.csv")}
    held = {(r["sku"], r["channel"]): num(r["on_hand"]) for r in read("stock_on_hand.csv")}

    found = set()
    for sku, channel in sorted(set(sold) | set(held)):
        units = sold.get((sku, channel), 0.0)
        on_hand = held.get((sku, channel), 0.0)
        open_qty = open_po.get(sku, 0.0) if channel == "Quick commerce" else 0.0
        daily = units / 30
        cover = (on_hand + open_qty) / daily if daily else 999
        if units == 0 and on_hand > 0:
            found.add((f"{sku}|{channel}", "DEAD_STOCK"))
        elif cover < LEAD_DAYS:
            found.add((f"{sku}|{channel}", "STOCKOUT_RISK"))
    return found


def p4():
    check = load("pre_asn_check", os.path.join(ROOT, "04-pre-asn-check", "pre_asn_check.py"))
    _, failures = check.run(DATA)
    return {(f["invoice_no"], f["check"], f["sku"]) for f in failures}


def main():
    key = defaultdict(set)
    for row in read("answer_key.csv"):
        project, entity, case, detail = (row["project"], row["entity"],
                                         row["rule_or_case"], row["detail"])
        if project == "P4":
            sku = re.search(r"SKU\d+", detail)
            key["P4"].add((entity, case, sku.group(0) if sku else ""))
        else:
            key[project].add((entity, case))

    got = {"P1": p1(), "P2": p2(), "P3": p3(), "P4": p4()}
    labels = {"P1": "PO-to-GRN tracker", "P2": "SKU master checker",
              "P3": "Shortfall planner", "P4": "Pre-ASN invoice check"}

    ok = True
    for project in ("P1", "P2", "P3", "P4"):
        missed = key[project] - got[project]
        extra = got[project] - key[project]
        mark = "PASS" if not missed and not extra else "FAIL"
        ok &= mark == "PASS"
        print(f"{mark}  {project} {labels[project]:<24} "
              f"expected {len(key[project]):>2}, found {len(got[project]):>2}")
        for item in sorted(missed):
            print(f"        missed: {item}")
        for item in sorted(extra):
            print(f"        extra : {item}")

    total_key = sum(len(v) for v in key.values())
    total_got = sum(len(v) for v in got.values())
    print(f"\n{'All 75 answer-key rows matched' if ok else 'Mismatch'}: "
          f"{total_got} found against {total_key} expected.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
