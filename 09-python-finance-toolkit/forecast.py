"""Full year forecast per cost centre, two methods side by side.

Run on its own:  python3 forecast.py
Or through the CLI: python3 cli.py --forecast
"""

import os

import pandas as pd

import variance

OUTPUT = variance.OUTPUT


def build_forecast(data):
    """Run rate against remaining budget, per cost centre, with the year's actual.

    Both methods start from the same actuals to date, so the gap between them is
    entirely an assumption about the months that have not happened yet. Keeping
    them in neighbouring columns is the point: a single forecast number hides the
    assumption, two forecast numbers force a conversation about it.
    """
    budget = data["budget"]
    actuals = data["actuals"]

    # Full year is every month in the file. To date is month 1 to the as-of month,
    # which stays a year to date window even if the variance table is showing a
    # single month, because a forecast of the year has to start from the whole year.
    fy_budget = budget.groupby("cost_centre", as_index=False)["budget_amount"].sum()
    fy_budget = fy_budget.rename(columns={"budget_amount": "fy_budget"})

    ytd = budget[budget["month_index"] <= variance.ASOF]
    ytd_budget = ytd.groupby("cost_centre", as_index=False)["budget_amount"].sum()
    ytd_budget = ytd_budget.rename(columns={"budget_amount": "ytd_budget"})

    fy_actual = actuals.groupby("cost_centre", as_index=False)["actual_amount"].sum()
    fy_actual = fy_actual.rename(columns={"actual_amount": "fy_actual"})

    ytd_a = actuals[actuals["month_index"] <= variance.ASOF]
    ytd_actual = ytd_a.groupby("cost_centre", as_index=False)["actual_amount"].sum()
    ytd_actual = ytd_actual.rename(columns={"actual_amount": "ytd_actual"})

    table = fy_budget.merge(ytd_budget, on="cost_centre")
    table = table.merge(ytd_actual, on="cost_centre").merge(fy_actual, on="cost_centre")
    table = table.merge(
        data["centres"][["cost_centre", "cost_centre_name", "owner"]], on="cost_centre", how="left"
    )

    months_left = variance.MONTHS_IN_YEAR - variance.ASOF

    # Run rate: carry the average month so far forward. It assumes the rest of the
    # year looks like the part already spent.
    table["monthly_run_rate"] = table["ytd_actual"] / variance.ASOF
    table["forecast_run_rate"] = table["ytd_actual"] + table["monthly_run_rate"] * months_left

    # Remaining budget: spend what is left of the plan, exactly as planned. It
    # assumes the overspend stops the day the report is written, which is the more
    # optimistic of the two assumptions and the one budget holders tend to offer.
    table["forecast_remaining_budget"] = table["ytd_actual"] + (
        table["fy_budget"] - table["ytd_budget"]
    )

    # The year is already closed in this practice data, so the error can be shown.
    # In a live month this column would be empty and the forecast would be the end
    # of the story. It is here because being able to say how wrong each method was
    # is worth more than either forecast.
    table["run_rate_error"] = table["forecast_run_rate"] - table["fy_actual"]
    table["remaining_budget_error"] = table["forecast_remaining_budget"] - table["fy_actual"]

    return table.sort_values("cost_centre").reset_index(drop=True)


def run(write=True):
    data = variance.load_data()
    table = build_forecast(data)
    if write:
        os.makedirs(OUTPUT, exist_ok=True)
        columns = ["cost_centre", "cost_centre_name", "owner", "fy_budget", "ytd_budget",
                   "ytd_actual", "monthly_run_rate", "forecast_run_rate",
                   "forecast_remaining_budget", "fy_actual", "run_rate_error",
                   "remaining_budget_error"]
        table[columns].to_csv(os.path.join(OUTPUT, "forecast.csv"), index=False)
    return table


def summarise(table):
    months_left = variance.MONTHS_IN_YEAR - variance.ASOF
    print(f"Forecast at month {variance.ASOF}, {months_left} months remaining")
    header = (f"  {'cost centre':<24}{'FY budget':>14}{'run rate':>14}"
              f"{'rem budget':>14}{'FY actual':>14}{'run rate err':>14}")
    print(header)
    for row in table.itertuples():
        error = row.forecast_run_rate / row.fy_actual - 1
        print(f"  {row.cost_centre_name:<24}{row.fy_budget:>14,.0f}"
              f"{row.forecast_run_rate:>14,.0f}{row.forecast_remaining_budget:>14,.0f}"
              f"{row.fy_actual:>14,.0f}{error:>13.1%}")

    fy_budget = table["fy_budget"].sum()
    fy_actual = table["fy_actual"].sum()
    run_rate = table["forecast_run_rate"].sum()
    remaining = table["forecast_remaining_budget"].sum()
    print(f"  {'Total':<24}{fy_budget:>14,.0f}{run_rate:>14,.0f}"
          f"{remaining:>14,.0f}{fy_actual:>14,.0f}{run_rate / fy_actual - 1:>13.1%}")

    closer = "run rate" if abs(run_rate - fy_actual) < abs(remaining - fy_actual) else "remaining budget"
    print(f"  closer method: {closer}. Run rate off Rs {run_rate - fy_actual:,.0f}, "
          f"remaining budget off Rs {remaining - fy_actual:,.0f}")
    if run_rate < fy_actual and remaining < fy_actual:
        print("  both methods understate the year, because the overspend accelerates after "
              "month 9. That is the argument for forecasting off drivers, not off an average.")


if __name__ == "__main__":
    summarise(run())
