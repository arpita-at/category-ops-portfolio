"""Budget versus actual variance, materiality and a price-volume-mix bridge, in pandas.

This rebuilds what project 07's Excel workbook does, from the same CSVs, so the two
can be compared figure by figure. tests/test_matches_excel.py is that comparison.

Run on its own:  python3 variance.py
Or through the CLI: python3 cli.py --variance
"""

import os

import pandas as pd

# Where the data lives. Project 07 owns these CSVs; this project only reads them,
# because two copies of the same file drift apart the moment one is edited.
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "07-budget-variance-analysis", "data")
OUTPUT = os.path.join(HERE, "output")

# The settings the committed Excel workbook is built for. They are named constants
# rather than numbers buried in the code so that a reviewer can see the whole
# policy in one place, the way the workbook's Settings tab shows it.
ASOF = 9                    # as-of month, September
MODE = "YTD"                # "YTD" for year to date, "Month" for that month alone
THRESHOLD_RS = 500_000      # a variance must be at least this many rupees
THRESHOLD_PCT = 0.05        # and at least this share of its own budget
MONTHS_IN_YEAR = 12
TOP_N = 10

# The two cost lines that get a bridge. Salaries can only be split by grade and
# freight only by lane, because those are the only places the driver data exists.
SALARY_ACCOUNT = "6010"
FREIGHT_ACCOUNT = "6100"


def load_data():
    """Read every CSV project 07 uses and return them in a dictionary.

    account and cost_centre are read as text on purpose. Account 6010 is a code,
    not a quantity, and if pandas reads it as a number it stops matching the
    string "6010" used everywhere else.
    """
    text_codes = {"account": str, "cost_centre": str}
    return {
        "budget": pd.read_csv(os.path.join(DATA, "budget.csv"), dtype=text_codes),
        "actuals": pd.read_csv(os.path.join(DATA, "actuals.csv"), dtype=text_codes),
        "headcount": pd.read_csv(os.path.join(DATA, "headcount.csv"), dtype=text_codes),
        "lanes": pd.read_csv(os.path.join(DATA, "freight_lanes.csv")),
        "centres": pd.read_csv(os.path.join(DATA, "cost_centres.csv"), dtype=text_codes),
        "accounts": pd.read_csv(os.path.join(DATA, "accounts.csv"), dtype=text_codes),
        "transactions": pd.read_csv(os.path.join(DATA, "transactions.csv"), dtype=text_codes),
    }


def in_period(frame):
    """Keep only the months the report covers.

    One pair of bounds makes a single month and a year to date view the same
    filter, which is the same trick the workbook's two period cells use.
    """
    first_month = 1 if MODE == "YTD" else ASOF
    return frame[(frame["month_index"] >= first_month) & (frame["month_index"] <= ASOF)]


def build_variance_table(data):
    """One row per cost centre and account: budget, actual, variance, materiality."""
    budget = in_period(data["budget"])
    actuals = in_period(data["actuals"])

    # Sum to the cost centre and account grain before joining. Joining first and
    # summing after would multiply every budget row by its matching actual rows.
    budget_by_line = budget.groupby(["cost_centre", "account"], as_index=False)["budget_amount"].sum()
    actual_by_line = actuals.groupby(["cost_centre", "account"], as_index=False)["actual_amount"].sum()

    table = pd.merge(budget_by_line, actual_by_line, on=["cost_centre", "account"], how="outer")
    table[["budget_amount", "actual_amount"]] = table[["budget_amount", "actual_amount"]].fillna(0.0)

    # Positive variance means overspend. Finance packs differ on the sign, so it
    # is stated here once and the favourable or adverse label is derived from it.
    table["variance"] = table["actual_amount"] - table["budget_amount"]
    table["variance_pct"] = table["variance"] / table["budget_amount"]

    table["direction"] = "On budget"
    table.loc[table["variance"] > 0, "direction"] = "Adverse"
    table.loc[table["variance"] < 0, "direction"] = "Favourable"

    # Both gates, not one. The rupee gate alone lets through a line that is 40%
    # over a tiny budget; the percent gate alone hides a Rs 750,000 overspend on
    # a large one. Both of those cases exist in this data.
    table["material"] = (
        (table["variance"].abs() >= THRESHOLD_RS)
        & (table["variance_pct"].abs() >= THRESHOLD_PCT)
    )

    # Names for reading, codes for joining.
    table = table.merge(
        data["centres"][["cost_centre", "cost_centre_name", "owner"]], on="cost_centre", how="left"
    )
    table = table.merge(data["accounts"][["account", "account_name"]], on="account", how="left")

    return table.sort_values(["cost_centre", "account"]).reset_index(drop=True)


