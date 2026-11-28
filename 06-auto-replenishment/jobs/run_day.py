"""One simulated day, start to finish, with no server running.

fastapi.testclient drives the same routes uvicorn would serve, so the whole day
happens in one process against a throwaway database seeded from the data pack.

    python jobs/run_day.py          (from the 06-auto-replenishment folder)
"""
import argparse
import datetime as dt
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)      # so `app` and `jobs` import when run as a script

from fastapi.testclient import TestClient            # noqa: E402

from app import db, deps, main                       # noqa: E402
from jobs import replenish, vendor_sim               # noqa: E402

DATA = os.path.join(os.path.dirname(ROOT), "data")
AS_OF = "2026-11-30"              # a Monday, the same as-of date the digest uses
CUSTOMER = "Quick commerce buyer"
ORDER_QTY = 12
SHORT_UNITS = 2                   # the buyer short-receives one line


def call(client, method, path, **kwargs):
    """Fail loudly with the body, because an API error here is a broken day."""
    response = getattr(client, method)(path, **kwargs)
    if response.status_code >= 400:
        raise SystemExit(f"{method.upper()} {path} returned "
                         f"{response.status_code}: {response.text}")
    return response.json()


def sellable(conn, want, qty):
    """SKUs with free stock whose master data passes everything C1 to C8 look at."""
    hsn_map = {r["hsn_prefix"]: r["gst_rate"]
               for r in conn.execute("SELECT * FROM hsn_gst_map")}
    picks = []
    for row in conn.execute("SELECT * FROM skus ORDER BY sku"):
        ean, hsn = (row["ean"] or ""), (row["hsn"] or "")
        mrp, landing, gst = row["mrp"], row["landing_price"], row["gst_rate"]
        if not ean or not mrp or not landing or landing > mrp:
            continue
        if hsn[:4] in hsn_map and gst != hsn_map[hsn[:4]]:
            continue
        if db.free_stock(conn, row["sku"]) < qty:
            continue
        picks.append({"sku": row["sku"], "mrp": float(mrp),
                      "landing_price": float(landing)})
        if len(picks) == want:
            break
    return picks


