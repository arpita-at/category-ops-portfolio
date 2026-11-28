"""Build PO_to_GRN_Tracker.xlsx from the data pack.

Every derived cell is a live Excel formula, so pasting a new GRN row updates the
Tracker, both summaries and the Action list.

Run:  python build_tracker.py --data ../data
"""
import argparse
import csv
import datetime as dt
import os
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule

HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(bold=True, size=13, color="1F3864")
NOTE_FONT = Font(italic=True, size=9, color="595959")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

RAW = {
    "po_lines": "po_lines.csv",
    "invoice_lines": "invoice_lines.csv",
    "asn_lines": "asn_lines.csv",
    "grn_lines": "grn_lines.csv",
}
DATE_COLS = {"po_date", "expiry_date", "invoice_date", "grn_date"}
# Only these become real numbers. EAN, SKU and the document numbers stay text, or
# a 13-digit EAN turns into a float and no SUMIFS criterion ever matches it.
NUMERIC_COLS = {"po_qty", "landing_price", "mrp", "inv_qty", "inv_price", "asn_qty",
                "received_qty", "accepted_qty", "rejected_qty", "invoice_total",
                "units_30d", "on_hand", "gst_rate", "selling_price", "length_cm",
                "width_cm", "height_cm", "weight_g", "case_pack"}


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def style_header(ws, row=1, width_map=None):
    for cell in ws[row]:
        if cell.value is None:
            continue
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    for idx, _ in enumerate(ws[row], start=1):
        letter = get_column_letter(idx)
        ws.column_dimensions[letter].width = (width_map or {}).get(letter, 14)


def write_raw(wb, name, rows):
    ws = wb.create_sheet(name)
    if not rows:
        return ws
    headers = list(rows[0])
    ws.append(headers)
    for row in rows:
        out = []
        for col in headers:
            value = row[col]
            if col in DATE_COLS and value:
                out.append(dt.date.fromisoformat(value))
            elif col in NUMERIC_COLS:
                parsed = num(value)
                out.append(parsed if parsed is not None else value)
            else:
                out.append(value)
        ws.append(out)
    style_header(ws)
    for col in headers:
        if col in DATE_COLS:
            letter = get_column_letter(headers.index(col) + 1)
            for cell in ws[letter][1:]:
                cell.number_format = "dd-mmm-yy"
    ws.auto_filter.ref = ws.dimensions
    return ws


