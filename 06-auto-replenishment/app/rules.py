"""Bridge to the rule logic in projects 2 and 4.

Nothing is reimplemented here. `checker.py` and `pre_asn_check.py` are imported and
given live database rows instead of CSV rows, so a rule fixed in one place is fixed
everywhere.
"""
import importlib.util
import os
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, relative))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load("checker", "02-sku-master-checker/checker.py")
pre_asn = _load("pre_asn_check", "04-pre-asn-check/pre_asn_check.py")

RULE_TEXT = checker.RULE_TEXT
CHECKS = pre_asn.CHECKS


def _text(value):
    """One number as the rules expect to read it, because they parse CSV strings."""
    return "" if value is None else str(value)


def _as_text(row):
    """sqlite3.Row to the plain dict of strings the CSV-shaped rules expect."""
    return {k: ("" if row[k] is None else
                (f"{row[k]:g}" if isinstance(row[k], float) else str(row[k])))
            for k in row.keys()}


def sku_context(conn, exclude_sku=None):
    """Context for the twelve master-data rules, built from the live tables."""
    skus = [_as_text(r) for r in conn.execute("SELECT * FROM skus")]
    if exclude_sku:
        skus = [s for s in skus if s["sku"] != exclude_sku]
    hsn_map = {r["hsn_prefix"]: r["gst_rate"]
               for r in conn.execute("SELECT * FROM hsn_gst_map")}
    po_mrp = defaultdict(list)
    for r in conn.execute("SELECT l.sku, l.po_no, l.mrp FROM po_lines l "
                          "JOIN purchase_orders p ON p.po_no = l.po_no "
                          "WHERE p.status = 'open'"):
        po_mrp[r["sku"]].append((r["po_no"], float(r["mrp"])))
    return checker.build_context(skus=skus, hsn_map=hsn_map, po_mrp=po_mrp)


def check_sku(payload, conn):
    """Run R1 to R12 against one SKU before it is written. Returns gap dicts."""
    ctx = sku_context(conn, exclude_sku=payload.get("sku"))
    row = {k: ("" if v is None else str(v)) for k, v in payload.items()}
    # The candidate SKU has to be in the EAN index too, or R4 can never fire.
    ean = (row.get("ean") or "").strip()
    if ean:
        ctx["by_ean"][ean].append(row["sku"])
    return checker.check_sku(row, ctx)


def invoice_context(conn, cpo_no):
    """Context for C1 to C8, with the customer PO standing in for the buyer's PO."""
    po_lines = [{"po_no": r["cpo_no"], "sku": r["sku"], "ean": r["ean"],
                 "po_qty": _text(r["qty"]), "landing_price": _text(r["landing_price"]),
                 "mrp": _text(r["mrp"])}
                for r in conn.execute(
                    "SELECT l.*, s.ean FROM customer_po_lines l "
                    "LEFT JOIN skus s ON s.sku = l.sku WHERE l.cpo_no = ?", (cpo_no,))]
    asn_lines = [{"po_no": r["cpo_no"], "ean": r["ean"] or "",
                  "invoice_no": r["invoice_no"], "asn_qty": _text(r["qty"])}
                 for r in conn.execute(
                     "SELECT a.cpo_no, a.invoice_no, il.sku, il.ean, il.qty "
                     "FROM customer_asns a "
                     "JOIN customer_invoice_lines il ON il.invoice_no = a.invoice_no "
                     "WHERE a.cpo_no = ?", (cpo_no,))]
    master = {r["sku"]: _as_text(r) for r in conn.execute("SELECT * FROM skus")}
    hsn_map = {r["hsn_prefix"]: r["gst_rate"]
               for r in conn.execute("SELECT * FROM hsn_gst_map")}
    return pre_asn.build_context(po_lines=po_lines, master=master,
                                 hsn_map=hsn_map, asn_lines=asn_lines)


def check_customer_invoice(conn, invoice_no):
    """Run C1 to C8 against one outbound invoice before its ASN goes out."""
    head = conn.execute("SELECT * FROM customer_invoices WHERE invoice_no = ?",
                        (invoice_no,)).fetchone()
    lines = conn.execute("SELECT * FROM customer_invoice_lines WHERE invoice_no = ?",
                         (invoice_no,)).fetchall()
    ctx = invoice_context(conn, head["cpo_no"])
    header = {"invoice_no": head["invoice_no"], "po_no": head["cpo_no"],
              "invoice_total": _text(head["invoice_total"])}
    rows = [{"invoice_no": r["invoice_no"], "sku": r["sku"], "ean": r["ean"] or "",
             "inv_qty": _text(r["qty"]), "inv_price": _text(r["price"])} for r in lines]
    return pre_asn.check_invoice(header, rows, ctx)
