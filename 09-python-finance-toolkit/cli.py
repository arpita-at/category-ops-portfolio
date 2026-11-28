"""One entry point for the whole toolkit.

    python3 cli.py --all          variance, forecast and charts
    python3 cli.py --variance     the variance table, materiality and the bridge
    python3 cli.py --forecast     the full year forecast
    python3 cli.py --charts       the three PNGs

Exits 0 if everything ran and the self-checks held, 1 if anything failed. The exit
code matters because this is meant to be runnable from CI, where nobody reads the
output unless it is red.
"""

import argparse
import sys

import charts
import forecast
import variance

PENNY = 0.011   # rupee rounding tolerance, the same one project 07's verifier uses


def do_variance():
    """Build the variance table and assert the identities that have to hold."""
    result = variance.run()
    variance.summarise(result)

    totals = result["totals"]
    table = result["table"]

    # These are not decoration. If a variance does not equal actual less budget,
    # or a bridge does not close, every sentence written off these numbers is
    # wrong, and that is the sort of thing a reviewer finds rather than the author.
    problems = []
    line_check = (table["variance"] - (table["actual_amount"] - table["budget_amount"])).abs().max()
    if line_check > 1e-9:
        problems.append(f"variance does not equal actual less budget, worst Rs {line_check}")

    if abs(totals["adverse_total"] + totals["favourable_total"] - totals["total_variance"]) > PENNY:
        problems.append("adverse plus favourable does not equal the total variance")

    for bridge in result["bridges"]:
        if abs(bridge["check"]) > PENNY:
            problems.append(f"{bridge['cost_line']} bridge is off by Rs {bridge['check']}")

    gap = variance.ledger_tie_out(result["data"])
    if gap > PENNY:
        problems.append(f"an actual does not equal the sum of its transactions, worst Rs {gap}")

    print(f"\nWrote {variance.OUTPUT}/variance.csv, material_lines.csv, pvm_bridge.csv")
    return result, problems


def do_forecast():
    table = forecast.run()
    forecast.summarise(table)
    print(f"\nWrote {forecast.OUTPUT}/forecast.csv")
    return []


def do_charts(result):
    paths = charts.run(result)
    charts.summarise(paths)
    return []


def main():
    parser = argparse.ArgumentParser(
        description="Budget variance, forecast and charts in pandas, over project 07's data."
    )
    parser.add_argument("--all", action="store_true", help="run everything")
    parser.add_argument("--variance", action="store_true", help="variance table and PVM bridge")
    parser.add_argument("--forecast", action="store_true", help="full year forecast")
    parser.add_argument("--charts", action="store_true", help="the three PNGs")
    args = parser.parse_args()

    # No flags at all is a mistake, not a request to do nothing silently.
    if not (args.all or args.variance or args.forecast or args.charts):
        parser.print_help()
        return 1

    problems = []
    result = None

    if args.all or args.variance:
        result, found = do_variance()
        problems += found
        print()

    if args.all or args.forecast:
        problems += do_forecast()
        print()

    if args.all or args.charts:
        # Charts reuse the variance result when it is already built, so --all reads
        # the CSVs once rather than three times.
        problems += do_charts(result)
        print()

    if problems:
        print(f"{len(problems)} check(s) failed:")
        for problem in problems:
            print(f"  {problem}")
        return 1

    print("All self-checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
