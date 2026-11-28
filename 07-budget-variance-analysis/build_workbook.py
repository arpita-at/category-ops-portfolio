"""Build Budget_Variance_Analysis.xlsx from the CSVs in data/.

Every derived cell is a live formula. Nothing is a pasted value, so changing the
period or the materiality threshold on the Settings tab moves the variance table,
the bridge, the forecast, the commentary and the dashboard together. That is the
point of the workbook: a reviewer can change one cell and watch the pack change.

Run:  python3 build_workbook.py
      python3 build_workbook.py --asof 6 --mode Month

Open the file in Excel once after building. openpyxl writes formulas but does not
calculate them, so the charts stay empty until Excel has opened it.
"""
import argparse
import csv
import datetime as dt
import os

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(bold=True, size=13, color="1F3864")
SUB_FONT = Font(bold=True, size=11, color="1F3864")
BOLD = Font(bold=True, size=10)
NOTE_FONT = Font(italic=True, size=9, color="595959")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
TOTAL_FILL = PatternFill("solid", fgColor="D9E2F3")
BAD_FILL = PatternFill("solid", fgColor="FCE4E4")
GOOD_FILL = PatternFill("solid", fgColor="E2EFDA")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

RS, RS2, PCT, NUM = "#,##0", "#,##0.00", "0.0%", "#,##0.0"

# Every Settings cell every other tab reads, in one place. Change the layout here
# and nothing else in the workbook has to be hunted down.
S = {
    "mode": "Settings!$B$4",
    "asof": "Settings!$B$5",
    "asof_label": "Settings!$B$6",
    "from": "Settings!$B$7",
    "to": "Settings!$B$8",
    "period": "Settings!$B$9",
    "thr_rs": "Settings!$B$12",
    "thr_pct": "Settings!$B$13",
    "fc_method": "Settings!$B$16",
    "months": "Settings!$B$17",
    "elapsed": "Settings!$B$18",
    "left": "Settings!$B$19",
}
MONTH_NAMES = [dt.date(2026, m, 1).strftime("%b %Y") for m in range(1, 13)]
NUMERIC = {"month_index", "budget_amount", "actual_amount", "budget_heads",
           "actual_heads", "budget_cost_per_head", "actual_cost_per_head",
           "budget_tonnes", "budget_rate_per_tonne", "actual_tonnes",
           "actual_rate_per_tonne", "quantity", "unit_cost", "amount"}


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def head_row(ws, row, labels, start=1):
    for c, text in enumerate(labels, start=start):
        cell = ws.cell(row=row, column=c, value=text)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def set_widths(ws, widths, default=None):
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    if default:
        for idx in range(1, ws.max_column + 1):
            letter = get_column_letter(idx)
            if letter not in widths:
                ws.column_dimensions[letter].width = default


def fmt(ws, first, last, cols, number_format, border=False):
    for col in cols:
        for row in ws.iter_rows(min_row=first, max_row=last, min_col=col, max_col=col):
            for cell in row:
                cell.number_format = number_format
                if border:
                    cell.border = BORDER


def write_raw(wb, name, rows, hidden=False):
    """A raw tab is the CSV as it stands, so every lookup on it is auditable."""
    ws = wb.create_sheet(name)
    headers = list(rows[0])
    ws.append(headers)
    for row in rows:
        ws.append([float(row[c]) if c in NUMERIC and row[c] != "" else row[c]
                   for c in headers])
    for col, header in enumerate(headers, start=1):
        if header.endswith(("_amount", "unit_cost", "amount", "_per_head", "_per_tonne")):
            fmt(ws, 2, len(rows) + 1, [col], RS2)
    head_row(ws, 1, headers)
    ws.freeze_panes = "A2"
    set_widths(ws, {}, default=16)
    if hidden:
        ws.sheet_state = "hidden"
    return ws


