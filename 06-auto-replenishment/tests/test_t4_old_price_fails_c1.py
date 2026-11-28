"""t4. The buyer revises the PO price after the invoice is cut, so the invoice now
carries the old landing price. Check C1 stops the ASN and says what to do.
"""
PRICE_RISE = 40.0


def test_asn_is_refused_with_c1_and_a_fix_when_the_invoice_price_is_stale(
        client, conn, picks):
    pick = picks[0]
    cpo = client.post("/customer-pos", json={
        "customer": "Quick commerce buyer",
        "lines": [{"sku": pick["sku"], "qty": pick["qty"],
                   "landing_price": pick["landing_price"], "mrp": pick["mrp"]}]}).json()
    sale = client.post("/sale-orders", json={
        "cpo_no": cpo["cpo_no"],
        "lines": [{"sku": pick["sku"], "qty": pick["qty"]}]}).json()
    invoice = client.post(f"/sale-orders/{sale['so_no']}/invoice").json()

    # The revision itself has no endpoint, so it is written the way the buyer's
    # system would write it: the PO moves, the invoice does not.
    revised = pick["landing_price"] + PRICE_RISE
    conn.execute("UPDATE customer_po_lines SET landing_price = ? WHERE cpo_no = ? AND sku = ?",
                 (revised, cpo["cpo_no"], pick["sku"]))
    conn.commit()

    response = client.post("/customer-asns", json={"invoice_no": invoice["invoice_no"]})
    assert response.status_code == 422
    failed = response.json()["detail"]["failed_checks"]
    c1 = [f for f in failed if f["check"] == "C1"]
    assert c1, f"expected C1, got {[f['check'] for f in failed]}"
    assert c1[0]["sku"] == pick["sku"]
    assert f"{revised:,.2f}" == c1[0]["expected_value"]
    assert c1[0]["suggested_fix"].strip()
    assert "landing price" in c1[0]["suggested_fix"]

    # Nothing shipped, so the sale order is still sitting at invoiced.
    assert conn.execute("SELECT COUNT(*) AS c FROM customer_asns").fetchone()["c"] == 0
    assert conn.execute("SELECT status FROM sale_orders WHERE so_no = ?",
                        (sale["so_no"],)).fetchone()["status"] == "invoiced"
