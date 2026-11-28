"""A pretend vendor. Seeded, so the same run always produces the same shipment.

Confirms the PO (sometimes short), ships an ASN, then delivers a GRN where a few
lines arrive short or damaged. Nothing here talks to a real system.
"""
import argparse
import random

SHORT_RATE = 0.25        # one line in four arrives short
REJECT_RATE = 0.10       # one line in ten has damage
CONFIRM_CUT_RATE = 0.15  # the vendor confirms less than ordered this often


def serve(client, po_no, rng, as_of=None):
    """Take one PO from confirmation through to GRN. Returns what happened."""
    po = next(p for p in client.get("/purchase-orders").json() if p["po_no"] == po_no)
    events = {"po_no": po_no, "confirmed": [], "shipped": [], "received": [], "claims": []}

    # 1. Confirm, occasionally for less than was ordered.
    confirm_lines = []
    for line in po["lines"]:
        qty = float(line["qty"])
        if rng.random() < CONFIRM_CUT_RATE:
            qty = max(0.0, qty - rng.choice([6, 12, 24]))
        confirm_lines.append({"sku": line["sku"], "confirmed_qty": qty})
    response = client.post(f"/purchase-orders/{po_no}/confirm", json={"lines": confirm_lines})
    response.raise_for_status()
    events["confirmed"] = confirm_lines

    # 2. Ship what was confirmed.
    asn_lines = [l for l in confirm_lines if l["confirmed_qty"] > 0]
    if not asn_lines:
        return events
    body = {"po_no": po_no,
            "lines": [{"sku": l["sku"], "qty": l["confirmed_qty"]} for l in asn_lines]}
    if as_of:
        body["asn_date"] = as_of
    response = client.post("/asns", json=body)
    response.raise_for_status()
    events["shipped"] = body["lines"]

    # 3. Receive, with the odd short or damaged line.
    grn_lines = []
    for line in asn_lines:
        declared = line["confirmed_qty"]
        received = declared
        if rng.random() < SHORT_RATE:
            received = max(0.0, declared - rng.choice([6, 10, 12, 20]))
        rejected = rng.choice([2, 4]) if (received and rng.random() < REJECT_RATE) else 0
        rejected = min(rejected, received)
        grn_lines.append({"sku": line["sku"], "received_qty": received,
                          "accepted_qty": received - rejected, "rejected_qty": rejected})
    body = {"po_no": po_no, "lines": grn_lines}
    if as_of:
        body["grn_date"] = as_of
    response = client.post("/grns", json=body)
    response.raise_for_status()
    events["received"] = grn_lines
    events["claims"] = response.json()["claims"]
    return events


def serve_all(client, rng=None, seed=42, as_of=None):
    rng = rng or random.Random(seed)
    out = []
    for po in client.get("/purchase-orders", params={"status": "open"}).json():
        out.append(serve(client, po["po_no"], rng, as_of))
    return out


def main():
    import httpx
    parser = argparse.ArgumentParser(description="Simulate the vendor side of open POs.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        for event in serve_all(client, seed=args.seed):
            print(f"{event['po_no']}: shipped {len(event['shipped'])} lines, "
                  f"{len(event['claims'])} claims")


if __name__ == "__main__":
    main()
