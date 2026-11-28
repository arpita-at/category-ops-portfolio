"""Order to cash: customer PO, sale order, invoice, ASN, GRN, claim, payment."""
import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import db, rules
from .deps import get_conn, today

router = APIRouter(tags=["O2C"])

CLAIM_WORKING_DAYS = 7


class CustomerPOLine(BaseModel):
    sku: str
    qty: float = Field(gt=0)
    landing_price: float = Field(gt=0)
    mrp: float = Field(gt=0)


class CustomerPOIn(BaseModel):
    customer: str
    lines: list[CustomerPOLine]
    expiry_date: str | None = None
    expiry_days: int = 30


class SaleOrderLine(BaseModel):
    sku: str
    qty: float = Field(gt=0)


class SaleOrderIn(BaseModel):
    cpo_no: str
    lines: list[SaleOrderLine]
    so_date: str | None = None


class CustomerAsnIn(BaseModel):
    invoice_no: str
    asn_date: str | None = None


class CustomerGrnLine(BaseModel):
    sku: str
    accepted_qty: float = Field(ge=0)


class CustomerGrnIn(BaseModel):
    asn_no: str
    lines: list[CustomerGrnLine]
    grn_date: str | None = None


class PaymentIn(BaseModel):
    cpo_no: str
    paid_on: str | None = None


@router.post("/customer-pos", status_code=201)
def create_customer_po(payload: CustomerPOIn, conn=Depends(get_conn)):
    """The buyer's PO. Its landing price is the only price the invoice may carry."""
    for line in payload.lines:
        if conn.execute("SELECT 1 FROM skus WHERE sku = ?", (line.sku,)).fetchone() is None:
            raise HTTPException(422, detail={"error": f"Unknown SKU {line.sku}"})
        if line.landing_price > line.mrp:
            raise HTTPException(422, detail={
                "error": f"{line.sku} landing price {line.landing_price:g} is above MRP "
                         f"{line.mrp:g}",
                "violations": [{"rule": "R8", "rule_text": rules.RULE_TEXT["R8"]}]})

    cpo_date = today(conn)
    expiry = (dt.date.fromisoformat(payload.expiry_date) if payload.expiry_date
              else cpo_date + dt.timedelta(days=payload.expiry_days))
    cpo_no = db.next_no(conn, "cpo", "CPO")
    conn.execute("INSERT INTO customer_pos (cpo_no, customer, expiry_date, status) "
                 "VALUES (?,?,?,'open')", (cpo_no, payload.customer, expiry.isoformat()))
    conn.executemany("INSERT INTO customer_po_lines (cpo_no, sku, qty, landing_price, mrp) "
                     "VALUES (?,?,?,?,?)",
                     [(cpo_no, l.sku, l.qty, l.landing_price, l.mrp) for l in payload.lines])
    conn.commit()
    return {"cpo_no": cpo_no, "expiry_date": expiry.isoformat(), "lines": len(payload.lines)}


@router.post("/sale-orders", status_code=201)
def create_sale_order(payload: SaleOrderIn, conn=Depends(get_conn)):
    """Price comes from the customer PO. Allocation never takes free stock below zero."""
    cpo = conn.execute("SELECT * FROM customer_pos WHERE cpo_no = ?",
                       (payload.cpo_no,)).fetchone()
    if cpo is None:
        raise HTTPException(404, detail={"error": f"Unknown customer PO {payload.cpo_no}"})

    prepared = []
    for line in payload.lines:
        cpo_line = conn.execute("SELECT * FROM customer_po_lines WHERE cpo_no = ? AND sku = ?",
                                (payload.cpo_no, line.sku)).fetchone()
        if cpo_line is None:
            raise HTTPException(422, detail={
                "error": f"{line.sku} is not on customer PO {payload.cpo_no}"})
        ordered_before = conn.execute(
            "SELECT COALESCE(SUM(l.qty), 0) AS q FROM so_lines l JOIN sale_orders s "
            "ON s.so_no = l.so_no WHERE s.cpo_no = ? AND l.sku = ?",
            (payload.cpo_no, line.sku)).fetchone()["q"]
        if line.qty + float(ordered_before) > float(cpo_line["qty"]):
            raise HTTPException(422, detail={
                "error": f"{line.sku} would take the customer PO to "
                         f"{line.qty + float(ordered_before):g} against ordered "
                         f"{float(cpo_line['qty']):g}"})
        free = db.free_stock(conn, line.sku)
        if line.qty > free:
            raise HTTPException(422, detail={
                "error": f"{line.sku} needs {line.qty:g} but only {free:g} is free",
                "expected": f"{free:g} or less",
                "free_stock": free})
        prepared.append((line, float(cpo_line["landing_price"])))

    so_date = dt.date.fromisoformat(payload.so_date) if payload.so_date else today(conn)
    so_no = db.next_no(conn, "so", "SO")
    conn.execute("INSERT INTO sale_orders (so_no, cpo_no, so_date, status) "
                 "VALUES (?,?,?,'allocated')", (so_no, payload.cpo_no, so_date.isoformat()))
    conn.executemany("INSERT INTO so_lines (so_no, sku, qty, price, allocated_qty) "
                     "VALUES (?,?,?,?,?)",
                     [(so_no, l.sku, l.qty, price, l.qty) for l, price in prepared])
    conn.commit()
    return {"so_no": so_no, "cpo_no": payload.cpo_no, "status": "allocated",
            "lines": [{"sku": l.sku, "qty": l.qty, "price": price} for l, price in prepared]}