# ---------------------------------------------------------------- Settings ---
def build_settings(wb, asof, mode, n_budget, n_actual, n_pairs, n_txn):
    ws = wb.create_sheet("Settings")
    v = "'Variance Analysis'!"
    ws["A1"] = "Budget versus actual, FY2026"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = ("Four cells drive the workbook: the period on B4 and B5, and the two "
                "materiality gates on B12 and B13. Yellow cells are the only inputs.")
    ws["A2"].font = NOTE_FONT

    layout = [
        (3, "Period", None, None),
        (4, "Mode", mode, "Month is the selected month alone. YTD adds every month up to it"),
        (5, "As-of month", asof, "1 to 12. January is 1"),
        (6, "As-of label", f'=TEXT(DATE(2026,{S["asof"]},1),"mmm yyyy")', ""),
        (7, "Month index from", f'=IF({S["mode"]}="YTD",1,{S["asof"]})',
         "The lower bound every SUMIFS on this workbook uses"),
        (8, "Month index to", f'={S["asof"]}', "The upper bound"),
        (9, "Period label",
         f'=IF({S["mode"]}="YTD","YTD to "&{S["asof_label"]},{S["asof_label"]})', ""),
        (11, "Materiality", None, None),
        (12, "Threshold, rupees", 500000,
         "A variance smaller than this does not earn a sentence in the pack"),
        (13, "Threshold, percent of budget", 0.05,
         "Both gates have to be breached to count as material, not one"),
        (15, "Forecast", None, None),
        (16, "Method", "Prudent",
         "Run rate, Remaining budget, or Prudent, which takes the higher of the two"),
        (17, "Months in year", 12, ""),
        (18, "Months elapsed", f'={S["asof"]}', "Divides the actuals into a run rate"),
        (19, "Months remaining", f'={S["months"]}-{S["elapsed"]}', ""),
        (21, "Checks", None, None),
        (22, "Cost centre and account lines", f"=COUNTA({v}$A$2:$A${n_pairs + 1})", ""),
        (23, "Material lines in the period",
         f'=COUNTIF({v}$L$2:$L${n_pairs + 1},"Material")', ""),
        (24, "Adverse lines in the period",
         f'=COUNTIF({v}$K$2:$K${n_pairs + 1},"Adverse")', ""),
        (25, "Ledger tie-out, rupees",
         f"=ROUND(SUM(transactions!$I$2:$I${n_txn + 1})-SUM(actuals!$F$2:$F${n_actual + 1}),2)",
         "Must be 0. Every actual here is the sum of its own transactions"),
    ]
    for row, label, value, note in layout:
        if value is None:
            ws.cell(row=row, column=1, value=label).font = SUB_FONT
            continue
        ws.cell(row=row, column=1, value=label).font = BOLD
        cell = ws.cell(row=row, column=2, value=value)
        cell.border = BORDER
        if not (isinstance(value, str) and value.startswith("=")):
            cell.fill = INPUT_FILL
        ws.cell(row=row, column=3, value=note).font = NOTE_FONT

    ws["B12"].number_format = RS
    ws["B13"].number_format = PCT
    ws["B25"].number_format = RS2

    for cell_ref, formula1, kind in (("B4", '"Month,YTD"', "list"),
                                     ("B16", '"Run rate,Remaining budget,Prudent"', "list")):
        dv = DataValidation(type=kind, formula1=formula1, allow_blank=False)
        ws.add_data_validation(dv)
        dv.add(ws[cell_ref])
    dv_month = DataValidation(type="whole", operator="between", formula1=1, formula2=12)
    ws.add_data_validation(dv_month)
    dv_month.add(ws["B5"])

    ws.cell(row=27, column=1, value=(
        f"Source data, all of it invented for practice: {n_budget} budget rows, "
        f"{n_actual} actual rows over {n_pairs} cost centre and account lines, "
        f"{n_txn} transactions behind the actuals.")).font = NOTE_FONT
    set_widths(ws, {"A": 32, "B": 18, "C": 76})
    return ws