def headline_totals(table):
    """The four numbers that go at the top of the pack."""
    adverse_rows = table[table["variance"] > 0]
    favourable_rows = table[table["variance"] < 0]
    total_budget = table["budget_amount"].sum()
    total_variance = table["variance"].sum()
    return {
        "total_budget": total_budget,
        "total_actual": table["actual_amount"].sum(),
        "total_variance": total_variance,
        "variance_pct": total_variance / total_budget,
        "line_count": len(table),
        "adverse_count": len(adverse_rows),
        "material_count": int(table["material"].sum()),
        "adverse_total": adverse_rows["variance"].sum(),
        "favourable_total": favourable_rows["variance"].sum(),
    }


def top_adverse(table, how_many=TOP_N):
    """The largest overspends by rupees.

    Ranking by rupees and gating on materiality are two different tests, so a
    large line with a small percentage overrun appears here and is still not
    material. The workbook's Commentary tab keeps that distinction too.
    """
    adverse = table[table["variance"] > 0].copy()
    adverse = adverse.sort_values("variance", ascending=False).head(how_many)
    adverse["rank"] = range(1, len(adverse) + 1)
    adverse["share_of_adverse"] = adverse["variance"] / table[table["variance"] > 0]["variance"].sum()
    return adverse.reset_index(drop=True)


def pvm_bridge(segments, label, unit):
    """Split one cost line's variance into volume, mix and rate.

    `segments` is a DataFrame with one row per segment and month, carrying
    budget_qty, budget_rate, actual_qty and actual_rate. The segment is whatever
    the mix can shift across: grade for salaries, lane for freight.

    A single total variance cannot tell you whether a cost rose because you
    bought more, bought a different blend, or paid more per unit. These three
    components answer that and, by construction, add back to the variance, which
    is why the caller can assert the bridge closes to the rupee.
    """
    # Value is quantity times rate, so it has to be computed per row and then
    # summed. Summing the quantities and the rates separately and multiplying
    # would give a different, wrong number.
    segments = segments.copy()
    segments["budget_value"] = segments["budget_qty"] * segments["budget_rate"]
    segments["actual_value"] = segments["actual_qty"] * segments["actual_rate"]

    by_segment = segments.groupby("segment", as_index=False)[
        ["budget_qty", "budget_value", "actual_qty", "actual_value"]
    ].sum()

    budget_qty = by_segment["budget_qty"].sum()
    actual_qty = by_segment["actual_qty"].sum()
    budget_value = by_segment["budget_value"].sum()
    actual_value = by_segment["actual_value"].sum()
    avg_budget_rate = budget_value / budget_qty

    # Each segment's own budget and actual rate, implied by its value and quantity.
    by_segment["budget_rate"] = by_segment["budget_value"] / by_segment["budget_qty"]
    by_segment["actual_rate"] = by_segment["actual_value"] / by_segment["actual_qty"]
    by_segment["budget_share"] = by_segment["budget_qty"] / budget_qty
    by_segment["actual_share"] = by_segment["actual_qty"] / actual_qty

    # Volume: the whole quantity movement, priced at the average budget rate.
    volume = (actual_qty - budget_qty) * avg_budget_rate

    # Mix: the share that moved towards or away from the dearer segments, at the
    # actual total quantity, valued at how far each segment's budget rate sits
    # from the average. Volume is already holding the total movement, so mix only
    # has to carry the blend.
    by_segment["mix_part"] = (
        (by_segment["actual_share"] - by_segment["budget_share"])
        * actual_qty
        * (by_segment["budget_rate"] - avg_budget_rate)
    )
    mix = by_segment["mix_part"].sum()

    # Rate: what was actually bought, at the change in price per unit.
    by_segment["rate_part"] = by_segment["actual_qty"] * (
        by_segment["actual_rate"] - by_segment["budget_rate"]
    )
    rate = by_segment["rate_part"].sum()

    return {
        "cost_line": label,
        "unit": unit,
        "budget": budget_value,
        "actual": actual_value,
        "variance": actual_value - budget_value,
        "volume": volume,
        "mix": mix,
        "rate": rate,
        "budget_qty": budget_qty,
        "actual_qty": actual_qty,
        "avg_budget_rate": avg_budget_rate,
        "avg_actual_rate": actual_value / actual_qty,
        # Must read 0. If it does not, the three components are not the whole
        # variance and anything said about the cause is guesswork.
        "check": (actual_value - budget_value) - (volume + mix + rate),
    }


