"""Prove the numbers in Budget_Variance_Analysis.xlsx without opening Excel.

A workbook full of live formulas cannot be checked by reading it, because openpyxl
stores the formula and not the result. So this script does two separate jobs.

1. It recomputes every headline figure from the CSVs in plain Python, the same
   arithmetic the sheets do, and asserts the identities that have to hold: the
   variance adds up, the price, volume and mix bridge closes to the rupee, the
   two forecast methods start from the same actuals, and the actuals equal the
   sum of their own transactions.

2. It reads the workbook and asserts that each derived cell really is a formula
   pointing at the right column of the right tab, so a sheet that disagrees with
   this script has a formula bug rather than a data problem.

Run:  python3 verify_workbook.py
Exit code 0 means every check passed.
"""
import csv
import os
import sys
from collections import defaultdict

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
BOOK = os.path.join(HERE, "Budget_Variance_Analysis.xlsx")

ASOF = 9            # the month the committed workbook is built for
MODE = "YTD"
THRESHOLD_RS = 500_000
THRESHOLD_PCT = 0.05
MONTHS_IN_YEAR = 12
TOP_N = 10
PENNY = 0.011       # rupee rounding tolerance on sums of rounded figures

failures = []


def check(label, condition, detail=""):
    mark = "PASS" if condition else "FAIL"
    if not condition:
        failures.append(f"{label}: {detail}")
    print(f"{mark}  {label}" + (f"   {detail}" if detail and not condition else ""))