@router.post("/sale-orders/{so_no}/invoice", status_code=201)
def invoice_sale_order(so_no: str, conn=Depends(get_conn)):
    """Invoice exactly what was allocated, never more."""
    so = conn.execute("SELECT * FROM sale_orders WHERE so_no = ?", (so_no,)).fetchone()
    if so is None:
        raise HTTPException(404, detail={"error": f"Unknown sale order {so_no}"})
    if so["status"] != "allocated":
        raise HTTPException(409, detail={"error": f"{so_no} is already {so['status']}"})

    lines = conn.execute("SELECT * FROM so_lines WHERE so_no = ?", (so_no,)).fetchall()
    invoice_no = db.next_no(conn, "cinv", "CINV")
    invoice_date = today(conn)
    total = round(sum(float(l["allocated_qty"]) * float(l["price"]) for l in lines), 2)

    conn.execute("INSERT INTO customer_invoices "
                 "(invoice_no, so_no, cpo_no, invoice_date, invoice_total) VALUES (?,?,?,?,?)",
                 (invoice_no, so_no, so["cpo_no"], invoice_date.isoformat(), total))
    for line in lines:
        sku = conn.execute("SELECT ean FROM skus WHERE sku = ?", (line["sku"],)).fetchone()
        conn.execute("INSERT INTO customer_invoice_lines "
                     "(invoice_no, sku, ean, qty, price) VALUES (?,?,?,?,?)",
                     (invoice_no, line["sku"], sku["ean"] if sku else "",
                      line["allocated_qty"], line["price"]))
    conn.execute("UPDATE sale_orders SET status = 'invoiced' WHERE so_no = ?", (so_no,))
    conn.commit()
    return {"invoice_no": invoice_no, "so_no": so_no, "invoice_total": total,
            "lines": len(lines)}


@router.post("/customer-asns", status_code=201)
def create_customer_asn(payload: CustomerAsnIn, conn=Depends(get_conn)):
    """Run checks C1 to C8 before the ASN leaves. A failure is refused with the fix."""
    invoice = conn.execute("SELECT * FROM customer_invoices WHERE invoice_no = ?",
                           (payload.invoice_no,)).fetchone()
    if invoice is None:
        raise HTTPException(404, detail={"error": f"Unknown invoice {payload.invoice_no}"})

    failures = rules.check_customer_invoice(conn, payload.invoice_no)
    if failures:
        raise HTTPException(422, detail={
            "error": "ASN refused, the invoice does not match the customer PO",
            "failed_checks": [{"check": f["check"], "check_text": f["check_text"],
                               "sku": f["sku"], "invoice_value": f["invoice_value"],
                               "expected_value": f["expected_value"],
                               "suggested_fix": f["suggested_fix"]} for f in failures],
        })

    asn_date = dt.date.fromisoformat(payload.asn_date) if payload.asn_date else today(conn)
    asn_no = db.next_no(conn, "casn", "CASN")
    conn.execute("INSERT INTO customer_asns (asn_no, invoice_no, cpo_no, asn_date) "
                 "VALUES (?,?,?,?)",
                 (asn_no, payload.invoice_no, invoice["cpo_no"], asn_date.isoformat()))
    conn.execute("UPDATE sale_orders SET status = 'shipped' WHERE so_no = ?",
                 (invoice["so_no"],))
    conn.commit()
    return {"asn_no": asn_no, "invoice_no": payload.invoice_no, "checks": "PASS"}


