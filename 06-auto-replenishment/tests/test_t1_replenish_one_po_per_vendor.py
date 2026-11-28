"""t1. Low stock on five SKUs raises one PO per vendor, in whole case packs,
and a second run in the same ISO week raises nothing new.
"""
from jobs import replenish


def test_five_low_skus_give_one_po_per_vendor_in_whole_cases(client, data_dir, as_of):
    # The five SKUs with the least cover left, which is where a buyer would start.
    lowest = replenish.plan(client, data_dir)[:5]
    assert len(lowest) == 5
    case_pack = {row["sku"]: row["case_pack"] for row in lowest}
    vendors = {row["vendor"] for row in lowest}

    summary = replenish.run(client, data_dir, as_of=as_of.isoformat(),
                            limit_skus=list(case_pack))
    assert summary["errors"] == []
    assert len(summary["pos_created"]) == len(vendors)
    assert {po["vendor"] for po in summary["pos_created"]} == vendors

    raised = client.get("/purchase-orders").json()
    assert len(raised) == len(vendors)
    ordered_lines = [line for po in raised for line in po["lines"]]
    assert len(ordered_lines) == 5
    for line in ordered_lines:
        pack = case_pack[line["sku"]]
        assert line["qty"] % pack == 0, f"{line['sku']} qty {line['qty']} is part cases"
        assert line["qty"] >= pack


def test_second_run_in_the_same_week_creates_nothing(client, data_dir, as_of):
    lowest = replenish.plan(client, data_dir)[:5]
    first = replenish.run(client, data_dir, as_of=as_of.isoformat(),
                          limit_skus=[row["sku"] for row in lowest])
    assert first["pos_created"]

    again = replenish.run(client, data_dir, as_of=as_of.isoformat(),
                          limit_skus=[row["sku"] for row in lowest])
    assert again["pos_created"] == []

    # And the guard itself: the same order posted twice is the same PO, not two.
    vendor = lowest[0]["vendor"]
    body = {"vendor": vendor, "po_date": as_of.isoformat(),
            "lines": [{"sku": r["sku"], "qty": r["order_qty"]}
                      for r in lowest if r["vendor"] == vendor]}
    replay = client.post("/purchase-orders", json=body).json()
    assert replay["created"] is False
    assert replay["po_no"] == next(po["po_no"] for po in first["pos_created"]
                                   if po["vendor"] == vendor)
    assert len(client.get("/purchase-orders").json()) == len(first["pos_created"])
