"""Procure to pay: SKU master, PO, confirmation, ASN, GRN, claim, vendor invoice."""
import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import db, rules
from .deps import get_conn, today

router = APIRouter(tags=["P2P"])

PRICE_TOLERANCE = 0.50
CLAIM_WORKING_DAYS = 7


# --------------------------------------------------------------------------- models
class SkuIn(BaseModel):
    sku: str
    brand: str
    category: str = ""
    title: str = ""
    ean: str = ""
    hsn: str = ""
    gst_rate: float | None = None
    mrp: float | None = None
    landing_price: float | None = None
    selling_price: float | None = None
    length_cm: float | None = None
    width_cm: float | None = None
    height_cm: float | None = None
    weight_g: float | None = None
    case_pack: int | None = None
    vendor: str = ""
    brand_owner: str = ""


class POLineIn(BaseModel):
    sku: str
    qty: float = Field(gt=0)


class POIn(BaseModel):
    vendor: str
    lines: list[POLineIn]
    po_date: str | None = None
    expiry_days: int = 30
    idempotency_key: str | None = None


class ConfirmLine(BaseModel):
    sku: str
    confirmed_qty: float = Field(ge=0)


class ConfirmIn(BaseModel):
    lines: list[ConfirmLine]


class AsnLineIn(BaseModel):
    sku: str
    qty: float = Field(gt=0)


class AsnIn(BaseModel):
    po_no: str
    lines: list[AsnLineIn]
    asn_date: str | None = None


class GrnLineIn(BaseModel):
    sku: str
    received_qty: float = Field(ge=0)
    accepted_qty: float = Field(ge=0)
    rejected_qty: float = Field(ge=0)


class GrnIn(BaseModel):
    po_no: str
    lines: list[GrnLineIn]
    grn_date: str | None = None


class VendorInvoiceLine(BaseModel):
    sku: str
    qty: float
    price: float


class VendorInvoiceIn(BaseModel):
    po_no: str
    invoice_no: str
    invoice_total: float
    lines: list[VendorInvoiceLine]


# ----------------------------------------------------------------------- endpoints
@router.post("/skus", status_code=201)
def create_sku(payload: SkuIn, conn=Depends(get_conn)):
    """Write a SKU only if it breaks none of the twelve master-data rules."""
    gaps = rules.check_sku(payload.model_dump(), conn)
    if gaps:
        raise HTTPException(422, detail={
            "error": "SKU rejected by master data rules",
            "violations": [{"rule": g["rule"], "rule_text": g["rule_text"],
                            "found": g["found"], "expected": g["expected"]}
                           for g in gaps],
        })
    data = payload.model_dump()
    cols = ("sku", "brand", "category", "title", "ean", "hsn", "gst_rate", "mrp",
            "landing_price", "selling_price", "length_cm", "width_cm", "height_cm",
            "weight_g", "case_pack", "vendor", "brand_owner")
    conn.execute(f"INSERT INTO skus VALUES ({','.join('?' * len(cols))})",
                 tuple(data[c] for c in cols))
    conn.commit()
    return {"sku": payload.sku, "status": "created"}