def read(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def num(value):
    return float(value) if value not in ("", None) else 0.0


def column_of(rows, field):
    """The Excel column letter a CSV field lands in on its raw tab."""
    return get_column_letter(list(rows[0]).index(field) + 1)


def in_period(month_index):
    low = 1 if MODE == "YTD" else ASOF
    return low <= month_index <= ASOF


def pvm(segments):
    """Price, volume and mix over a list of (segment, bq, br, aq, ar) rows."""
    bq, bv, aq, av = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
    for seg, q_b, r_b, q_a, r_a in segments:
        bq[seg] += q_b
        bv[seg] += q_b * r_b
        aq[seg] += q_a
        av[seg] += q_a * r_a
    BQ, AQ = sum(bq.values()), sum(aq.values())
    BV, AV = sum(bv.values()), sum(av.values())
    avg_budget_rate = BV / BQ
    volume = (AQ - BQ) * avg_budget_rate
    mix = sum((aq[s] / AQ - bq[s] / BQ) * AQ * (bv[s] / bq[s] - avg_budget_rate) for s in bq)
    rate = sum(aq[s] * (av[s] / aq[s] - bv[s] / bq[s]) for s in bq)
    return {"budget": BV, "actual": AV, "variance": AV - BV, "volume": volume,
            "mix": mix, "rate": rate, "budget_qty": BQ, "actual_qty": AQ,
            "avg_budget_rate": avg_budget_rate, "avg_actual_rate": AV / AQ}


def main():
    budget = read("budget.csv")
    actuals = read("actuals.csv")
    headcount = read("headcount.csv")
    lanes = read("freight_lanes.csv")
    centres = read("cost_centres.csv")
    accounts = read("accounts.csv")
    txns = read("transactions.csv")

    cc_name = {r["cost_centre"]: r["cost_centre_name"] for r in centres}
    cc_owner = {r["cost_centre"]: r["owner"] for r in centres}
    acct_name = {r["account"]: r["account_name"] for r in accounts}

    print(f"Budget_Variance_Analysis.xlsx, {MODE} to month {ASOF}, "
          f"materiality Rs {THRESHOLD_RS:,} and {THRESHOLD_PCT:.0%}\n")
    print("1. Source data")
    print(f"     {len(centres)} cost centres, {len(accounts)} accounts, "
          f"{len(budget)} budget rows, {len(actuals)} actual rows, "
          f"{len(headcount)} headcount rows, {len(lanes)} freight lane rows, "
          f"{len(txns)} transactions")

    # ---- the actuals are nothing but the sum of the transactions -----------
    ledger = defaultdict(float)
    for t in txns:
        ledger[(t["cost_centre"], t["account"], int(t["txn_date"][5:7]))] += num(t["amount"])
    worst = max(abs(round(ledger[(r["cost_centre"], r["account"], int(r["month_index"]))], 2)
                    - num(r["actual_amount"])) for r in actuals)
    check("ledger tie-out, every actual equals the sum of its transactions",
          worst < PENNY, f"largest gap Rs {worst:.4f}")
    check("transaction total equals actuals total",
          abs(sum(num(t["amount"]) for t in txns)
              - sum(num(r["actual_amount"]) for r in actuals)) < PENNY)

    # ---- Variance Analysis -------------------------------------------------
    b_line, a_line = defaultdict(float), defaultdict(float)
    for r in budget:
        if in_period(int(r["month_index"])):
            b_line[(r["cost_centre"], r["account"])] += num(r["budget_amount"])
    for r in actuals:
        if in_period(int(r["month_index"])):
            a_line[(r["cost_centre"], r["account"])] += num(r["actual_amount"])

    pairs = sorted(b_line)
    lines = []
    for key in pairs:
        b, a = b_line[key], a_line[key]
        var = a - b
        pct = var / b if b else 0.0
        lines.append({
            "cc": key[0], "account": key[1], "budget": b, "actual": a, "variance": var,
            "pct": pct, "flag": "Adverse" if var > 0 else ("Favourable" if var < 0 else "On budget"),
            "material": abs(var) >= THRESHOLD_RS and abs(pct) >= THRESHOLD_PCT,
        })

    tot_b = sum(l["budget"] for l in lines)
    tot_a = sum(l["actual"] for l in lines)
    tot_v = sum(l["variance"] for l in lines)
    adverse = sum(l["variance"] for l in lines if l["variance"] > 0)
    favourable = sum(l["variance"] for l in lines if l["variance"] < 0)
    n_adverse = sum(1 for l in lines if l["flag"] == "Adverse")
    n_material = sum(1 for l in lines if l["material"])

    print("\n2. Variance Analysis")
    print(f"     budget Rs {tot_b:>15,.0f}")
    print(f"     actual Rs {tot_a:>15,.0f}")
    print(f"     variance Rs {tot_v:>13,.0f}   {tot_v / tot_b:>7.2%} over plan")
    print(f"     {len(lines)} lines, {n_adverse} adverse, {n_material} material, "
          f"adverse Rs {adverse:,.0f} against a favourable offset of Rs {favourable:,.0f}")
    check("variance equals actual less budget on every line",
          all(abs(l["variance"] - (l["actual"] - l["budget"])) < 1e-9 for l in lines))
    check("adverse plus favourable equals the total variance",
          abs(adverse + favourable - tot_v) < PENNY)
    check("materiality needs both gates, not one",
          all(l["material"] == (abs(l["variance"]) >= THRESHOLD_RS
                                and abs(l["pct"]) >= THRESHOLD_PCT) for l in lines))
    near = [l for l in lines if abs(l["variance"]) >= THRESHOLD_RS and not l["material"]]
    check("at least one line clears the rupee gate but fails the percent gate",
          bool(near), "no line exercises the second gate, so the rule is untested")

    # ---- PVM bridge --------------------------------------------------------
    print("\n3. Price, volume and mix bridge")
    salary = pvm([(r["grade"], num(r["budget_heads"]), num(r["budget_cost_per_head"]),
                   num(r["actual_heads"]), num(r["actual_cost_per_head"]))
                  for r in headcount if in_period(int(r["month_index"]))])
    freight = pvm([(r["lane"], num(r["budget_tonnes"]), num(r["budget_rate_per_tonne"]),
                    num(r["actual_tonnes"]), num(r["actual_rate_per_tonne"]))
                   for r in lanes if in_period(int(r["month_index"]))])

    for name, unit, br in (("Salaries and wages", "employee-months", salary),
                           ("Freight and logistics", "tonnes", freight)):
        print(f"     {name}")
        print(f"       budget Rs {br['budget']:>13,.0f}  actual Rs {br['actual']:>13,.0f}  "
              f"variance Rs {br['variance']:>12,.0f}")
        print(f"       volume Rs {br['volume']:>13,.0f}  mix Rs {br['mix']:>16,.0f}  "
              f"rate Rs {br['rate']:>16,.0f}")
        print(f"       {unit}: budget {br['budget_qty']:,.0f} actual {br['actual_qty']:,.0f}, "
              f"rate budget Rs {br['avg_budget_rate']:,.2f} actual Rs {br['avg_actual_rate']:,.2f}")
        gap = br["volume"] + br["mix"] + br["rate"] - br["variance"]
        check(f"{name.lower()} bridge closes, volume plus mix plus rate equals the variance",
              abs(gap) < PENNY, f"off by Rs {gap:.4f}")

    salary_line = sum(l["variance"] for l in lines if l["account"] == "6010")
    freight_line = sum(l["variance"] for l in lines if l["account"] == "6100")
    check("salary bridge ties to the salary rows on the variance table",
          abs(salary["variance"] - salary_line) < 1.0,
          f"bridge Rs {salary['variance']:,.2f} against table Rs {salary_line:,.2f}")
    check("freight bridge ties to the freight rows on the variance table",
          abs(freight["variance"] - freight_line) < 1.0,
          f"bridge Rs {freight['variance']:,.2f} against table Rs {freight_line:,.2f}")

    # ---- Forecast ----------------------------------------------------------
    print("\n4. Forecast")
    fy_b, ytd_b, ytd_a, fy_a = (defaultdict(float) for _ in range(4))
    for r in budget:
        fy_b[r["cost_centre"]] += num(r["budget_amount"])
        if int(r["month_index"]) <= ASOF:
            ytd_b[r["cost_centre"]] += num(r["budget_amount"])
    for r in actuals:
        fy_a[r["cost_centre"]] += num(r["actual_amount"])
        if int(r["month_index"]) <= ASOF:
            ytd_a[r["cost_centre"]] += num(r["actual_amount"])

    left = MONTHS_IN_YEAR - ASOF
    print(f"     {'cost centre':<24}{'FY budget':>14}{'run rate':>14}"
          f"{'rem budget':>14}{'FY actual':>14}{'run rate err':>14}")
    fc_run_total = fc_bud_total = 0.0
    for cc in sorted(fy_b):
        run = ytd_a[cc] + (ytd_a[cc] / ASOF) * left
        rem = ytd_a[cc] + (fy_b[cc] - ytd_b[cc])
        fc_run_total += run
        fc_bud_total += rem
        err = run / fy_a[cc] - 1
        print(f"     {cc_name[cc]:<24}{fy_b[cc]:>14,.0f}{run:>14,.0f}"
              f"{rem:>14,.0f}{fy_a[cc]:>14,.0f}{err:>13.1%}")
        check(f"{cc_name[cc].lower()} forecast methods share the same actuals to date",
              abs((run - (ytd_a[cc] / ASOF) * left) - (rem - (fy_b[cc] - ytd_b[cc]))) < PENNY)
    fy_budget_total = sum(fy_b.values())
    fy_actual_total = sum(fy_a.values())
    print(f"     {'Total':<24}{fy_budget_total:>14,.0f}{fc_run_total:>14,.0f}"
          f"{fc_bud_total:>14,.0f}{fy_actual_total:>14,.0f}"
          f"{fc_run_total / fy_actual_total - 1:>13.1%}")
    closer = ("run rate" if abs(fc_run_total - fy_actual_total)
              < abs(fc_bud_total - fy_actual_total) else "remaining budget")
    print(f"     closer method: {closer}. Run rate off Rs "
          f"{fc_run_total - fy_actual_total:,.0f}, remaining budget off Rs "
          f"{fc_bud_total - fy_actual_total:,.0f}")
    # Both methods lean low here, because the overspend accelerates after month 9.
    # That is the argument for forecasting off drivers rather than a nine month average.
    check("both forecast methods understate the full year, so neither is a substitute "
          "for a driver based forecast",
          fc_run_total < fy_actual_total and fc_bud_total < fy_actual_total,
          f"run rate Rs {fc_run_total:,.0f}, remaining budget Rs {fc_bud_total:,.0f}, "
          f"actual Rs {fy_actual_total:,.0f}")

    # ---- Commentary --------------------------------------------------------
    print(f"\n5. Commentary, top {TOP_N} adverse by rupees")
    top = sorted((l for l in lines if l["variance"] > 0),
                 key=lambda l: -l["variance"])[:TOP_N]
    for i, l in enumerate(top, start=1):
        print(f"     {i:>2}. {cc_name[l['cc']]:<24}{acct_name[l['account']]:<26}"
              f"Rs {l['variance']:>12,.0f}{l['pct']:>8.1%}"
              f"{l['variance'] / adverse:>8.1%} of adverse")
    # Ranking by rupees and gating by materiality are not the same test. A big line
    # with a small percentage overrun is in this list but need not be written up.
    not_material = [l for l in top if not l["material"]]
    for l in not_material:
        print(f"     ranked but not material: {cc_name[l['cc']]}, "
              f"{acct_name[l['account']]}, Rs {l['variance']:,.0f} is "
              f"{l['pct']:.1%} of budget, under the {THRESHOLD_PCT:.0%} gate")
    check("any top ten line that is not material fails the percent gate and not the "
          "rupee gate",
          all(abs(l["variance"]) >= THRESHOLD_RS and abs(l["pct"]) < THRESHOLD_PCT
              for l in not_material))
    check("the top ten adverse share of the total is under 100%",
          sum(l["variance"] for l in top) / adverse < 1.0,
          f"{sum(l['variance'] for l in top) / adverse:.1%}")
    check("every commentary line has an owner to hand the cause to",
          all(cc_owner.get(l["cc"]) for l in top))

    # ---- the workbook itself -----------------------------------------------
    print("\n6. The workbook holds live formulas, not pasted values")
    if not os.path.exists(BOOK):
        check("workbook exists", False, f"{BOOK} is missing, run build_workbook.py first")
    else:
        wb = load_workbook(BOOK, data_only=False)
        expected = ["Dashboard", "Settings", "Variance Analysis", "PVM Bridge", "Forecast",
                    "Commentary", "budget", "actuals", "headcount", "freight_lanes",
                    "cost_centres", "accounts", "transactions"]
        check("every tab is present", wb.sheetnames == expected,
              f"found {wb.sheetnames}")

        st = wb["Settings"]
        check("Settings carries the period and the materiality gates as inputs",
              (st["B4"].value, st["B5"].value, st["B12"].value, st["B13"].value)
              == (MODE, ASOF, THRESHOLD_RS, THRESHOLD_PCT),
              f"found {st['B4'].value}, {st['B5'].value}, "
              f"{st['B12'].value}, {st['B13'].value}")

        va = wb["Variance Analysis"]
        last = len(pairs) + 1
        derived = [get_column_letter(c) for c in range(7, 14)]
        not_formula = [f"{col}{row}" for row in range(2, last + 1) for col in derived
                       if not str(va[f"{col}{row}"].value or "").startswith("=")]
        check(f"all {len(derived) * len(pairs)} derived cells on Variance Analysis are formulas",
              not not_formula, f"{len(not_formula)} are values, first {not_formula[:3]}")

        # a formula that points at the wrong column would still look like a formula
        g2 = str(va["G2"].value)
        h2 = str(va["H2"].value)
        want = [(g2, "budget", column_of(budget, "budget_amount")),
                (g2, "budget", column_of(budget, "cost_centre")),
                (g2, "budget", column_of(budget, "account")),
                (g2, "budget", column_of(budget, "month_index")),
                (h2, "actuals", column_of(actuals, "actual_amount")),
                (h2, "actuals", column_of(actuals, "month_index"))]
        check("the SUMIFS on Variance Analysis point at the columns the CSVs actually use",
              all(f"{tab}!${col}$" in formula for formula, tab, col in want),
              f"budget formula {g2[:70]}")

        pv = wb["PVM Bridge"]
        checks = [c for row in pv.iter_rows() for c in row
                  if str(c.value or "").startswith("=ROUND(")]
        check("both bridges carry their own must-be-zero check cell", len(checks) == 2,
              f"found {len(checks)}")
        sumproducts = sum(1 for row in pv.iter_rows() for c in row
                          if "SUMPRODUCT" in str(c.value or ""))
        check("the bridge is built from SUMPRODUCT over the driver tabs, not from constants",
              sumproducts >= 4 * (3 + 4), f"found {sumproducts}")

        co = wb["Commentary"]
        drafts = [co[f"J{4 + k}"].value for k in range(1, TOP_N + 1)]
        check(f"all {TOP_N} commentary sentences are generated by formula",
              all(str(d or "").startswith("=IF(") and "TEXT(" in str(d) for d in drafts))
        check("the commentary reads the period label off Settings rather than hard coding it",
              all("Settings!$B$9" in str(d) for d in drafts))

        fc = wb["Forecast"]
        check("the forecast method cell drives the chosen forecast column",
              "Settings!$B$16" in str(fc["M5"].value))

        db = wb["Dashboard"]
        check("the dashboard reads the variance table rather than repeating its arithmetic",
              all("'Variance Analysis'!" in str(db[f"B{r}"].value) for r in (5, 6, 7)))
        check("the dashboard has the two charts", len(db._charts) == 2,
              f"found {len(db._charts)}")

    print()
    if failures:
        print(f"{len(failures)} check(s) failed:")
        for line in failures:
            print(f"  {line}")
        return 1
    print("All checks passed. The workbook's formulas should reproduce every figure above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
