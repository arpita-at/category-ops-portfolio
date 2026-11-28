"""t5. A sale order for more than free stock is refused, and nothing is allocated."""
from app import db


def test_sale_order_above_free_stock_allocates_nothing(client, conn, picks):
    pick = picks[0]
    free = db.free_stock(conn, pick["sku"])
    assert free > 0
    too_many = free + 1

    cpo = client.post("/customer-pos", json={
        "customer": "Quick commerce buyer",
        "lines": [{"sku": pick["sku"], "qty": too_many,
                   "landing_price": pick["landing_price"], "mrp": pick["mrp"]}]}).json()

    response = client.post("/sale-orders", json={
        "cpo_no": cpo["cpo_no"],
        "lines": [{"sku": pick["sku"], "qty": too_many}]})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["free_stock"] == free
    assert f"{too_many:g}" in detail["error"]

    assert conn.execute("SELECT COUNT(*) AS c FROM sale_orders").fetchone()["c"] == 0
    assert conn.execute("SELECT COUNT(*) AS c FROM so_lines").fetchone()["c"] == 0
    assert db.allocated(conn, pick["sku"]) == 0
    assert db.free_stock(conn, pick["sku"]) == free

    # One unit less is fine, which shows the refusal was the quantity and not the SKU.
    ok = client.post("/sale-orders", json={
        "cpo_no": cpo["cpo_no"], "lines": [{"sku": pick["sku"], "qty": free}]})
    assert ok.status_code == 201
    assert db.free_stock(conn, pick["sku"]) == 0