@router.post("/purchase-orders", status_code=201)
def create_po(payload: POIn, conn=Depends(get_conn)):
    """Raise a PO. Whole case packs only, and one PO per vendor per ISO week."""
    po_date = dt.date.fromisoformat(payload.po_date) if payload.po_date else today(conn)
    year, week, _ = po_date.isocalendar()
    key = payload.idempotency_key or f"{payload.vendor}|{year}-W{week:02d}"

    existing = conn.execute("SELECT po_no FROM purchase_orders WHERE idempotency_key = ?",
                            (key,)).fetchone()
    if existing:
        # A rerun is not an error, it just does not create a second PO.
        return {"po_no": existing["po_no"], "status": "exists", "created": False,
                "idempotency_key": key}

    if not payload.lines:
        raise HTTPException(422, detail={"error": "A purchase order needs at least one line"})

    prepared = []
    for line in payload.lines:
        sku = conn.execute("SELECT * FROM skus WHERE sku = ?", (line.sku,)).fetchone()
        if sku is None:
            raise HTTPException(422, detail={"error": f"Unknown SKU {line.sku}"})
        if sku["vendor"] != payload.vendor:
            raise HTTPException(422, detail={
                "error": f"{line.sku} belongs to vendor {sku['vendor']}, not {payload.vendor}"})
        case_pack = int(sku["case_pack"] or 0)
        if case_pack <= 0:
            raise HTTPException(422, detail={
                "error": f"{line.sku} has no case pack, so it cannot be ordered",
                "violations": [{"rule": "R12", "rule_text": rules.RULE_TEXT["R12"]}]})
        if line.qty % case_pack != 0:
            raise HTTPException(422, detail={
                "error": f"{line.sku} qty {line.qty:g} is not whole cases of {case_pack}",
                "expected": f"a multiple of {case_pack}"})
        prepared.append((line, sku))

    po_no = db.next_no(conn, "po", "PO")
    conn.execute("INSERT INTO purchase_orders "
                 "(po_no, vendor, po_date, expiry_date, status, idempotency_key) "
                 "VALUES (?,?,?,?,'open',?)",
                 (po_no, payload.vendor, po_date.isoformat(),
                  (po_date + dt.timedelta(days=payload.expiry_days)).isoformat(), key))
    conn.executemany(
        "INSERT INTO po_lines (po_no, sku, ean, qty, landing_price, mrp) VALUES (?,?,?,?,?,?)",
        [(po_no, line.sku, sku["ean"], line.qty, sku["landing_price"], sku["mrp"])
         for line, sku in prepared])
    conn.commit()
    return {"po_no": po_no, "status": "open", "created": True, "lines": len(prepared),
            "idempotency_key": key}


@router.post("/purchase-orders/{po_no}/confirm")
def confirm_po(po_no: str, payload: ConfirmIn, conn=Depends(get_conn)):
    """A vendor may confirm less than was ordered, never more."""
    if conn.execute("SELECT 1 FROM purchase_orders WHERE po_no = ?", (po_no,)).fetchone() is None:
        raise HTTPException(404, detail={"error": f"Unknown PO {po_no}"})
    for line in payload.lines:
        row = conn.execute("SELECT qty FROM po_lines WHERE po_no = ? AND sku = ?",
                           (po_no, line.sku)).fetchone()
        if row is None:
            raise HTTPException(422, detail={"error": f"{line.sku} is not on {po_no}"})
        if line.confirmed_qty > row["qty"]:
            raise HTTPException(422, detail={
                "error": f"{line.sku} confirmed {line.confirmed_qty:g} is above "
                         f"ordered {row['qty']:g}",
                "expected": f"{row['qty']:g} or less"})
    for line in payload.lines:
        conn.execute("UPDATE po_lines SET confirmed_qty = ? WHERE po_no = ? AND sku = ?",
                     (line.confirmed_qty, po_no, line.sku))
    conn.execute("UPDATE purchase_orders SET status = 'confirmed' WHERE po_no = ?", (po_no,))
    conn.commit()
    return {"po_no": po_no, "status": "confirmed", "lines": len(payload.lines)}


def _open_qty(conn, po_no, sku):
    row = conn.execute("SELECT qty, confirmed_qty FROM po_lines WHERE po_no = ? AND sku = ?",
                       (po_no, sku)).fetchone()
    if row is None:
        return None
    ordered = row["confirmed_qty"] if row["confirmed_qty"] is not None else row["qty"]
    shipped = conn.execute("SELECT COALESCE(SUM(qty), 0) AS q FROM asn_lines "
                           "WHERE po_no = ? AND sku = ?", (po_no, sku)).fetchone()["q"]
    return float(ordered) - float(shipped)


@router.post("/asns", status_code=201)
def create_asn(payload: AsnIn, conn=Depends(get_conn)):
    """An ASN may never declare more than the PO still has open."""
    if conn.execute("SELECT 1 FROM purchase_orders WHERE po_no = ?",
                    (payload.po_no,)).fetchone() is None:
        raise HTTPException(404, detail={"error": f"Unknown PO {payload.po_no}"})
    for line in payload.lines:
        open_qty = _open_qty(conn, payload.po_no, line.sku)
        if open_qty is None:
            raise HTTPException(422, detail={"error": f"{line.sku} is not on {payload.po_no}"})
        if line.qty > open_qty:
            raise HTTPException(422, detail={
                "error": f"{line.sku} ASN qty {line.qty:g} is above the PO open qty "
                         f"{open_qty:g}",
                "expected": f"{open_qty:g} or less"})

    asn_date = dt.date.fromisoformat(payload.asn_date) if payload.asn_date else today(conn)
    asn_no = db.next_no(conn, "asn", "ASN")
    conn.execute("INSERT INTO asns (asn_no, po_no, asn_date) VALUES (?,?,?)",
                 (asn_no, payload.po_no, asn_date.isoformat()))
    conn.executemany("INSERT INTO asn_lines (asn_no, po_no, sku, qty) VALUES (?,?,?,?)",
                     [(asn_no, payload.po_no, l.sku, l.qty) for l in payload.lines])
    conn.commit()
    return {"asn_no": asn_no, "po_no": payload.po_no, "lines": len(payload.lines)}