# ------------------------------------------------------- Variance Analysis ---
def build_variance(wb, pairs, cc_map, acct_map, n_budget, n_actual):
    ws = wb.create_sheet("Variance Analysis")
    headers = ["Cost centre", "Cost centre name", "Owner", "Account", "Account name",
               "Group", "Budget Rs", "Actual Rs", "Variance Rs", "Variance %",
               "Favourable / adverse", "Materiality", "Rank key"]
    ws.append(headers)
    nb, na = n_budget + 1, n_actual + 1

    for i, (cc, account) in enumerate(pairs, start=2):
        name, _, owner = cc_map[cc]
        acct_name, group = acct_map[account]
        ws.append([
            cc, name, owner, account, acct_name, group,
            (f"=SUMIFS(budget!$F$2:$F${nb},budget!$A$2:$A${nb},$A{i},"
             f"budget!$E$2:$E${nb},$D{i},"
             f'budget!$C$2:$C${nb},">="&{S["from"]},'
             f'budget!$C$2:$C${nb},"<="&{S["to"]})'),
            (f"=SUMIFS(actuals!$F$2:$F${na},actuals!$A$2:$A${na},$A{i},"
             f"actuals!$E$2:$E${na},$D{i},"
             f'actuals!$C$2:$C${na},">="&{S["from"]},'
             f'actuals!$C$2:$C${na},"<="&{S["to"]})'),
            f"=H{i}-G{i}",
            f'=IFERROR(I{i}/G{i},"")',
            f'=IF(I{i}>0,"Adverse",IF(I{i}<0,"Favourable","On budget"))',
            (f'=IF(AND(ABS(I{i})>={S["thr_rs"]},ABS(J{i})>={S["thr_pct"]}),"Material","")'),
            f"=IF(I{i}>0,I{i}+ROW()/100000,0)",
        ])

    last = len(pairs) + 1
    total = last + 2
    ws.cell(row=total, column=6, value="Total").font = Font(bold=True)
    for col in ("G", "H", "I"):
        cell = ws[f"{col}{total}"]
        cell.value = f"=SUM({col}2:{col}{last})"
        cell.font = Font(bold=True)
        cell.fill = TOTAL_FILL
        cell.number_format = RS
    cell = ws[f"J{total}"]
    cell.value = f'=IFERROR(I{total}/G{total},"")'
    cell.font = Font(bold=True)
    cell.fill = TOTAL_FILL
    cell.number_format = PCT

    fmt(ws, 2, last, [7, 8, 9], RS, border=True)
    fmt(ws, 2, last, [10], PCT, border=True)
    fmt(ws, 2, last, [13], RS)

    ws.conditional_formatting.add(
        f"A2:L{last}",
        FormulaRule(formula=['AND($K2="Adverse",$L2="Material")'], fill=BAD_FILL))
    ws.conditional_formatting.add(
        f"K2:K{last}",
        CellIsRule(operator="equal", formula=['"Favourable"'], fill=GOOD_FILL))

    head_row(ws, 1, headers)
    ws.freeze_panes = "G2"
    set_widths(ws, {"A": 12, "B": 24, "C": 17, "D": 10, "E": 26, "F": 13, "G": 15,
                    "H": 15, "I": 15, "J": 11, "K": 19, "L": 12, "M": 15})
    ws.column_dimensions["M"].hidden = True
    ws.cell(row=total + 2, column=1, value=(
        "Variance is actual less budget, so a positive variance is overspend and reads "
        "Adverse. The Rank key column is a helper: the adverse variance plus the row "
        "number over 100,000, which keeps every key unique so the Commentary tab can "
        "find a row by its rank without a tie breaking rule.")).font = NOTE_FONT
    return last


