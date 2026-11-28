"""t6. On a closed customer PO, invoice total less accepted customer claims is
exactly the cash applied.
"""
SHORT_UNITS = 2.0


def test_cash_applied_equals_invoice_less_accepted_claims(client, conn, picks):
    cpo = client.post("/customer-pos", json={
        "customer": "Quick commerce buyer",
        "lines": [{"sku": p["sku"], "qty": p["qty"],
                   "landing_price": p["landing_price"], "mrp": p["mrp"]} for p in picks]}).json()
    sale = client.post("/sale-orders", json={
        "cpo_no": cpo["cpo_no"],
        "lines": [{"sku": p["sku"], "qty": p["qty"]} for p in picks]}).json()
    invoice = client.post(f"/sale-orders/{sale['so_no']}/invoice").json()
    asn = client.post("/customer-asns", json={"invoice_no": invoice["invoice_no"]})
    assert asn.status_code == 201, asn.text

    # The buyer short-receives one line, which is how a customer claim starts.
    grn = client.post("/customer-grns", json={
        "asn_no": asn.json()["asn_no"],
        "lines": [{"sku": p["sku"], "accepted_qty": p["qty"] - (SHORT_UNITS if i == 0 else 0)}
                  for i, p in enumerate(picks)]}).json()
    assert len(grn["claims"]) == 1
    assert grn["data_gaps"] == []
    claim_value = grn["claims"][0]["value"]
    assert claim_value == round(SHORT_UNITS * picks[0]["landing_price"], 2)

    payment = client.post("/payments", json={"cpo_no": cpo["cpo_no"]}).json()
    assert payment["invoiced"] == invoice["invoice_total"]
    assert payment["claims_deducted"] == claim_value
    assert payment["cash_applied"] == round(invoice["invoice_total"] - claim_value, 2)

    accepted = conn.execute(
        "SELECT COALESCE(SUM(value), 0) AS v FROM claims "
        "WHERE side = 'customer' AND ref = ? AND status = 'accepted'",
        (cpo["cpo_no"],)).fetchone()["v"]
    paid = conn.execute("SELECT cash_applied FROM payments WHERE cpo_no = ?",
                        (cpo["cpo_no"],)).fetchone()["cash_applied"]
    assert round(invoice["invoice_total"] - accepted, 2) == paid
    assert conn.execute("SELECT status FROM customer_pos WHERE cpo_no = ?",
                        (cpo["cpo_no"],)).fetchone()["status"] == "closed"