@router.post("/grns", status_code=201)
def create_grn(payload: GrnIn, conn=Depends(get_conn)):
    """Receipt. Only accepted units reach the ledger, and a short opens a claim."""
    po = conn.execute("SELECT * FROM purchase_orders WHERE po_no = ?",
                      (payload.po_no,)).fetchone()
    if po is None:
        raise HTTPException(404, detail={"error": f"Unknown PO {payload.po_no}"})
    for line in payload.lines:
        if round(line.accepted_qty + line.rejected_qty, 6) != round(line.received_qty, 6):
            raise HTTPException(422, detail={
                "error": f"{line.sku}: accepted {line.accepted_qty:g} plus rejected "
                         f"{line.rejected_qty:g} does not equal received "
                         f"{line.received_qty:g}",
                "expected": "accepted + rejected = received"})

    grn_date = dt.date.fromisoformat(payload.grn_date) if payload.grn_date else today(conn)
    claim_by = db.workday(grn_date, CLAIM_WORKING_DAYS)
    grn_no = db.next_no(conn, "grn", "GRN")
    conn.execute("INSERT INTO grns (grn_no, po_no, grn_date) VALUES (?,?,?)",
                 (grn_no, payload.po_no, grn_date.isoformat()))

    claims = []
    for line in payload.lines:
        conn.execute("INSERT INTO grn_lines "
                     "(grn_no, po_no, sku, received_qty, accepted_qty, rejected_qty) "
                     "VALUES (?,?,?,?,?,?)",
                     (grn_no, payload.po_no, line.sku, line.received_qty,
                      line.accepted_qty, line.rejected_qty))
        if line.accepted_qty:
            conn.execute("INSERT INTO stock_ledger (sku, qty_delta, reason, ref, ts) "
                         "VALUES (?,?,'grn',?,?)",
                         (line.sku, line.accepted_qty, grn_no, grn_date.isoformat()))

        # Short is measured against what the vendor declared on the ASN, which is
        # what they said they were shipping.
        declared = conn.execute(
            "SELECT COALESCE(SUM(al.qty), 0) AS q FROM asn_lines al "
            "WHERE al.po_no = ? AND al.sku = ?", (payload.po_no, line.sku)).fetchone()["q"]
        short = float(declared) - line.accepted_qty
        if short > 0:
            po_line = conn.execute("SELECT landing_price FROM po_lines "
                                   "WHERE po_no = ? AND sku = ?",
                                   (payload.po_no, line.sku)).fetchone()
            price = float(po_line["landing_price"]) if po_line else 0.0
            claim_id = db.next_no(conn, "claim", "CLM")
            conn.execute("INSERT INTO claims (claim_id, side, ref, sku, qty, value, "
                         "raised_on, claim_by, status) VALUES (?,'vendor',?,?,?,?,?,?,'open')",
                         (claim_id, payload.po_no, line.sku, short,
                          round(short * price, 2), grn_date.isoformat(),
                          claim_by.isoformat()))
            claims.append({"claim_id": claim_id, "sku": line.sku, "qty": short,
                           "value": round(short * price, 2),
                           "claim_by": claim_by.isoformat()})

    if all((_open_qty(conn, payload.po_no, l["sku"]) or 0) <= 0
           for l in [dict(r) for r in conn.execute(
               "SELECT sku FROM po_lines WHERE po_no = ?", (payload.po_no,))]):
        conn.execute("UPDATE purchase_orders SET status = 'closed' WHERE po_no = ?",
                     (payload.po_no,))
    conn.commit()
    return {"grn_no": grn_no, "po_no": payload.po_no,
            "accepted_to_stock": sum(l.accepted_qty for l in payload.lines),
            "claims": claims}


