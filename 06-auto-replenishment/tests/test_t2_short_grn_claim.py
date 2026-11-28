"""t2. A short vendor shipment puts only the accepted units in the stock ledger,
and the claim it opens is due exactly seven working days after the GRN.
"""
import datetime as dt

from app import db

REJECTED = 4
MISSING = 10          # units the vendor declared but never delivered


def test_only_accepted_units_reach_stock_and_the_claim_is_due_in_seven_working_days(
        client, conn, as_of):
    sku = conn.execute("SELECT * FROM skus WHERE case_pack > 0 ORDER BY sku").fetchone()
    ordered = int(sku["case_pack"]) * 2
    received = ordered - MISSING
    accepted = received - REJECTED

    po = client.post("/purchase-orders", json={
        "vendor": sku["vendor"], "po_date": as_of.isoformat(),
        "lines": [{"sku": sku["sku"], "qty": ordered}]}).json()
    client.post("/asns", json={"po_no": po["po_no"], "asn_date": as_of.isoformat(),
                               "lines": [{"sku": sku["sku"], "qty": ordered}]})

    before = db.on_hand(conn, sku["sku"])
    response = client.post("/grns", json={
        "po_no": po["po_no"], "grn_date": as_of.isoformat(),
        "lines": [{"sku": sku["sku"], "received_qty": received,
                   "accepted_qty": accepted, "rejected_qty": REJECTED}]})
    assert response.status_code == 201
    grn = response.json()

    # The ledger gets the accepted units and nothing else.
    assert db.on_hand(conn, sku["sku"]) == before + accepted
    moves = conn.execute("SELECT qty_delta FROM stock_ledger WHERE ref = ?",
                         (grn["grn_no"],)).fetchall()
    assert [row["qty_delta"] for row in moves] == [accepted]

    claims = client.get("/claims", params={"side": "vendor"}).json()
    assert len(claims) == 1
    claim = claims[0]
    assert claim["qty"] == ordered - accepted == MISSING + REJECTED
    assert claim["status"] == "open"

    expected_by = db.workday(as_of, 7)
    assert claim["claim_by"] == expected_by.isoformat()
    # Seven working days from a Monday is nine calendar days, not seven.
    assert expected_by == as_of + dt.timedelta(days=9)