# ------------------------------------------------------------- PVM bridge ---
def pvm_block(ws, top, title, source, seg_col, qty_b, rate_b, qty_a, rate_a,
              last_row, segments, seg_label, unit, driver_note):
    """One price, volume and mix bridge over the segments the mix can shift across."""
    ws.cell(row=top, column=1, value=title).font = SUB_FONT
    ws.cell(row=top + 1, column=1, value=driver_note).font = NOTE_FONT

    hr = top + 2
    head_row(ws, hr, [seg_label, f"Budget {unit}", "Budget rate Rs", "Budget cost Rs",
                      f"Actual {unit}", "Actual rate Rs", "Actual cost Rs",
                      "Budget share", "Actual share"])

    rng = f"'{source}'!"
    seg = f"{rng}${seg_col}$2:${seg_col}${last_row}"
    idx = f"{rng}$B$2:$B${last_row}"
    window = f'({idx}>={S["from"]})*({idx}<={S["to"]})'
    qb = f"{rng}${qty_b}$2:${qty_b}${last_row}"
    rb = f"{rng}${rate_b}$2:${rate_b}${last_row}"
    qa = f"{rng}${qty_a}$2:${qty_a}${last_row}"
    ra = f"{rng}${rate_a}$2:${rate_a}${last_row}"

    first = hr + 1
    tot = first + len(segments)
    last = tot - 1
    for i, name in enumerate(segments):
        r = first + i
        ws.cell(row=r, column=1, value=name)
        ws.cell(row=r, column=2, value=f"=SUMPRODUCT(({seg}=$A{r})*{window}*{qb})")
        ws.cell(row=r, column=4, value=f"=SUMPRODUCT(({seg}=$A{r})*{window}*{qb}*{rb})")
        ws.cell(row=r, column=3, value=f"=IFERROR(D{r}/B{r},0)")
        ws.cell(row=r, column=5, value=f"=SUMPRODUCT(({seg}=$A{r})*{window}*{qa})")
        ws.cell(row=r, column=7, value=f"=SUMPRODUCT(({seg}=$A{r})*{window}*{qa}*{ra})")
        ws.cell(row=r, column=6, value=f"=IFERROR(G{r}/E{r},0)")
        ws.cell(row=r, column=8, value=f"=IFERROR(B{r}/B${tot},0)")
        ws.cell(row=r, column=9, value=f"=IFERROR(E{r}/E${tot},0)")

    ws.cell(row=tot, column=1, value="Total").font = Font(bold=True)
    for col in (2, 4, 5, 7, 8, 9):
        letter = get_column_letter(col)
        cell = ws.cell(row=tot, column=col, value=f"=SUM({letter}{first}:{letter}{last})")
        cell.font = Font(bold=True)
        cell.fill = TOTAL_FILL
    for col, formula in ((3, f"=IFERROR(D{tot}/B{tot},0)"), (6, f"=IFERROR(G{tot}/E{tot},0)")):
        cell = ws.cell(row=tot, column=col, value=formula)
        cell.font = Font(bold=True)
        cell.fill = TOTAL_FILL

    fmt(ws, first, tot, [2, 5], NUM)
    fmt(ws, first, tot, [3, 6], RS2)
    fmt(ws, first, tot, [4, 7], RS)
    fmt(ws, first, tot, [8, 9], PCT)

    br = tot + 2
    ws.cell(row=br, column=1, value="Bridge").font = Font(bold=True)
    items = [
        ("Budget cost", f"=D{tot}", "What the plan said, at plan volume and plan rate"),
        ("Volume variance", f"=(E{tot}-B{tot})*C{tot}",
         f"More or fewer {unit} than planned, costed at the plan's average rate"),
        ("Mix variance",
         f"=SUMPRODUCT((I{first}:I{last}-H{first}:H{last})*E${tot}*(C{first}:C{last}-C${tot}))",
         f"The same total {unit} spread differently across {seg_label.lower()}s, "
         f"each carrying its own plan rate"),
        ("Rate variance",
         f"=SUMPRODUCT(E{first}:E{last}*(F{first}:F{last}-C{first}:C{last}))",
         "Paying a different rate than planned, on the volume actually taken"),
        ("Actual cost", f"=G{tot}", "What was spent"),
    ]
    for i, (label, formula, note) in enumerate(items):
        r = br + 1 + i
        ws.cell(row=r, column=1, value=label).font = BOLD
        cell = ws.cell(row=r, column=2, value=formula)
        cell.number_format = RS
        cell.border = BORDER
        if label.endswith("cost"):
            cell.fill = TOTAL_FILL
        ws.cell(row=r, column=4, value=note).font = NOTE_FONT

    chk = br + 6
    ws.cell(row=chk, column=1, value="Check, must be 0").font = BOLD
    cell = ws.cell(row=chk, column=2,
                   value=f"=ROUND(B{br + 1}+B{br + 2}+B{br + 3}+B{br + 4}-B{br + 5},2)")
    cell.number_format = RS2
    cell.fill = INPUT_FILL
    cell.border = BORDER
    ws.cell(row=chk, column=4, value=(
        "Volume, mix and rate have to add up to the whole variance. If this cell is not 0 "
        "the bridge has a hole in it and the commentary cannot be trusted.")).font = NOTE_FONT
    return chk + 3


def build_pvm(wb, n_head, n_lane, grades, lanes):
    ws = wb.create_sheet("PVM Bridge")
    ws["A1"] = "Price, volume and mix bridge for the two largest cost lines"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = ("A total variance says how much. A bridge says how much came from doing more, "
                "how much from paying more and how much from a shift in the mix, which is the "
                "only one of the three nobody notices on a summary table. The period follows "
                "the Settings tab.")
    ws["A2"].font = NOTE_FONT

    nxt = pvm_block(
        ws, 4, "1. Salaries and wages, by grade", "headcount", "D", "E", "G", "F", "H",
        n_head + 1, grades, "Grade", "employee-months",
        "Volume is employee-months, rate is cost per employee-month, mix is the grade split.")
    pvm_block(
        ws, nxt + 1, "2. Freight and logistics, by lane", "freight_lanes", "C", "D", "E",
        "F", "G", n_lane + 1, lanes, "Lane", "tonnes",
        "Volume is tonnes shipped, rate is freight per tonne, mix is the lane split.")

    set_widths(ws, {"A": 26, "B": 18, "C": 16, "D": 18, "E": 16, "F": 16, "G": 18,
                    "H": 13, "I": 13})
    return ws