@router.post("/customer-grns", status_code=201)
def create_customer_grn(payload: CustomerGrnIn, conn=Depends(get_conn)):
    """The buyer's receipt. A short opens a customer claim, excess is a data gap."""
    asn = conn.execute("SELECT * FROM customer_asns WHERE asn_no = ?",
                       (payload.asn_no,)).fetchone()
    if asn is None:
        raise HTTPException(404, detail={"error": f"Unknown customer ASN {payload.asn_no}"})

    grn_date = dt.date.fromisoformat(payload.grn_date) if payload.grn_date else today(conn)
    claim_by = db.workday(grn_date, CLAIM_WORKING_DAYS)
    grn_no = db.next_no(conn, "cgrn", "CGRN")
    conn.execute("INSERT INTO customer_grns (grn_no, asn_no, grn_date) VALUES (?,?,?)",
                 (grn_no, payload.asn_no, grn_date.isoformat()))

    claims, gaps = [], []
    for line in payload.lines:
        inv_line = conn.execute("SELECT * FROM customer_invoice_lines "
                                "WHERE invoice_no = ? AND sku = ?",
                                (asn["invoice_no"], line.sku)).fetchone()
        if inv_line is None:
            raise HTTPException(422, detail={
                "error": f"{line.sku} is not on invoice {asn['invoice_no']}"})
        invoiced = float(inv_line["qty"])
        price = float(inv_line["price"])
        conn.execute("INSERT INTO customer_grn_lines "
                     "(grn_no, sku, invoiced_qty, accepted_qty) VALUES (?,?,?,?)",
                     (grn_no, line.sku, invoiced, line.accepted_qty))

        # Shipped units leave the ledger whatever the buyer accepts; a short is a
        # claim against us, not stock that came back.
        conn.execute("INSERT INTO stock_ledger (sku, qty_delta, reason, ref, ts) "
                     "VALUES (?,?,'customer_grn',?,?)",
                     (line.sku, -invoiced, grn_no, grn_date.isoformat()))

        short = invoiced - line.accepted_qty
        if short > 0:
            claim_id = db.next_no(conn, "claim", "CLM")
            conn.execute("INSERT INTO claims (claim_id, side, ref, sku, qty, value, "
                         "raised_on, claim_by, status) "
                         "VALUES (?,'customer',?,?,?,?,?,?,'accepted')",
                         (claim_id, asn["cpo_no"], line.sku, short,
                          round(short * price, 2), grn_date.isoformat(),
                          claim_by.isoformat()))
            claims.append({"claim_id": claim_id, "sku": line.sku, "qty": short,
                           "value": round(short * price, 2),
                           "claim_by": claim_by.isoformat()})
        elif short < 0:
            detail = (f"{line.sku} accepted {line.accepted_qty:g} against invoiced "
                      f"{invoiced:g}, which means a missing record")
            conn.execute("INSERT INTO data_gaps (raised_on, entity, rule, detail) "
                         "VALUES (?,?,?,?)", (grn_date.isoformat(), grn_no, "EXCESS", detail))
            gaps.append(detail)

    conn.commit()
    return {"grn_no": grn_no, "asn_no": payload.asn_no, "claims": claims, "data_gaps": gaps}


@router.post("/payments", status_code=201)
def create_payment(payload: PaymentIn, conn=Depends(get_conn)):
    """Cash applied is the invoiced value less the claims the buyer has accepted."""
    cpo = conn.execute("SELECT * FROM customer_pos WHERE cpo_no = ?",
                       (payload.cpo_no,)).fetchone()
    if cpo is None:
        raise HTTPException(404, detail={"error": f"Unknown customer PO {payload.cpo_no}"})

    invoiced = conn.execute("SELECT COALESCE(SUM(invoice_total), 0) AS v "
                            "FROM customer_invoices WHERE cpo_no = ?",
                            (payload.cpo_no,)).fetchone()["v"]
    deducted = conn.execute("SELECT COALESCE(SUM(value), 0) AS v FROM claims "
                            "WHERE side = 'customer' AND ref = ? AND status = 'accepted'",
                            (payload.cpo_no,)).fetchone()["v"]
    cash = round(float(invoiced) - float(deducted), 2)
    paid_on = dt.date.fromisoformat(payload.paid_on) if payload.paid_on else today(conn)

    conn.execute("INSERT INTO payments (cpo_no, paid_on, cash_applied) VALUES (?,?,?)",
                 (payload.cpo_no, paid_on.isoformat(), cash))
    conn.execute("UPDATE customer_pos SET status = 'closed' WHERE cpo_no = ?",
                 (payload.cpo_no,))
    conn.commit()
    return {"cpo_no": payload.cpo_no, "invoiced": round(float(invoiced), 2),
            "claims_deducted": round(float(deducted), 2), "cash_applied": cash}


@router.get("/customer-pos")
def list_customer_pos(status: str | None = None, conn=Depends(get_conn)):
    sql = "SELECT * FROM customer_pos" + (" WHERE status = ?" if status else "")
    return [dict(r) for r in conn.execute(sql + " ORDER BY cpo_no", (status,) if status else ())]


@router.get("/data-gaps")
def list_data_gaps(conn=Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM data_gaps ORDER BY id")]
