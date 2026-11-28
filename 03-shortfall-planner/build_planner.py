"""Build Shortfall_Planner.xlsx from the data pack.

Turns 30-day sales, stock on hand and open PO quantity into days of cover and a
SKU-level shortfall per channel, rounds to case pack and drafts a vendor-wise PO.
Every derived cell is a live formula, so changing the target cover days on the
Settings tab updates the Plan, the vendor draft and the exceptions.

Run:  python build_planner.py --data ../data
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

DATE_COLS = {"po_date", "expiry_date", "invoice_date", "grn_date"}
NUMERIC_COLS = {"po_qty", "landing_price", "mrp", "asn_qty", "units_30d", "on_hand",
                "gst_rate", "selling_price", "length_cm", "width_cm", "height_cm",
                "weight_g", "case_pack"}

TARGET_DAYS_DEFAULT = 21
LEAD_DAYS_DEFAULT = 7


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
        ws.column_dimensions[get_column_letter(idx)].width = (width_map or {}).get(
            get_column_letter(idx), 14)


def write_raw(wb, name, rows, extra_header=None, extra_formula=None):
    ws = wb.create_sheet(name)
    headers = list(rows[0]) + ([extra_header] if extra_header else [])
    ws.append(headers)
    for i, row in enumerate(rows, start=2):
        out = []
        for col in list(rows[0]):
            value = row[col]
            if col in DATE_COLS and value:
                out.append(dt.date.fromisoformat(value))
            elif col in NUMERIC_COLS:
                parsed = num(value)
                out.append(parsed if parsed is not None else value)
            else:
                out.append(value)
        if extra_formula:
            out.append(extra_formula.format(row=i))
        ws.append(out)
    style_header(ws)
    for col in headers:
        if col in DATE_COLS:
            for cell in ws[get_column_letter(headers.index(col) + 1)][1:]:
                cell.number_format = "dd-mmm-yy"
    ws.auto_filter.ref = ws.dimensions
    return ws


def build(data_dir, out_path, target_days, lead_days):
    sales = read_csv(os.path.join(data_dir, "sales_30d.csv"))
    stock = read_csv(os.path.join(data_dir, "stock_on_hand.csv"))
    po_lines = read_csv(os.path.join(data_dir, "po_lines.csv"))
    asn_lines = read_csv(os.path.join(data_dir, "asn_lines.csv"))
    master = {r["sku"]: r for r in read_csv(os.path.join(data_dir, "sku_master.csv"))}

    # --- mirror of the sheet maths, used only to order the rows -------------
    asn_q = defaultdict(float)
    for r in asn_lines:
        asn_q[(r["po_no"], r["ean"])] += num(r["asn_qty"]) or 0
    open_po = defaultdict(float)
    for r in po_lines:
        open_po[r["sku"]] += max(0.0, (num(r["po_qty"]) or 0) - asn_q[(r["po_no"], r["ean"])])
    sold = {(r["sku"], r["channel"]): num(r["units_30d"]) or 0 for r in sales}
    held = {(r["sku"], r["channel"]): num(r["on_hand"]) or 0 for r in stock}

    combos = sorted(set(sold) | set(held))
    preview = {}
    for sku, channel in combos:
        units = sold.get((sku, channel), 0)
        on_hand = held.get((sku, channel), 0)
        open_qty = open_po.get(sku, 0) if channel == "Quick commerce" else 0
        daily = units / 30
        cover = (on_hand + open_qty) / daily if daily else 999
        flag = ("Dead stock" if units == 0 and on_hand > 0
                else "Stock-out risk" if cover < lead_days else "")
        preview[(sku, channel)] = (cover, flag)
    combos.sort(key=lambda k: (preview[k][0], k[0], k[1]))

    wb = Workbook()
    wb.remove(wb.active)

    # ---- Settings ---------------------------------------------------------
    st = wb.create_sheet("Settings")
    st["A1"] = "Shortfall Planner"
    st["A1"].font = TITLE_FONT
    st["A3"] = "Target cover days"
    st["B3"] = target_days
    st["C3"] = "How many days of stock the channel should hold after the new PO lands."
    st["A4"] = "Lead time days"
    st["B4"] = lead_days
    st["C4"] = "Vendor dispatch to warehouse live. Also the stock-out threshold."
    st["A6"] = "Exceptions found right now"
    st["B6"] = '=COUNTIF(Plan!$P:$P,"Stock-out risk")+COUNTIF(Plan!$P:$P,"Dead stock")'
    st["C6"] = "Recalculated from the Plan tab. Change B3 or B4 and this moves."
    for row in (3, 4, 6):
        st[f"B{row}"].font = Font(bold=True)
        st[f"C{row}"].font = NOTE_FONT
    st.column_dimensions["A"].width = 30
    st.column_dimensions["B"].width = 12
    st.column_dimensions["C"].width = 78

    # ---- Plan -------------------------------------------------------------
    plan = wb.create_sheet("Plan")
    plan.append(["SKU", "Channel", "Brand", "Vendor", "Case pack", "Landing price",
                 "Units 30d", "On hand", "Open PO qty", "Daily rate", "Days of cover",
                 "Need", "Shortfall qty", "Order qty", "Order value Rs", "Flag", "Reason"])
    for i, (sku, channel) in enumerate(combos, start=2):
        row = master.get(sku, {})
        plan.append([
            sku, channel,
            # Brand, vendor, case pack and landing price are looked up, not pasted, so a
            # fix to the SKU master (see project 2) flows straight into the order qty.
            f'=IFERROR(VLOOKUP($A{i},sku_master!$A:$G,2,FALSE),"")',
            f'=IFERROR(VLOOKUP($A{i},sku_master!$A:$G,4,FALSE),"")',
            f'=IFERROR(VLOOKUP($A{i},sku_master!$A:$G,5,FALSE),0)',
            f'=IFERROR(VLOOKUP($A{i},sku_master!$A:$G,6,FALSE),0)',
            f'=IFERROR(SUMIFS(sales_30d!$C:$C,sales_30d!$A:$A,$A{i},sales_30d!$B:$B,$B{i}),0)',
            f'=IFERROR(SUMIFS(stock_on_hand!$C:$C,stock_on_hand!$A:$A,$A{i},stock_on_hand!$B:$B,$B{i}),0)',
            # Open PO quantity sits on the Quick commerce row only, so it is not counted twice.
            f'=IF($B{i}="Quick commerce",SUMIF(po_lines!$G:$G,$A{i},po_lines!$L:$L),0)',
            f"=G{i}/30",
            f"=IFERROR((H{i}+I{i})/J{i},999)",
            f"=J{i}*(Settings!$B$3+Settings!$B$4)-H{i}-I{i}",
            f"=MAX(0,L{i})",
            f"=IF(M{i}=0,0,CEILING(M{i},IF($E{i}>0,$E{i},1)))",
            f"=N{i}*F{i}",
            f'=IF(AND(G{i}=0,H{i}>0),"Dead stock",IF(K{i}<Settings!$B$4,"Stock-out risk",""))',
            f'=IF(P{i}="Dead stock","No sales in 30 days and {{0}} units sitting on hand",'
            f'IF(P{i}="Stock-out risk","Cover is "&TEXT(K{i},"0.0")&" days against a "'
            f'&Settings!$B$4&" day lead time",""))'.replace("{0}", f'"&TEXT(H{i},"0")&"'),
        ])
    last = len(combos) + 1
    style_header(plan, width_map={"A": 10, "B": 16, "C": 15, "D": 22, "E": 10, "F": 13,
                                  "G": 10, "H": 9, "I": 11, "J": 10, "K": 12, "L": 10,
                                  "M": 12, "N": 10, "O": 14, "P": 14, "Q": 58})
    for letter in ("F", "O"):
        for cell in plan[letter][1:]:
            cell.number_format = "#,##0.00"
    for letter in ("J", "K", "L"):
        for cell in plan[letter][1:]:
            cell.number_format = "0.00"
    plan.auto_filter.ref = f"A1:Q{last}"
    plan.conditional_formatting.add(
        f"K2:K{last}",
        CellIsRule(operator="lessThan", formula=["Settings!$B$4"],
                   fill=PatternFill("solid", fgColor="FFC7CE"), font=Font(color="9C0006")))

    # ---- Vendor PO draft --------------------------------------------------
    vd = wb.create_sheet("Vendor PO draft")
    vd["A1"] = "Vendor PO draft, order qty and order value by vendor and SKU"
    vd["A1"].font = TITLE_FONT
    vd["A2"] = ("Filter Order qty to greater than 0 and copy the block for one vendor "
                "straight into a PO. Values follow the Settings tab.")
    vd["A2"].font = NOTE_FONT
    vd.append([])
    vd.append(["Vendor", "SKU", "Brand", "Case pack", "Landing price",
               "Order qty", "Order value Rs", "Cases"])
    skus = sorted(master, key=lambda s: (master[s]["vendor"], s))
    for n, sku in enumerate(skus, start=5):
        row = master[sku]
        vd.append([
            row["vendor"], sku, row["brand"],
            f'=IFERROR(VLOOKUP($B{n},sku_master!$A:$G,5,FALSE),0)',
            f'=IFERROR(VLOOKUP($B{n},sku_master!$A:$G,6,FALSE),0)',
            f"=SUMIF(Plan!$A:$A,$B{n},Plan!$N:$N)",
            f"=SUMIF(Plan!$A:$A,$B{n},Plan!$O:$O)",
            f"=IF($D{n}>0,F{n}/$D{n},\"\")",
        ])
    vd_last = len(skus) + 4
    vd.append(["Total", "", "", "", "", f"=SUM(F5:F{vd_last})", f"=SUM(G5:G{vd_last})", ""])
    for cell in vd[vd_last + 1]:
        cell.font = Font(bold=True)
    style_header(vd, row=4, width_map={"A": 24, "B": 10, "C": 16, "D": 11, "E": 13,
                                       "F": 11, "G": 16, "H": 9})
    for letter in ("E", "G"):
        for cell in vd[letter][4:]:
            cell.number_format = "#,##0.00"
    vd.auto_filter.ref = f"A4:H{vd_last}"

    # ---- Exceptions -------------------------------------------------------
    ex = wb.create_sheet("Exceptions", 0)
    ex["A1"] = "Exceptions, the rows that need a decision"
    ex["A1"].font = TITLE_FONT
    ex["A2"] = (f"Listed at the default settings: {target_days} target cover days, "
                f"{lead_days} lead days. Change those on Settings and the figures below "
                "move with them; the live count is on Settings!B6.")
    ex["A2"].font = NOTE_FONT
    ex.append([])
    ex.append(["Flag", "SKU", "Channel", "Brand", "Vendor", "Units 30d", "On hand",
               "Open PO qty", "Days of cover", "Order qty", "Order value Rs", "Reason"])
    flagged = [(i, k) for i, k in enumerate(combos, start=2) if preview[k][1]]
    flagged.sort(key=lambda t: (preview[t[1]][1] != "Stock-out risk", preview[t[1]][0]))
    for src, _ in flagged:
        ex.append([f"=Plan!P{src}", f"=Plan!A{src}", f"=Plan!B{src}", f"=Plan!C{src}",
                   f"=Plan!D{src}", f"=Plan!G{src}", f"=Plan!H{src}", f"=Plan!I{src}",
                   f"=Plan!K{src}", f"=Plan!N{src}", f"=Plan!O{src}", f"=Plan!Q{src}"])
    style_header(ex, row=4, width_map={"A": 16, "B": 10, "C": 16, "D": 15, "E": 22,
                                       "F": 10, "G": 9, "H": 11, "I": 13, "J": 10,
                                       "K": 15, "L": 62})
    for cell in ex["I"][4:]:
        cell.number_format = "0.00"
    for cell in ex["K"][4:]:
        cell.number_format = "#,##0.00"

    # ---- Raw tabs ---------------------------------------------------------
    # po_lines carries one helper column: open qty per PO line, floored at zero,
    # so the Plan can sum it per SKU with a plain SUMIF.
    write_raw(wb, "po_lines", po_lines, "open_qty",
              '=MAX(0,I{row}-IFERROR(SUMIFS(asn_lines!$E:$E,asn_lines!$B:$B,$A{row},'
              'asn_lines!$D:$D,$H{row}),0))')
    write_raw(wb, "asn_lines", asn_lines)
    write_raw(wb, "sales_30d", sales)
    write_raw(wb, "stock_on_hand", stock)
    write_raw(wb, "sku_master", [{k: r[k] for k in ("sku", "brand", "category", "vendor",
                                                    "case_pack", "landing_price", "mrp")}
                                 for r in master.values()])

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None and cell.row > 1:
                    cell.border = BORDER

    wb.save(out_path)
    return len(combos), len(flagged)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="../data")
    parser.add_argument("--out", default="Shortfall_Planner.xlsx")
    parser.add_argument("--target-days", type=int, default=TARGET_DAYS_DEFAULT)
    parser.add_argument("--lead-days", type=int, default=LEAD_DAYS_DEFAULT)
    args = parser.parse_args()
    rows, flagged = build(args.data, args.out, args.target_days, args.lead_days)
    print(f"{args.out}: {rows} SKU-channel rows, {flagged} exceptions "
          f"at target {args.target_days} / lead {args.lead_days}")


if __name__ == "__main__":
    main()