# ---------------------------------------------------------------- Forecast ---
def build_forecast(wb, cost_centres, cc_map, n_budget, n_actual):
    ws = wb.create_sheet("Forecast")
    ws["A1"] = "Full year forecast from the months already closed"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = ("Two methods side by side. Run rate assumes the rest of the year looks like "
                "the months closed so far. Remaining budget assumes the plan holds from here. "
                "A variable cost usually follows the run rate and a fixed cost usually follows "
                "the budget, so the gap between the two columns is the argument worth having "
                "with the cost centre owner.")
    ws["A2"].font = NOTE_FONT

    headers = ["Cost centre", "Cost centre name", "Owner", "FY budget Rs",
               "Budget to date Rs", "Actual to date Rs", "Variance to date Rs",
               "Months elapsed", "Run rate Rs per month", "Months left",
               "Forecast on run rate Rs", "Forecast on remaining budget Rs",
               "Chosen forecast Rs", "Forecast variance to FY budget Rs",
               "Forecast variance %", "FY actual, hindsight Rs", "Run rate error %"]
    hr = 4
    head_row(ws, hr, headers)

    nb, na = n_budget + 1, n_actual + 1
    first = hr + 1
    for i, cc in enumerate(cost_centres):
        r = first + i
        name, _, owner = cc_map[cc]
        ws.cell(row=r, column=1, value=cc)
        ws.cell(row=r, column=2, value=name)
        ws.cell(row=r, column=3, value=owner)
        ws.cell(row=r, column=4,
                value=f"=SUMIFS(budget!$F$2:$F${nb},budget!$A$2:$A${nb},$A{r})")
        ws.cell(row=r, column=5, value=(
            f"=SUMIFS(budget!$F$2:$F${nb},budget!$A$2:$A${nb},$A{r},"
            f'budget!$C$2:$C${nb},"<="&{S["asof"]})'))
        ws.cell(row=r, column=6, value=(
            f"=SUMIFS(actuals!$F$2:$F${na},actuals!$A$2:$A${na},$A{r},"
            f'actuals!$C$2:$C${na},"<="&{S["asof"]})'))
        ws.cell(row=r, column=7, value=f"=F{r}-E{r}")
        ws.cell(row=r, column=8, value=f'={S["elapsed"]}')
        ws.cell(row=r, column=9, value=f"=IFERROR(F{r}/H{r},0)")
        ws.cell(row=r, column=10, value=f'={S["left"]}')
        ws.cell(row=r, column=11, value=f"=F{r}+I{r}*J{r}")
        ws.cell(row=r, column=12, value=f"=F{r}+(D{r}-E{r})")
        ws.cell(row=r, column=13, value=(
            f'=IF({S["fc_method"]}="Run rate",K{r},'
            f'IF({S["fc_method"]}="Remaining budget",L{r},MAX(K{r},L{r})))'))
        ws.cell(row=r, column=14, value=f"=M{r}-D{r}")
        ws.cell(row=r, column=15, value=f"=IFERROR(N{r}/D{r},0)")
        ws.cell(row=r, column=16,
                value=f"=SUMIFS(actuals!$F$2:$F${na},actuals!$A$2:$A${na},$A{r})")
        ws.cell(row=r, column=17, value=f"=IFERROR(K{r}/P{r}-1,0)")

    last = first + len(cost_centres) - 1
    tr = last + 1
    ws.cell(row=tr, column=2, value="Total").font = Font(bold=True)
    for col in (4, 5, 6, 7, 11, 12, 13, 14, 16):
        letter = get_column_letter(col)
        cell = ws.cell(row=tr, column=col, value=f"=SUM({letter}{first}:{letter}{last})")
        cell.font = Font(bold=True)
        cell.fill = TOTAL_FILL
    for col, formula in ((15, f"=IFERROR(N{tr}/D{tr},0)"), (17, f"=IFERROR(K{tr}/P{tr}-1,0)")):
        cell = ws.cell(row=tr, column=col, value=formula)
        cell.font = Font(bold=True)
        cell.fill = TOTAL_FILL

    fmt(ws, first, tr, [4, 5, 6, 7], RS, border=True)
    fmt(ws, first, tr, [9], RS)
    fmt(ws, first, tr, [11, 12, 13, 14], RS, border=True)
    fmt(ws, first, tr, [16], RS)
    fmt(ws, first, tr, [15, 17], PCT)

    ws.conditional_formatting.add(
        f"N{first}:N{last}",
        CellIsRule(operator="greaterThan", formula=["0"], fill=BAD_FILL))

    ws.cell(row=tr + 2, column=1, value=(
        "The last two columns only exist because this is practice data with all twelve "
        "months already in it, so the run rate method can be scored against what actually "
        "happened. A live forecast has no such column, which is exactly why the method is "
        "agreed before the year starts rather than after a miss.")).font = NOTE_FONT
    set_widths(ws, {"A": 12, "B": 24, "C": 17, "D": 15, "E": 15, "F": 15, "G": 15,
                    "H": 10, "I": 16, "J": 10, "K": 17, "L": 18, "M": 16, "N": 17,
                    "O": 12, "P": 17, "Q": 12})
    ws.freeze_panes = "D5"
    return ws


