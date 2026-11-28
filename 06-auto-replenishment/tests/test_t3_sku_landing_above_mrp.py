"""t3. A SKU whose landing price sits above its MRP is refused, naming rule R8."""


def test_landing_price_above_mrp_is_refused_by_rule_r8(client, conn):
    response = client.post("/skus", json={
        "sku": "SKU9001", "brand": "Toybox Co", "category": "Toys",
        "title": "Toybox Co Test Item", "ean": "8900000009018",
        "hsn": "95030010", "gst_rate": 5,
        "mrp": 499, "landing_price": 625, "selling_price": 449,
        "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_g": 500,
        "case_pack": 12, "vendor": "V01 Playwell Traders",
        "brand_owner": "Riya (Toybox brand manager)"})

    assert response.status_code == 422
    detail = response.json()["detail"]
    broken = {v["rule"]: v for v in detail["violations"]}
    assert "R8" in broken, f"expected R8, got {sorted(broken)}"
    assert broken["R8"]["rule_text"] == "Landing price above MRP"
    assert "625" in broken["R8"]["found"] and "499" in broken["R8"]["found"]

    # A refused SKU is not half written.
    assert conn.execute("SELECT 1 FROM skus WHERE sku = 'SKU9001'").fetchone() is None
