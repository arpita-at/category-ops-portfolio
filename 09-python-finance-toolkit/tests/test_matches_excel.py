"""The pandas figures must equal the figures the Excel pack produces.

This is the point of the whole project. Project 07 builds the same analysis in
Excel and proves it with verify_workbook.py. If this toolkit gets a different
answer from the same CSVs, one of the two is wrong, and a finance pack that two
tools disagree about is not a finance pack.

WHERE THE EXPECTED NUMBERS COME FROM
Every number below was copied by hand out of the console output of:

    cd 07-budget-variance-analysis
    python3 verify_workbook.py

run on 28 November 2026, at the committed settings: YTD to month 9, materiality
Rs 500,000 and 5%. They are not copied from this toolkit's own output, because a
test that checks code against itself checks nothing. If project 07's data or
settings change, this file fails until the numbers are copied across again, which
is the behaviour wanted: the two projects are meant to be locked together.

Run:  python3 -m pytest tests/ -v
"""

import os
import sys

import pytest

# tests/ sits one level below the modules it tests, so the parent folder has to be
# on the import path before `import variance` will work.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import forecast           # noqa: E402  import after the path is fixed
import variance           # noqa: E402

# Rupee rounding tolerance. The verifier prints whole rupees, so comparisons are
# made against the rounded figure and anything inside half a rupee agrees.
RUPEE = 0.51

# ---------------------------------------------------------------------------
# Section 2 of verify_workbook.py, "Variance Analysis"
# ---------------------------------------------------------------------------
EXPECTED_TOTAL_BUDGET = 387_160_500
EXPECTED_TOTAL_ACTUAL = 408_373_780
EXPECTED_TOTAL_VARIANCE = 21_213_280
EXPECTED_LINE_COUNT = 36
EXPECTED_ADVERSE_COUNT = 25
EXPECTED_MATERIAL_COUNT = 11
EXPECTED_ADVERSE_TOTAL = 24_747_307
EXPECTED_FAVOURABLE_TOTAL = -3_534_027

# ---------------------------------------------------------------------------
# Section 3, "Price, volume and mix bridge"
# ---------------------------------------------------------------------------
EXPECTED_BRIDGES = {
    "Salaries and wages": {
        "budget": 124_509_000,
        "actual": 128_046_400,
        "variance": 3_537_400,
        "volume": 1_488_504,
        "mix": -466_971,
        "rate": 2_515_867,
    },
    "Freight and logistics": {
        "budget": 76_653_500,
        "actual": 82_319_290,
        "variance": 5_665_790,
        "volume": 3_765_117,
        "mix": 159_983,
        "rate": 1_740_690,
    },
}

# ---------------------------------------------------------------------------
# Section 5, "Commentary, top 10 adverse by rupees", in the printed order
# ---------------------------------------------------------------------------
EXPECTED_TOP_TEN = [
    ("Supply Chain", "Freight & Logistics", 5_665_790),
    ("Sales & Marketing", "Advertising & Promotions", 5_347_814),
    ("Plant Operations", "Contract Labour", 2_654_698),
    ("Plant Operations", "Salaries & Wages", 2_390_950),
    ("Plant Operations", "Power & Utilities", 2_037_693),
    ("Information Technology", "Software Subscriptions", 1_990_031),
    ("Information Technology", "Salaries & Wages", 1_021_050),
    ("Supply Chain", "Warehousing", 879_954),
    ("Supply Chain", "Salaries & Wages", 751_800),
    ("Plant Operations", "Repairs & Maintenance", 701_983),
]

# ---------------------------------------------------------------------------
# Section 4, "Forecast", the total row
# ---------------------------------------------------------------------------
EXPECTED_FY_BUDGET = 527_154_000
EXPECTED_FY_ACTUAL = 562_636_727
EXPECTED_RUN_RATE_TOTAL = 544_498_374
EXPECTED_REMAINING_BUDGET_TOTAL = 548_367_280


@pytest.fixture(scope="module")
def result():
    """Build the variance analysis once and share it across every test.

    write=False so that running the tests does not overwrite the committed CSVs.
    """
    return variance.run(write=False)


@pytest.fixture(scope="module")
def forecast_table():
    return forecast.build_forecast(variance.load_data())


def test_settings_match_the_committed_workbook():
    """If the settings drift, every expected number below is for the wrong period."""
    assert variance.ASOF == 9
    assert variance.MODE == "YTD"
    assert variance.THRESHOLD_RS == 500_000
    assert variance.THRESHOLD_PCT == 0.05


def test_total_budget_matches_excel(result):
    assert round(result["totals"]["total_budget"]) == EXPECTED_TOTAL_BUDGET


def test_total_actual_matches_excel(result):
    assert round(result["totals"]["total_actual"]) == EXPECTED_TOTAL_ACTUAL


def test_total_variance_matches_excel(result):
    assert round(result["totals"]["total_variance"]) == EXPECTED_TOTAL_VARIANCE


def test_variance_is_actual_less_budget(result):
    """The identity the whole pack rests on, checked on the totals."""
    totals = result["totals"]
    assert totals["total_variance"] == pytest.approx(
        totals["total_actual"] - totals["total_budget"], abs=RUPEE
    )


def test_line_and_material_counts_match_excel(result):
    totals = result["totals"]
    assert totals["line_count"] == EXPECTED_LINE_COUNT
    assert totals["adverse_count"] == EXPECTED_ADVERSE_COUNT
    assert totals["material_count"] == EXPECTED_MATERIAL_COUNT


def test_adverse_and_favourable_split_matches_excel(result):
    totals = result["totals"]
    assert round(totals["adverse_total"]) == EXPECTED_ADVERSE_TOTAL
    assert round(totals["favourable_total"]) == EXPECTED_FAVOURABLE_TOTAL
    assert totals["adverse_total"] + totals["favourable_total"] == pytest.approx(
        totals["total_variance"], abs=RUPEE
    )