@router.post("/vendor-invoices", status_code=201)
def create_vendor_invoice(payload: VendorInvoiceIn, conn=Depends(get_conn)):
    """Three-way match: PO price, GRN accepted qty, invoice. A mismatch is held."""
    if conn.execute("SELECT 1 FROM purchase_orders WHERE po_no = ?",
                    (payload.po_no,)).fetchone() is None:
        raise HTTPException(404, detail={"error": f"Unknown PO {payload.po_no}"})

    reasons = []
    for line in payload.lines:
        po_line = conn.execute("SELECT landing_price FROM po_lines WHERE po_no = ? AND sku = ?",
                               (payload.po_no, line.sku)).fetchone()
        if po_line is None:
            reasons.append(f"{line.sku} is not on {payload.po_no}")
            continue
        if abs(line.price - float(po_line["landing_price"])) > PRICE_TOLERANCE:
            reasons.append(f"{line.sku} invoiced at {line.price:,.2f} against PO price "
                           f"{float(po_line['landing_price']):,.2f}")
        received = conn.execute("SELECT COALESCE(SUM(accepted_qty), 0) AS q FROM grn_lines "
                                "WHERE po_no = ? AND sku = ?",
                                (payload.po_no, line.sku)).fetchone()["q"]
        if line.qty > float(received):
            reasons.append(f"{line.sku} invoiced {line.qty:g} against {float(received):g} "
                           f"accepted at GRN")

    line_total = round(sum(l.qty * l.price for l in payload.lines), 2)
    if abs(line_total - payload.invoice_total) > 1.0:
        reasons.append(f"header {payload.invoice_total:,.2f} against line sum "
                       f"{line_total:,.2f}")

    status = "held" if reasons else "matched"
    conn.execute("INSERT INTO vendor_invoices (invoice_no, po_no, invoice_total, status, reason) "
                 "VALUES (?,?,?,?,?)",
                 (payload.invoice_no, payload.po_no, payload.invoice_total,
                  status, "; ".join(reasons) or None))
    conn.commit()
    return {"invoice_no": payload.invoice_no, "status": status, "reasons": reasons}


@router.get("/skus")
def list_skus(vendor: str | None = None, limit: int = Query(50, ge=1, le=1000),
              conn=Depends(get_conn)):
    """Read the master. Without this a caller can write a SKU but never look one up,
    so the Postman collection would have to hardcode SKU codes to test anything."""
    sql = "SELECT * FROM skus" + (" WHERE vendor = ?" if vendor else "")
    args = (vendor, limit) if vendor else (limit,)
    return [dict(r) for r in conn.execute(sql + " ORDER BY sku LIMIT ?", args)]


@router.get("/stock")
def get_stock(sku: str | None = None, conn=Depends(get_conn)):
    sql = ("SELECT sku, SUM(qty_delta) AS on_hand FROM stock_ledger "
           "{where} GROUP BY sku HAVING on_hand <> 0 ORDER BY sku")
    rows = conn.execute(sql.format(where="WHERE sku = ?" if sku else ""),
                        (sku,) if sku else ()).fetchall()
    return [{"sku": r["sku"], "on_hand": float(r["on_hand"]),
             "allocated": db.allocated(conn, r["sku"]),
             "free": db.free_stock(conn, r["sku"])} for r in rows]


@router.get("/claims")
def get_claims(side: str | None = None, status: str | None = None, conn=Depends(get_conn)):
    where, args = [], []
    if side:
        where.append("side = ?"); args.append(side)
    if status:
        where.append("status = ?"); args.append(status)
    sql = "SELECT * FROM claims" + (" WHERE " + " AND ".join(where) if where else "")
    return [dict(r) for r in conn.execute(sql + " ORDER BY claim_by", args)]


@router.get("/purchase-orders")
def list_pos(status: str | None = Query(None), conn=Depends(get_conn)):
    sql = "SELECT * FROM purchase_orders" + (" WHERE status = ?" if status else "")
    out = []
    for po in conn.execute(sql + " ORDER BY po_no", (status,) if status else ()):
        lines = conn.execute("SELECT sku, qty, confirmed_qty, landing_price FROM po_lines "
                             "WHERE po_no = ?", (po["po_no"],)).fetchall()
        out.append({**dict(po),
                    "lines": [{**dict(l), "open_qty": _open_qty(conn, po["po_no"], l["sku"])}
                              for l in lines]})
    return out