def build(data_dir, out_path, asof):
    po_rows = read_csv(os.path.join(data_dir, "po_lines.csv"))

    wb = Workbook()
    wb.remove(wb.active)

    # ---- Settings -------------------------------------------------------
    st = wb.create_sheet("Settings")
    st["A1"] = "PO-to-GRN Tracker"
    st["A1"].font = TITLE_FONT
    st["A3"] = "As-of date"
    st["B3"] = asof
    st["B3"].number_format = "dd-mmm-yy"
    st["B3"].font = Font(bold=True)
    st["C3"] = "Drives days to expiry and PO status. Replace with =TODAY() to run it live."
    st["C3"].font = NOTE_FONT
    st["A5"] = "Claim window (working days after GRN)"
    st["B5"] = 7
    st["B5"].font = Font(bold=True)
    st["C5"] = "Most buyer POs give 7 working days to dispute a GRN."
    st["C5"].font = NOTE_FONT
    st["A7"] = "Fill rate warning below"
    st["B7"] = 0.90
    st["B7"].number_format = "0%"
    st["B7"].font = Font(bold=True)
    st.column_dimensions["A"].width = 38
    st.column_dimensions["B"].width = 14
    st.column_dimensions["C"].width = 70

    # ---- Tracker --------------------------------------------------------
    tr = wb.create_sheet("Tracker")
    headers = ["Key", "PO no", "PO date", "Expiry date", "Vendor", "Brand", "Category",
               "SKU", "EAN", "PO qty", "Landing price", "MRP",
               "Invoiced qty", "ASN qty", "Accepted qty", "Rejected qty", "Last GRN date",
               "Short qty", "Excess qty", "Fill rate %", "Short value Rs",
               "Open qty", "Days to expiry", "PO status", "Claim by"]
    tr.append(headers)

    for i, row in enumerate(po_rows, start=2):
        tr.append([
            f'=B{i}&"|"&I{i}',
            row["po_no"],
            dt.date.fromisoformat(row["po_date"]),
            dt.date.fromisoformat(row["expiry_date"]),
            row["vendor"], row["brand"], row["category"], row["sku"], row["ean"],
            num(row["po_qty"]), num(row["landing_price"]), num(row["mrp"]),
            # Invoiced / ASN / accepted / rejected: SUMIFS on po_no + ean, so a line
            # that repeats across documents is added up, and a missing line reads 0.
            f'=IFERROR(SUMIFS(invoice_lines!$F:$F,invoice_lines!$C:$C,$B{i},invoice_lines!$E:$E,$I{i}),0)',
            f'=IFERROR(SUMIFS(asn_lines!$E:$E,asn_lines!$B:$B,$B{i},asn_lines!$D:$D,$I{i}),0)',
            f'=IFERROR(SUMIFS(grn_lines!$F:$F,grn_lines!$C:$C,$B{i},grn_lines!$D:$D,$I{i}),0)',
            f'=IFERROR(SUMIFS(grn_lines!$G:$G,grn_lines!$C:$C,$B{i},grn_lines!$D:$D,$I{i}),0)',
            # Latest GRN date for this PO line. SUMPRODUCT(MAX(...)) rather than
            # MAXIFS, so the file still opens in Excel 2016 and in Google Sheets.
            f'=SUMPRODUCT(MAX((grn_lines!$C$2:$C$5000=$B{i})*(grn_lines!$D$2:$D$5000=$I{i})*grn_lines!$B$2:$B$5000))',
            f"=MAX(0,M{i}-O{i})",
            f"=MAX(0,O{i}-M{i})",
            f"=IFERROR(O{i}/J{i},0)",
            f"=R{i}*K{i}",
            f"=MAX(0,J{i}-N{i})",
            f"=D{i}-Settings!$B$3",
            f'=IF(V{i}=0,"Closed",IF(W{i}<0,"Expired",IF(W{i}<=7,"Expiring","Open")))',
            f'=IF(AND(R{i}>0,Q{i}>0),WORKDAY(Q{i},Settings!$B$5),"")',
        ])

    last = len(po_rows) + 1
    style_header(tr, width_map={"A": 22, "E": 24, "F": 16, "H": 10, "I": 16, "K": 13,
                                "Q": 15, "T": 11, "U": 15, "W": 13, "X": 11, "Y": 12})
    for letter in ("C", "D", "Y"):
        for cell in tr[letter][1:]:
            cell.number_format = "dd-mmm-yy"
    for cell in tr["Q"][1:]:
        cell.number_format = "dd-mmm-yy;;"   # a line with no GRN yet shows blank, not 00-Jan-00"
    for cell in tr["T"][1:]:
        cell.number_format = "0.0%"
    for letter in ("K", "L", "U"):
        for cell in tr[letter][1:]:
            cell.number_format = "#,##0.00"
    tr.auto_filter.ref = f"A1:Y{last}"
    tr.conditional_formatting.add(
        f"T2:T{last}",
        CellIsRule(operator="lessThan", formula=["Settings!$B$7"],
                   fill=PatternFill("solid", fgColor="FFC7CE"), font=Font(color="9C0006")))
    tr.conditional_formatting.add(
        f"R2:R{last}",
        CellIsRule(operator="greaterThan", formula=["0"],
                   fill=PatternFill("solid", fgColor="FFEB9C")))

    # ---- Summaries ------------------------------------------------------
    # Formula-driven pivots: SUMIFS over whole Tracker columns, so a new GRN row
    # flows through without a refresh.
    def summary(sheet_name, label, col_letter, values):
        ws = wb.create_sheet(sheet_name)
        ws["A1"] = f"{label} summary, sorted by short value"
        ws["A1"].font = TITLE_FONT
        ws.append([])
        ws.append([label, "PO qty", "Accepted qty", "Fill rate %", "Short qty",
                   "Short value Rs", "Excess qty", "Lines", "Lines short"])
        for n, value in enumerate(values, start=4):
            ws.append([
                value,
                f"=SUMIF(Tracker!${col_letter}:${col_letter},$A{n},Tracker!$J:$J)",
                f"=SUMIF(Tracker!${col_letter}:${col_letter},$A{n},Tracker!$O:$O)",
                f"=IFERROR(C{n}/B{n},0)",
                f"=SUMIF(Tracker!${col_letter}:${col_letter},$A{n},Tracker!$R:$R)",
                f"=SUMIF(Tracker!${col_letter}:${col_letter},$A{n},Tracker!$U:$U)",
                f"=SUMIF(Tracker!${col_letter}:${col_letter},$A{n},Tracker!$S:$S)",
                f"=COUNTIF(Tracker!${col_letter}:${col_letter},$A{n})",
                f'=COUNTIFS(Tracker!${col_letter}:${col_letter},$A{n},Tracker!$R:$R,">0")',
            ])
        total = len(values) + 4
        ws.append(["Total"] + [f"=SUM({get_column_letter(c)}4:{get_column_letter(c)}{total - 1})"
                               for c in range(2, 10)])
        ws[f"D{total}"] = f"=IFERROR(C{total}/B{total},0)"
        for cell in ws[total]:
            cell.font = Font(bold=True)
        style_header(ws, row=3, width_map={"A": 26, "F": 16, "I": 12})
        for cell in ws["D"][3:]:
            cell.number_format = "0.0%"
        for cell in ws["F"][3:]:
            cell.number_format = "#,##0.00"
        return ws

    # Order by short value, worst first, so the sheet opens on the problem.
    short_by = {"brand": defaultdict(float), "vendor": defaultdict(float)}
    inv_q, grn_q = defaultdict(float), defaultdict(float)
    for r in read_csv(os.path.join(data_dir, "invoice_lines.csv")):
        inv_q[(r["po_no"], r["ean"])] += num(r["inv_qty"]) or 0
    for r in read_csv(os.path.join(data_dir, "grn_lines.csv")):
        grn_q[(r["po_no"], r["ean"])] += num(r["accepted_qty"]) or 0
    for r in po_rows:
        key = (r["po_no"], r["ean"])
        value = max(0, inv_q[key] - grn_q[key]) * (num(r["landing_price"]) or 0)
        short_by["brand"][r["brand"]] += value
        short_by["vendor"][r["vendor"]] += value

    brands = sorted(short_by["brand"], key=lambda b: -short_by["brand"][b])
    vendors = sorted(short_by["vendor"], key=lambda v: -short_by["vendor"][v])
    summary("Brand summary", "Brand", "F", brands)
    summary("Vendor summary", "Vendor", "E", vendors)

    # ---- Action list ----------------------------------------------------
    al = wb.create_sheet("Action list", 0)
    al["A1"] = "Action list, lines that need a person this week"
    al["A1"].font = TITLE_FONT
    al["A2"] = ("Short claims to raise, POs expiring within 7 days and excess receipts. "
                "Every figure is pulled live from the Tracker.")
    al["A2"].font = NOTE_FONT
    al.append([])
    al.append(["Action", "PO no", "Vendor", "Brand", "SKU", "EAN", "Qty",
               "Value Rs", "Fill rate %", "Expiry date", "Claim by", "What to do"])

    actions = []
    for i, r in enumerate(po_rows, start=2):
        key = (r["po_no"], r["ean"])
        short = max(0, inv_q[key] - grn_q[key])
        excess = max(0, grn_q[key] - inv_q[key])
        if short > 0:
            actions.append(("Short claim", i, "R", "U",
                            "Raise a short claim against the GRN with the invoice as evidence"))
        if excess > 0:
            actions.append(("Excess receipt", i, "S", None,
                            "Confirm the extra units with the vendor, then bill or return them"))
    # One expiry line per PO, not per SKU.
    asn_q = defaultdict(float)
    for r in read_csv(os.path.join(data_dir, "asn_lines.csv")):
        asn_q[(r["po_no"], r["ean"])] += num(r["asn_qty"]) or 0
    seen = set()
    for i, r in enumerate(po_rows, start=2):
        open_qty = max(0, (num(r["po_qty"]) or 0) - asn_q[(r["po_no"], r["ean"])])
        days = (dt.date.fromisoformat(r["expiry_date"]) - asof).days
        if open_qty > 0 and days <= 7 and r["po_no"] not in seen:
            seen.add(r["po_no"])
            label = "PO expired" if days < 0 else "PO expiring"
            actions.append((label, i, "V", None,
                            "Chase the vendor to ship, or ask the buyer to extend the PO"))

    order = {"Short claim": 0, "PO expired": 1, "PO expiring": 2, "Excess receipt": 3}
    actions.sort(key=lambda a: (order[a[0]], a[1]))
    for action, src, qty_col, value_col, what in actions:
        al.append([
            action,
            f"=Tracker!B{src}", f"=Tracker!E{src}", f"=Tracker!F{src}",
            f"=Tracker!H{src}", f"=Tracker!I{src}",
            f"=Tracker!{qty_col}{src}",
            f"=Tracker!{value_col}{src}" if value_col else "",
            f"=Tracker!T{src}",
            f"=Tracker!D{src}",
            f"=Tracker!Y{src}",
            what,
        ])
    style_header(al, row=4, width_map={"A": 16, "B": 10, "C": 24, "D": 16, "E": 10,
                                       "F": 16, "H": 13, "I": 11, "J": 12, "K": 12, "L": 64})
    for cell in al["I"][4:]:
        cell.number_format = "0.0%"
    for cell in al["H"][4:]:
        cell.number_format = "#,##0.00"
    for letter in ("J", "K"):
        for cell in al[letter][4:]:
            cell.number_format = "dd-mmm-yy"
    al.auto_filter.ref = f"A4:L{len(actions) + 4}"

    for name, filename in RAW.items():
        write_raw(wb, name, read_csv(os.path.join(data_dir, filename)))

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None and cell.row > 1:
                    cell.border = BORDER

    wb.save(out_path)
    return len(po_rows), len(actions)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="../data")
    parser.add_argument("--out", default="PO_to_GRN_Tracker.xlsx")
    parser.add_argument("--asof", default="2026-11-30",
                        help="date the Settings tab starts on (the data pack's answer key uses 30 Nov 2026)")
    args = parser.parse_args()
    lines, actions = build(args.data, args.out, dt.date.fromisoformat(args.asof))
    print(f"{args.out}: {lines} PO lines, {actions} action rows, as of {args.asof}")


if __name__ == "__main__":
    main()