# -------------------------------------------------------------- Commentary ---
def build_commentary(wb, last_var_row, top_n=10):
    ws = wb.create_sheet("Commentary")
    ws["A1"] = "First draft commentary on the largest adverse variances"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = ("Each sentence is built from the numbers on the Variance Analysis tab and "
                "nothing else. It states the size, the pace and the share of the total, then "
                "hands the cause to the person who owns the budget. A cause the numbers do "
                "not show is not written here, because an invented driver is the first thing "
                "a review catches.")
    ws["A2"].font = NOTE_FONT

    v = "'Variance Analysis'!"
    keys = f"{v}$M$2:$M${last_var_row}"
    ws.cell(row=2, column=8, value="Total adverse Rs").font = BOLD
    cell = ws.cell(row=2, column=9, value=f'=SUMIF({v}$I$2:$I${last_var_row},">0")')
    cell.number_format = RS

    headers = ["Rank", "Cost centre", "Account", "Owner", "Budget Rs", "Actual Rs",
               "Variance Rs", "Variance %", "Share of total adverse", "Draft commentary"]
    hr = 4
    head_row(ws, hr, headers)

    first = hr + 1
    for k in range(1, top_n + 1):
        r = first + k - 1
        src = f"$R{r}"                      # the Variance Analysis row this rank points at
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=18, value=(
            f'=IF(COUNTIF({keys},">0")>={k},MATCH(LARGE({keys},{k}),{keys},0),"")'))
        for col, column in ((2, "$B"), (3, "$E"), (4, "$C")):
            ws.cell(row=r, column=col, value=(
                f'=IF({src}="","",INDEX({v}{column}$2:{column}${last_var_row},{src}))'))
        for col, column in ((5, "$G"), (6, "$H"), (7, "$I")):
            cell = ws.cell(row=r, column=col, value=(
                f'=IF({src}="","",INDEX({v}{column}$2:{column}${last_var_row},{src}))'))
            cell.number_format = RS
        ws.cell(row=r, column=8, value=(
            f'=IF({src}="","",INDEX({v}$J$2:$J${last_var_row},{src}))')).number_format = PCT
        ws.cell(row=r, column=9, value=(
            f'=IF(OR({src}="",$I$2=0),"",G{r}/$I$2)')).number_format = PCT

        cell = ws.cell(row=r, column=10, value=(
            f'=IF({src}="","",'
            f'C{r}&" in "&B{r}&" is Rs "&TEXT(G{r},"#,##0")&" adverse for "'
            f'&{S["period"]}&", against a budget of Rs "&TEXT(E{r},"#,##0")'
            f'&". That is "&TEXT(H{r},"0.0%")&" over plan and "&TEXT(I{r},"0.0%")'
            f'&" of all adverse variance in the period. Spend ran at Rs "'
            f'&TEXT(F{r}/{S["elapsed"]},"#,##0")&" a month against a plan of Rs "'
            f'&TEXT(E{r}/{S["elapsed"]},"#,##0")&" a month"'
            f'&IF(C{r}="Salaries & Wages",", and the PVM Bridge tab splits that into '
            f'employee-months and cost per employee-month",'
            f'IF(C{r}="Freight & Logistics",", and the PVM Bridge tab splits that into '
            f'tonnes and rate per tonne",""))&". "'
            f'&IF(H{r}>=0.15,"At over 15% of budget this is a step change rather than '
            f'drift. ","")&D{r}&" to confirm the driver and the full year effect before '
            f'this goes in the pack.")'))
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 60

    ws.column_dimensions["R"].hidden = True
    set_widths(ws, {"A": 6, "B": 24, "C": 26, "D": 17, "E": 14, "F": 14, "G": 14,
                    "H": 11, "I": 12, "J": 96})
    ws.cell(row=first + top_n + 1, column=1, value=(
        "Ranked by rupees and not by percent, because a 40% overrun on a small line does "
        "not move the pack. The materiality gates on Settings decide which of these lines "
        "has to be written up at all.")).font = NOTE_FONT
    return ws


