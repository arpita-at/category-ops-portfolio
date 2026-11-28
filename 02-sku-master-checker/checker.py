"""SKU Master Data Gap Checker.

Reads the SKU master and lists every data gap per SKU, with the rule broken and
the brand owner who must fix it, before any PO or ASN goes out.

Run:  python checker.py --data ../data
"""
import argparse
import csv
import os
from collections import defaultdict

# ---------------------------------------------------------------------------
# Rules. Adding a rule is one line here plus one check function below.
# ---------------------------------------------------------------------------
RULES = [
    ("R1",  "EAN missing",                         "EAN present"),
    ("R2",  "EAN not 13 digits",                   "13 digits"),
    ("R3",  "EAN check digit wrong",               "valid EAN-13 check digit"),
    ("R4",  "Same EAN on two SKUs",                "EAN unique per SKU"),
    ("R5",  "HSN missing or not 4-8 digits",       "4 to 8 digits"),
    ("R6",  "GST rate does not match the HSN map", "rate from hsn_gst_map.csv"),
    ("R7",  "MRP missing or zero",                 "MRP greater than 0"),
    ("R8",  "Landing price above MRP",             "landing price at or below MRP"),
    ("R9",  "Selling price above MRP",             "selling price at or below MRP"),
    ("R10", "MRP differs from the MRP on an open PO", "master MRP equals PO MRP"),
    ("R11", "Length, width, height or weight missing", "all four present"),
    ("R12", "Case pack missing or zero",           "case pack greater than 0"),
]
RULE_TEXT = {code: desc for code, desc, _ in RULES}
RULE_EXPECT = {code: exp for code, _, exp in RULES}


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    """Return a float, or None when the cell is blank or not a number."""
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def ean13_check_digit(first12):
    """EAN-13: weight the first 12 digits 1,3,1,3..., then round up to a multiple of 10."""
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(first12))
    return (10 - total % 10) % 10


def build_context(data_dir=None, skus=None, hsn_map=None, po_mrp=None):
    """Everything the per-SKU rules need beyond the SKU row itself.

    Pass a data_dir to read the CSV pack, or pass the three pieces directly, which
    is what the Project 6 API does when it checks one SKU before writing it.
    """
    if data_dir is not None:
        skus = read_csv(os.path.join(data_dir, "sku_master.csv"))
        hsn_map = {r["hsn_prefix"]: num(r["gst_rate"])
                   for r in read_csv(os.path.join(data_dir, "hsn_gst_map.csv"))}
        po_mrp = defaultdict(list)
        for line in read_csv(os.path.join(data_dir, "po_lines.csv")):
            mrp = num(line.get("mrp"))
            if mrp is not None:
                po_mrp[line["sku"]].append((line["po_no"], mrp))

    # R4 needs every SKU that shares an EAN, so index first.
    by_ean = defaultdict(list)
    for row in skus or []:
        ean = (row.get("ean") or "").strip()
        if ean:
            by_ean[ean].append(row["sku"])

    return {"by_ean": by_ean, "hsn_map": hsn_map or {},
            "po_mrp": po_mrp if po_mrp is not None else defaultdict(list)}