def test_materiality_needs_both_gates(result):
    """A line is material only if it clears the rupee gate and the percent gate.

    Checked row by row rather than on the count, because the right count can come
    out of the wrong rule.
    """
    table = result["table"]
    for row in table.itertuples():
        both_gates = (
            abs(row.variance) >= variance.THRESHOLD_RS
            and abs(row.variance_pct) >= variance.THRESHOLD_PCT
        )
        assert bool(row.material) == both_gates, f"{row.cost_centre} {row.account}"


def test_at_least_one_line_fails_only_the_percent_gate(result):
    """The second gate has to actually do something, or the rule is untested.

    Supply Chain salaries is Rs 751,800 over, which clears the rupee gate, but it
    is only 3.7% of its budget, so it is not material. That line is the reason the
    pack uses two gates instead of one.
    """
    table = result["table"]
    clears_rupees_only = table[
        (table["variance"].abs() >= variance.THRESHOLD_RS) & (~table["material"])
    ]
    assert len(clears_rupees_only) >= 1


@pytest.mark.parametrize("cost_line", list(EXPECTED_BRIDGES))
def test_pvm_bridge_matches_excel(result, cost_line):
    bridge = next(b for b in result["bridges"] if b["cost_line"] == cost_line)
    expected = EXPECTED_BRIDGES[cost_line]
    for field, value in expected.items():
        assert round(bridge[field]) == value, f"{cost_line} {field}"


@pytest.mark.parametrize("cost_line", list(EXPECTED_BRIDGES))
def test_pvm_bridge_closes_to_zero(result, cost_line):
    """Volume plus mix plus rate must be the whole variance, to the rupee.

    This is the same must-be-zero cell the workbook's PVM Bridge tab carries. If
    it is not zero, something is driving the cost that the three components do not
    name, and any commentary written off the bridge is guesswork.
    """
    bridge = next(b for b in result["bridges"] if b["cost_line"] == cost_line)
    assert bridge["check"] == pytest.approx(0.0, abs=RUPEE)


@pytest.mark.parametrize("cost_line", list(EXPECTED_BRIDGES))
def test_pvm_components_sum_to_the_variance(result, cost_line):
    """The same closure stated the other way round, from the components upwards."""
    bridge = next(b for b in result["bridges"] if b["cost_line"] == cost_line)
    total = bridge["volume"] + bridge["mix"] + bridge["rate"]
    assert total == pytest.approx(bridge["variance"], abs=RUPEE)


def test_bridges_tie_to_the_variance_table(result):
    """The bridge is built from driver data, the table from the ledger.

    They are two different sources, so agreeing is a real check and not arithmetic
    repeated twice.
    """
    table = result["table"]
    salary_rows = table[table["account"] == variance.SALARY_ACCOUNT]["variance"].sum()
    freight_rows = table[table["account"] == variance.FREIGHT_ACCOUNT]["variance"].sum()

    salary_bridge = next(b for b in result["bridges"] if b["cost_line"] == "Salaries and wages")
    freight_bridge = next(b for b in result["bridges"] if b["cost_line"] == "Freight and logistics")

    assert salary_bridge["variance"] == pytest.approx(salary_rows, abs=1.0)
    assert freight_bridge["variance"] == pytest.approx(freight_rows, abs=1.0)


def test_top_ten_adverse_ranking_matches_excel(result):
    """Same ten lines, same order, same rupees as the workbook's Commentary tab."""
    top = result["top"]
    assert len(top) == len(EXPECTED_TOP_TEN)
    for position, (centre, account, amount) in enumerate(EXPECTED_TOP_TEN):
        row = top.iloc[position]
        assert row["cost_centre_name"] == centre, f"rank {position + 1}"
        assert row["account_name"] == account, f"rank {position + 1}"
        assert round(row["variance"]) == amount, f"rank {position + 1}"


def test_a_top_ten_line_can_still_be_immaterial(result):
    """Ranking by rupees and gating on materiality are different tests.

    Supply Chain salaries is ninth on the list and not material. Any line in that
    position must have failed the percent gate and not the rupee gate.
    """
    top = result["top"]
    not_material = top[~top["material"]]
    assert len(not_material) >= 1
    for row in not_material.itertuples():
        assert abs(row.variance) >= variance.THRESHOLD_RS
        assert abs(row.variance_pct) < variance.THRESHOLD_PCT


def test_actuals_are_the_sum_of_their_transactions(result):
    """The first question anybody asks a variance report is whether the actuals are real."""
    assert variance.ledger_tie_out(result["data"]) == pytest.approx(0.0, abs=RUPEE)


def test_forecast_totals_match_excel(forecast_table):
    assert round(forecast_table["fy_budget"].sum()) == EXPECTED_FY_BUDGET
    assert round(forecast_table["fy_actual"].sum()) == EXPECTED_FY_ACTUAL
    assert round(forecast_table["forecast_run_rate"].sum()) == EXPECTED_RUN_RATE_TOTAL
    assert round(forecast_table["forecast_remaining_budget"].sum()) == EXPECTED_REMAINING_BUDGET_TOTAL


def test_both_forecast_methods_understate_the_year(forecast_table):
    """The honest finding, not a rounding check.

    Both methods assume the second half looks like the first, and here the
    overspend accelerates after month 9. Neither is bad arithmetic; both are the
    wrong assumption, which is the argument for forecasting off drivers.
    """
    fy_actual = forecast_table["fy_actual"].sum()
    assert forecast_table["forecast_run_rate"].sum() < fy_actual
    assert forecast_table["forecast_remaining_budget"].sum() < fy_actual