# --------------------------------------------------------------- Dashboard ---
def build_dashboard(wb, cost_centres, cc_map, last_var_row, n_budget, n_actual):
    ws = wb.create_sheet("Dashboard")
    v = "'Variance Analysis'!"
    ws["A1"] = "Budget versus actual, FY2026"
    ws["A1"].font = Font(bold=True, size=16, color="1F3864")
    ws["A2"] = (f'="Period: "&{S["period"]}&"   |   Materiality: Rs "'
                f'&TEXT({S["thr_rs"]},"#,##0")&" and "&TEXT({S["thr_pct"]},"0%")&" of budget"')
    ws["A2"].font = Font(bold=True, size=10, color="595959")
    ws["A3"] = ("All figures in rupees. Every cell on this page is a formula over the budget "
                "and actuals tabs, so the period selector on Settings moves the whole page.")
    ws["A3"].font = NOTE_FONT

    kpis = [
        ("Budget", f"=SUM({v}$G$2:$G${last_var_row})", RS),
        ("Actual", f"=SUM({v}$H$2:$H${last_var_row})", RS),
        ("Variance", f"=SUM({v}$I$2:$I${last_var_row})", RS),
        ("Variance %", "=IFERROR(B7/B5,0)", PCT),
        ("Lines reviewed", f"=COUNTA({v}$A$2:$A${last_var_row})", "0"),
        ("Adverse lines", f'=COUNTIF({v}$K$2:$K${last_var_row},"Adverse")', "0"),
        ("Material lines", f'=COUNTIF({v}$L$2:$L${last_var_row},"Material")', "0"),
        ("Largest single adverse", f"=MAX({v}$I$2:$I${last_var_row})", RS),
        ("Adverse variance total", f'=SUMIF({v}$I$2:$I${last_var_row},">0")', RS),
        ("Favourable offset", f'=SUMIF({v}$I$2:$I${last_var_row},"<0")', RS),
    ]
    for i, (label, formula, number_format) in enumerate(kpis):
        r = 5 + i
        ws.cell(row=r, column=1, value=label).font = BOLD
        cell = ws.cell(row=r, column=2, value=formula)
        cell.number_format = number_format
        cell.border = BORDER
        cell.font = Font(bold=True, size=11)

    cc_top = 5
    ws.cell(row=cc_top - 1, column=4, value="Variance by cost centre").font = SUB_FONT
    head_row(ws, cc_top, ["Cost centre", "Budget Rs", "Actual Rs", "Variance Rs",
                          "Variance %"], start=4)
    for i, cc in enumerate(cost_centres):
        r = cc_top + 1 + i
        ws.cell(row=r, column=4, value=cc_map[cc][0])
        ws.cell(row=r, column=5, value=(
            f'=SUMIFS({v}$G$2:$G${last_var_row},{v}$A$2:$A${last_var_row},"{cc}")'))
        ws.cell(row=r, column=6, value=(
            f'=SUMIFS({v}$H$2:$H${last_var_row},{v}$A$2:$A${last_var_row},"{cc}")'))
        ws.cell(row=r, column=7, value=f"=F{r}-E{r}")
        ws.cell(row=r, column=8, value=f"=IFERROR(G{r}/E{r},0)")
    cc_last = cc_top + len(cost_centres)
    fmt(ws, cc_top + 1, cc_last, [5, 6, 7], RS, border=True)
    fmt(ws, cc_top + 1, cc_last, [8], PCT, border=True)

    m_top = cc_last + 3
    ws.cell(row=m_top - 1, column=4,
            value="Monthly profile, all twelve months, every cost centre").font = SUB_FONT
    head_row(ws, m_top, ["Month", "Budget Rs", "Actual Rs", "Variance Rs",
                         "Cumulative variance Rs"], start=4)
    nb, na = n_budget + 1, n_actual + 1
    for m in range(1, 13):
        r = m_top + m
        ws.cell(row=r, column=4, value=MONTH_NAMES[m - 1])
        ws.cell(row=r, column=5,
                value=f"=SUMIFS(budget!$F$2:$F${nb},budget!$C$2:$C${nb},{m})")
        ws.cell(row=r, column=6,
                value=f"=SUMIFS(actuals!$F$2:$F${na},actuals!$C$2:$C${na},{m})")
        ws.cell(row=r, column=7, value=f"=F{r}-E{r}")
        ws.cell(row=r, column=8, value=f"=SUM($G${m_top + 1}:$G{r})")
    m_last = m_top + 12
    fmt(ws, m_top + 1, m_last, [5, 6, 7, 8], RS, border=True)

    bar = BarChart()
    bar.type = "col"
    bar.title = "Variance by cost centre, adverse is positive"
    bar.y_axis.title = "Rs"
    bar.height, bar.width = 8.5, 17
    bar.add_data(Reference(ws, min_col=7, min_row=cc_top, max_row=cc_last),
                 titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=4, min_row=cc_top + 1, max_row=cc_last))
    bar.legend = None
    ws.add_chart(bar, f"A{cc_last + 3}")

    line = LineChart()
    line.title = "Budget against actual by month"
    line.y_axis.title = "Rs"
    line.height, line.width = 8.5, 17
    line.add_data(Reference(ws, min_col=5, max_col=6, min_row=m_top, max_row=m_last),
                  titles_from_data=True)
    line.set_categories(Reference(ws, min_col=4, min_row=m_top + 1, max_row=m_last))
    ws.add_chart(line, f"A{cc_last + 22}")

    ws.cell(row=m_last + 3, column=4, value=(
        "The monthly profile ignores the period selector on purpose. A reviewer wants the "
        "shape of the whole year sitting next to the period being written up.")
        ).font = NOTE_FONT
    set_widths(ws, {"A": 26, "B": 18, "C": 4, "D": 26, "E": 16, "F": 16, "G": 16,
                    "H": 13})
    return ws


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(here, "data"))
    ap.add_argument("--out", default=os.path.join(here, "Budget_Variance_Analysis.xlsx"))
    ap.add_argument("--asof", type=int, default=9, help="as-of month, 1 to 12")
    ap.add_argument("--mode", default="YTD", choices=["YTD", "Month"])
    args = ap.parse_args()

    budget = read_csv(os.path.join(args.data, "budget.csv"))
    actuals = read_csv(os.path.join(args.data, "actuals.csv"))
    headcount = read_csv(os.path.join(args.data, "headcount.csv"))
    lanes = read_csv(os.path.join(args.data, "freight_lanes.csv"))
    centres = read_csv(os.path.join(args.data, "cost_centres.csv"))
    accounts = read_csv(os.path.join(args.data, "accounts.csv"))
    txns = read_csv(os.path.join(args.data, "transactions.csv"))

    cc_map = {r["cost_centre"]: (r["cost_centre_name"], r["function"], r["owner"])
              for r in centres}
    acct_map = {r["account"]: (r["account_name"], r["account_group"]) for r in accounts}
    cost_centres = [r["cost_centre"] for r in centres]
    pairs = sorted({(r["cost_centre"], r["account"]) for r in budget})
    order = ["Executive", "Manager", "Senior Manager"]
    grades = sorted({r["grade"] for r in headcount}, key=order.index)
    lane_names = sorted({r["lane"] for r in lanes})

    wb = Workbook()
    wb.remove(wb.active)

    build_dashboard(wb, cost_centres, cc_map, len(pairs) + 1, len(budget), len(actuals))
    build_settings(wb, args.asof, args.mode, len(budget), len(actuals), len(pairs), len(txns))
    last_var_row = build_variance(wb, pairs, cc_map, acct_map, len(budget), len(actuals))
    build_pvm(wb, len(headcount), len(lanes), grades, lane_names)
    build_forecast(wb, cost_centres, cc_map, len(budget), len(actuals))
    build_commentary(wb, last_var_row)

    for name, rows in (("budget", budget), ("actuals", actuals), ("headcount", headcount),
                       ("freight_lanes", lanes), ("cost_centres", centres),
                       ("accounts", accounts)):
        write_raw(wb, name, rows)
    write_raw(wb, "transactions", txns, hidden=True)

    wb.active = 0
    wb.save(args.out)
    print(f"wrote {os.path.basename(args.out)}")
    print(f"  {len(wb.sheetnames)} tabs: {', '.join(wb.sheetnames)}")
    print(f"  {len(pairs)} cost centre and account lines over {len(cost_centres)} cost "
          f"centres and {len(accounts)} accounts")
    print(f"  {len(budget)} budget rows, {len(actuals)} actual rows, "
          f"{len(txns)} transactions behind the actuals")
    print(f"  period {args.mode} to month {args.asof} ({MONTH_NAMES[args.asof - 1]}), "
          f"materiality Rs 500,000 and 5% of budget")
    print("  open it in Excel once so the formulas calculate and the two charts fill in")


if __name__ == "__main__":
    main()