def salary_bridge(data):
    """Salaries split by grade. Quantity is employee-months, rate is cost per head."""
    rows = in_period(data["headcount"])
    segments = pd.DataFrame({
        "segment": rows["grade"],
        "budget_qty": rows["budget_heads"],
        "budget_rate": rows["budget_cost_per_head"],
        "actual_qty": rows["actual_heads"],
        "actual_rate": rows["actual_cost_per_head"],
    })
    return pvm_bridge(segments, "Salaries and wages", "employee-months")


def freight_bridge(data):
    """Freight split by lane. Quantity is tonnes, rate is rupees per tonne."""
    rows = in_period(data["lanes"])
    segments = pd.DataFrame({
        "segment": rows["lane"],
        "budget_qty": rows["budget_tonnes"],
        "budget_rate": rows["budget_rate_per_tonne"],
        "actual_qty": rows["actual_tonnes"],
        "actual_rate": rows["actual_rate_per_tonne"],
    })
    return pvm_bridge(segments, "Freight and logistics", "tonnes")


def ledger_tie_out(data):
    """The largest gap between an actual and the sum of its own transactions.

    The first question anybody asks a variance report is whether the actuals are
    real, so this is checked before any of the analysis is believed.
    """
    txns = data["transactions"].copy()
    txns["month_index"] = pd.to_datetime(txns["txn_date"]).dt.month
    posted = txns.groupby(["cost_centre", "account", "month_index"], as_index=False)["amount"].sum()

    compared = data["actuals"].merge(
        posted, on=["cost_centre", "account", "month_index"], how="left"
    )
    compared["amount"] = compared["amount"].fillna(0.0)
    return (compared["actual_amount"] - compared["amount"]).abs().max()


def run(write=True):
    """Build everything and optionally write the three CSVs. Returns the results."""
    data = load_data()
    table = build_variance_table(data)
    totals = headline_totals(table)
    bridges = [salary_bridge(data), freight_bridge(data)]
    top = top_adverse(table)

    if write:
        os.makedirs(OUTPUT, exist_ok=True)
        columns = ["cost_centre", "cost_centre_name", "account", "account_name",
                   "budget_amount", "actual_amount", "variance", "variance_pct",
                   "direction", "material", "owner"]
        table[columns].to_csv(os.path.join(OUTPUT, "variance.csv"), index=False)
        table[table["material"]][columns].to_csv(
            os.path.join(OUTPUT, "material_lines.csv"), index=False
        )
        pd.DataFrame(bridges).to_csv(os.path.join(OUTPUT, "pvm_bridge.csv"), index=False)

    return {"data": data, "table": table, "totals": totals, "bridges": bridges, "top": top}


def summarise(result):
    """Print the pack the way a reviewer reads it: how big, does it matter, what drove it."""
    totals = result["totals"]
    print(f"Variance, {MODE} to month {ASOF}, materiality Rs {THRESHOLD_RS:,} and {THRESHOLD_PCT:.0%}")
    print(f"  budget     Rs {totals['total_budget']:>15,.0f}")
    print(f"  actual     Rs {totals['total_actual']:>15,.0f}")
    print(f"  variance   Rs {totals['total_variance']:>15,.0f}   {totals['variance_pct']:.2%} over plan")
    print(f"  {totals['line_count']} lines, {totals['adverse_count']} adverse, "
          f"{totals['material_count']} material")
    print(f"  adverse Rs {totals['adverse_total']:,.0f} against a favourable offset of "
          f"Rs {totals['favourable_total']:,.0f}")
    print(f"  ledger tie-out, largest gap between an actual and its transactions: "
          f"Rs {ledger_tie_out(result['data']):.4f}")

    print("\nPrice, volume and mix bridge")
    for bridge in result["bridges"]:
        print(f"  {bridge['cost_line']}: variance Rs {bridge['variance']:,.0f} "
              f"= volume Rs {bridge['volume']:,.0f} + mix Rs {bridge['mix']:,.0f} "
              f"+ rate Rs {bridge['rate']:,.0f}")
        print(f"    {bridge['unit']}: budget {bridge['budget_qty']:,.0f} "
              f"actual {bridge['actual_qty']:,.0f}, rate budget "
              f"Rs {bridge['avg_budget_rate']:,.2f} actual Rs {bridge['avg_actual_rate']:,.2f}")
        print(f"    bridge check, must be zero: {bridge['check']:.4f}")

    print(f"\nTop {TOP_N} adverse by rupees")
    for row in result["top"].itertuples():
        flag = "" if row.material else "   not material, under the percent gate"
        print(f"  {row.rank:>2}. {row.cost_centre_name:<24}{row.account_name:<26}"
              f"Rs {row.variance:>12,.0f}{row.variance_pct:>8.1%}"
              f"{row.share_of_adverse:>8.1%} of adverse{flag}")


if __name__ == "__main__":
    summarise(run())