def check_sku(row, ctx):
    """Run all twelve rules against one SKU row. Returns a list of gap dicts."""
    by_ean, hsn_map, po_mrp = ctx["by_ean"], ctx["hsn_map"], ctx["po_mrp"]
    gaps = []

    def flag(row, rule, found, expected):
        gaps.append({
            "sku": row["sku"],
            "brand": row.get("brand", ""),
            "rule": rule,
            "rule_text": RULE_TEXT[rule],
            "found": found,
            "expected": expected,
            "owner": row.get("brand_owner", ""),
        })

    if True:
        ean = (row.get("ean") or "").strip()
        hsn = (row.get("hsn") or "").strip()
        gst = num(row.get("gst_rate"))
        mrp = num(row.get("mrp"))
        landing = num(row.get("landing_price"))
        selling = num(row.get("selling_price"))

        # --- EAN -----------------------------------------------------------
        if not ean:
            flag(row, "R1", "blank", RULE_EXPECT["R1"])
        elif not ean.isdigit() or len(ean) != 13:
            flag(row, "R2", f"{ean} ({len(ean)} digits)", RULE_EXPECT["R2"])
        else:
            if int(ean[12]) != ean13_check_digit(ean[:12]):
                flag(row, "R3", f"{ean} (check digit {ean[12]})",
                     f"check digit {ean13_check_digit(ean[:12])}")
            others = [s for s in by_ean[ean] if s != row["sku"]]
            if others:
                flag(row, "R4", f"{ean} shared with {', '.join(sorted(others))}", RULE_EXPECT["R4"])

        # --- Tax -----------------------------------------------------------
        if not hsn.isdigit() or not (4 <= len(hsn) <= 8):
            flag(row, "R5", hsn or "blank", RULE_EXPECT["R5"])
        else:
            expected_gst = hsn_map.get(hsn[:4])
            if expected_gst is not None and gst is not None and gst != expected_gst:
                flag(row, "R6", f"{gst:g}% on HSN {hsn}", f"{expected_gst:g}%")

        # --- Price ---------------------------------------------------------
        if mrp is None or mrp == 0:
            flag(row, "R7", "0" if mrp == 0 else "blank", RULE_EXPECT["R7"])
        else:
            if landing is not None and landing > mrp:
                flag(row, "R8", f"landing {landing:g} vs MRP {mrp:g}", RULE_EXPECT["R8"])
            if selling is not None and selling > mrp:
                flag(row, "R9", f"selling {selling:g} vs MRP {mrp:g}", RULE_EXPECT["R9"])
            for po_no, po_value in po_mrp.get(row["sku"], []):
                if po_value != mrp:
                    flag(row, "R10", f"master {mrp:g} vs PO {po_no} MRP {po_value:g}",
                         f"MRP {po_value:g}")

        # --- Logistics -------------------------------------------------------
        if any(num(row.get(c)) in (None, 0) for c in ("length_cm", "width_cm", "height_cm", "weight_g")):
            missing = [c for c in ("length_cm", "width_cm", "height_cm", "weight_g")
                       if num(row.get(c)) in (None, 0)]
            flag(row, "R11", "missing " + ", ".join(missing), RULE_EXPECT["R11"])

        if num(row.get("case_pack")) in (None, 0):
            flag(row, "R12", "blank or 0", RULE_EXPECT["R12"])

    return gaps


def check_master(data_dir):
    """Run the rules over the whole SKU master in the data pack."""
    ctx = build_context(data_dir)
    gaps = []
    for row in read_csv(os.path.join(data_dir, "sku_master.csv")):
        gaps.extend(check_sku(row, ctx))
    return gaps


def write_outputs(gaps, out_dir):
    os.makedirs(os.path.join(out_dir, "messages"), exist_ok=True)

    with open(os.path.join(out_dir, "gaps.csv"), "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["sku", "brand", "rule", "rule_text",
                                                "found", "expected", "owner"])
        writer.writeheader()
        writer.writerows(sorted(gaps, key=lambda g: (g["brand"], g["rule"], g["sku"])))

    counts = defaultdict(int)
    for gap in gaps:
        counts[(gap["brand"], gap["rule"])] += 1
    with open(os.path.join(out_dir, "summary_by_brand.csv"), "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["brand", "rule", "rule_text", "gaps"])
        for (brand, rule), count in sorted(counts.items()):
            writer.writerow([brand, rule, RULE_TEXT[rule], count])

    by_owner = defaultdict(list)
    for gap in gaps:
        by_owner[gap["owner"]].append(gap)
    for owner, items in by_owner.items():
        slug = "".join(ch if ch.isalnum() else "_" for ch in owner).strip("_")
        lines = [f"Hi {owner.split(' (')[0]},", "",
                 f"{len(items)} SKUs in the master need a fix before the next PO or ASN goes out.", ""]
        for gap in sorted(items, key=lambda g: (g["rule"], g["sku"])):
            lines.append(f"- {gap['sku']}  {gap['rule']} {gap['rule_text']}: "
                         f"found {gap['found']}, expected {gap['expected']}")
        lines += ["", "Each one blocks either the invoice, the ASN or the warehouse receipt.",
                  "Please correct them in the item master and reply here once done.", "", "Thanks,", "Arpita"]
        with open(os.path.join(out_dir, "messages", f"{slug}.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

    return len(by_owner)


def main():
    parser = argparse.ArgumentParser(description="Find data gaps in the SKU master.")
    parser.add_argument("--data", default="../data", help="folder holding the CSV data pack")
    parser.add_argument("--out", default="output", help="folder to write gaps.csv and the owner notes")
    args = parser.parse_args()

    gaps = check_master(args.data)
    owners = write_outputs(gaps, args.out)

    by_rule = defaultdict(int)
    for gap in gaps:
        by_rule[gap["rule"]] += 1
    skus_hit = len({g["sku"] for g in gaps})

    print(f"Gaps found: {len(gaps)} across {skus_hit} SKUs, routed to {owners} brand owners")
    for code, desc, _ in RULES:
        if by_rule[code]:
            print(f"  {code:<4} {desc:<42} {by_rule[code]}")
    print(f"Written to {args.out}/gaps.csv, {args.out}/summary_by_brand.csv, {args.out}/messages/")


if __name__ == "__main__":
    main()