def run(data_dir=DATA, as_of=AS_OF, db_path=None, seed=42, quiet=False):
    """Replenish, let the vendor deliver, then sell the stock on and collect cash."""
    def say(line=""):
        if not quiet:
            print(line)

    conn = db.init(path=db_path or os.path.join(tempfile.mkdtemp(), "run_day.db"),
                   data_dir=data_dir)
    deps.configure(conn, dt.date.fromisoformat(as_of))
    # No context manager on purpose: the startup hook would swap in the real database.
    client = TestClient(main.app)

    say(f"Simulated day {as_of}, fresh database seeded from the data pack")
    say(f"SKUs in master: {client.get('/health').json()['skus']}")

    # ---------------------------------------------------------------- replenish
    plan = replenish.run(client, data_dir, as_of=as_of)
    say()
    say("1. Replenishment")
    say(f"   SKUs below target cover: {plan['skus_below_target']} "
        f"across {plan['vendors']} vendors")
    for po in plan["pos_created"]:
        say(f"   raised {po['po_no']}  {po['vendor']:<24} {po['lines']:>3} lines  "
            f"Rs {po['value']:>12,.2f}")
    for error in plan["errors"]:
        say(f"   refused {error['vendor']}: {error['detail']}")

    rerun = replenish.run(client, data_dir, as_of=as_of)
    say(f"   second run the same week: {len(rerun['pos_created'])} new POs, "
        f"{len(rerun['pos_skipped_idempotent'])} stopped by the idempotency key, "
        f"{rerun['skus_below_target']} SKUs still below target")

    # ------------------------------------------------------------- vendor side
    events = vendor_sim.serve_all(client, seed=seed, as_of=as_of)
    received = sum(line["accepted_qty"] for e in events for line in e["received"])
    rejected = sum(line["rejected_qty"] for e in events for line in e["received"])
    say()
    say("2. Vendor deliveries")
    say(f"   POs served: {len(events)}   units accepted into stock: {received:,.0f}   "
        f"units rejected: {rejected:,.0f}")
    claims = client.get("/claims", params={"side": "vendor"}).json()
    say(f"   short claims opened: {len(claims)}, "
        f"Rs {sum(c['value'] for c in claims):,.2f} at PO landing price")
    for claim in claims[:10]:
        say(f"   {claim['claim_id']}  {claim['sku']}  {claim['qty']:>5,.0f} units  "
            f"Rs {claim['value']:>10,.2f}  claim by {claim['claim_by']}")
    if len(claims) > 10:
        say(f"   ... and {len(claims) - 10} more, all due by "
            f"{max(c['claim_by'] for c in claims)}")

    # --------------------------------------------------------------- sell it on
    picks = sellable(conn, 3, ORDER_QTY)
    if not picks:
        raise SystemExit("No SKU has both clean master data and free stock")
    cpo = call(client, "post", "/customer-pos", json={
        "customer": CUSTOMER,
        "lines": [{"sku": p["sku"], "qty": ORDER_QTY,
                   "landing_price": p["landing_price"], "mrp": p["mrp"]} for p in picks]})
    sale = call(client, "post", "/sale-orders", json={
        "cpo_no": cpo["cpo_no"],
        "lines": [{"sku": p["sku"], "qty": ORDER_QTY} for p in picks]})
    invoice = call(client, "post", f"/sale-orders/{sale['so_no']}/invoice")
    asn = call(client, "post", "/customer-asns", json={"invoice_no": invoice["invoice_no"]})
    grn = call(client, "post", "/customer-grns", json={
        "asn_no": asn["asn_no"],
        "lines": [{"sku": p["sku"],
                   "accepted_qty": ORDER_QTY - (SHORT_UNITS if i == 0 else 0)}
                  for i, p in enumerate(picks)]})
    payment = call(client, "post", "/payments", json={"cpo_no": cpo["cpo_no"]})

    say()
    say("3. Order to cash")
    say(f"   customer PO {cpo['cpo_no']} for {CUSTOMER}, {cpo['lines']} lines")
    say(f"   sale order {sale['so_no']} allocated: " +
        ", ".join(f"{l['sku']} {l['qty']:g} at Rs {l['price']:,.2f}"
                  for l in sale["lines"]))
    say(f"   invoice {invoice['invoice_no']} raised for Rs {invoice['invoice_total']:,.2f}, "
        f"pre-ASN checks {asn['checks']}, ASN {asn['asn_no']}")
    for claim in grn["claims"]:
        say(f"   customer claim {claim['claim_id']}  {claim['sku']}  "
            f"{claim['qty']:g} units short  Rs {claim['value']:,.2f}  "
            f"claim by {claim['claim_by']}")
    for gap in grn["data_gaps"]:
        say(f"   data gap: {gap}")
    say(f"   cash applied Rs {payment['cash_applied']:,.2f} "
        f"= invoiced Rs {payment['invoiced']:,.2f} "
        f"less claims Rs {payment['claims_deducted']:,.2f}")

    say()
    say("Day closed. Nothing here touches a real system, the data pack is invented.")
    return {
        "skus_below_target": plan["skus_below_target"],
        "pos_created": len(plan["pos_created"]),
        "vendors": plan["vendors"],
        "units_accepted": received,
        "vendor_claims": len(claims),
        "customer_claims": len(grn["claims"]),
        "invoice_total": invoice["invoice_total"],
        "cash_applied": payment["cash_applied"],
    }


def main_cli():
    parser = argparse.ArgumentParser(description="Run one simulated day end to end.")
    parser.add_argument("--data", default=DATA)
    parser.add_argument("--asof", default=AS_OF)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    run(args.data, args.asof, seed=args.seed)


if __name__ == "__main__":
    main_cli()
