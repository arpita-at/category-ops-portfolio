"""Three charts off the variance table, saved as PNGs.

Each chart answers one question. A chart that needs a paragraph of explanation is
a table that has not been written yet, so there are only three here.

Run on its own:  python3 charts.py
Or through the CLI: python3 cli.py --charts
"""

import os

import matplotlib

# Agg draws to a file instead of to a window. Without it this crashes on a server
# or in GitHub Actions, where there is no screen to open a window on.
matplotlib.use("Agg")

import matplotlib.pyplot as plt

import variance

CHARTS = os.path.join(variance.OUTPUT, "charts")

# Rupees are large numbers. Everything is plotted in millions with the axis label
# saying so, because axis ticks reading 5,665,790 are unreadable at chart size.
MILLION = 1_000_000


def chart_top_adverse(top):
    """Horizontal bars, largest overspend at the top.

    Horizontal because the labels are "Supply Chain, Freight & Logistics", and
    those do not fit under a vertical bar without being turned on their side.
    """
    labels = [f"{row.cost_centre_name}\n{row.account_name}" for row in top.itertuples()]
    values = [row.variance / MILLION for row in top.itertuples()]

    figure, axes = plt.subplots(figsize=(10, 7))
    positions = range(len(labels))
    axes.barh(positions, values, color="#b03a2e")
    axes.set_yticks(list(positions))
    axes.set_yticklabels(labels, fontsize=8)

    # Rank 1 at the top. Matplotlib counts the y axis upwards, so without this the
    # largest variance ends up at the bottom.
    axes.invert_yaxis()

    axes.set_xlabel("Adverse variance, Rs million")
    axes.set_title(f"Ten largest adverse variances, {variance.MODE} to month {variance.ASOF}")
    axes.grid(axis="x", linestyle=":", alpha=0.6)

    for position, value in zip(positions, values):
        axes.text(value, position, f" {value:,.2f}", va="center", fontsize=8)

    figure.tight_layout()
    path = os.path.join(CHARTS, "top_ten_adverse.png")
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def chart_budget_vs_actual(table):
    """Budget and actual side by side for each cost centre.

    Two bars per centre rather than one bar of the variance, because the size of
    the gap only means something next to the size of the budget it came out of.
    """
    by_centre = table.groupby("cost_centre_name", as_index=False)[
        ["budget_amount", "actual_amount"]
    ].sum()
    by_centre = by_centre.sort_values("budget_amount", ascending=False)

    figure, axes = plt.subplots(figsize=(10, 6))
    positions = range(len(by_centre))
    bar_width = 0.4

    axes.bar([p - bar_width / 2 for p in positions],
             by_centre["budget_amount"] / MILLION,
             width=bar_width, label="Budget", color="#2e5c8a")
    axes.bar([p + bar_width / 2 for p in positions],
             by_centre["actual_amount"] / MILLION,
             width=bar_width, label="Actual", color="#b03a2e")

    axes.set_xticks(list(positions))
    axes.set_xticklabels(by_centre["cost_centre_name"], rotation=30, ha="right", fontsize=9)
    axes.set_ylabel("Rs million")
    axes.set_title(f"Budget against actual by cost centre, {variance.MODE} to month {variance.ASOF}")
    axes.legend()
    axes.grid(axis="y", linestyle=":", alpha=0.6)

    figure.tight_layout()
    path = os.path.join(CHARTS, "budget_vs_actual_by_cost_centre.png")
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def chart_cumulative_burn(data):
    """Cumulative budget against cumulative actual, month by month, all twelve months.

    The month by month bars in the pack show where each month landed. This shows
    the gap compounding, which is the thing a reviewer actually wants to see: the
    two lines separate in the middle of the year and never come back together.
    """
    budget_by_month = data["budget"].groupby("month_index", as_index=False)["budget_amount"].sum()
    actual_by_month = data["actuals"].groupby("month_index", as_index=False)["actual_amount"].sum()
    months = budget_by_month.merge(actual_by_month, on="month_index").sort_values("month_index")

    months["cumulative_budget"] = months["budget_amount"].cumsum() / MILLION
    months["cumulative_actual"] = months["actual_amount"].cumsum() / MILLION

    figure, axes = plt.subplots(figsize=(10, 6))
    axes.plot(months["month_index"], months["cumulative_budget"],
              marker="o", label="Cumulative budget", color="#2e5c8a")
    axes.plot(months["month_index"], months["cumulative_actual"],
              marker="o", label="Cumulative actual", color="#b03a2e")

    # Everything to the right of this line is outside the reporting period, so it
    # is forecast territory in a live month even though the data is complete here.
    axes.axvline(variance.ASOF, color="grey", linestyle="--", linewidth=1)
    axes.text(variance.ASOF + 0.1, months["cumulative_budget"].min(),
              f"as-of month {variance.ASOF}", fontsize=8, color="grey")

    axes.set_xlabel("Month index")
    axes.set_ylabel("Cumulative spend, Rs million")
    axes.set_title("Cumulative budget against cumulative actual, full year")
    axes.set_xticks(list(months["month_index"]))
    axes.legend()
    axes.grid(linestyle=":", alpha=0.6)

    figure.tight_layout()
    path = os.path.join(CHARTS, "cumulative_burn.png")
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def run(result=None):
    """Draw all three charts. Pass in variance.run()'s result to avoid reloading."""
    if result is None:
        result = variance.run(write=False)
    os.makedirs(CHARTS, exist_ok=True)
    return [
        chart_top_adverse(result["top"]),
        chart_budget_vs_actual(result["table"]),
        chart_cumulative_burn(result["data"]),
    ]


def summarise(paths):
    print(f"Charts written to {CHARTS}")
    for path in paths:
        print(f"  {os.path.basename(path)}")


if __name__ == "__main__":
    summarise(run())
