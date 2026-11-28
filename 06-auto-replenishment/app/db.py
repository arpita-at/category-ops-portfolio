"""SQLite schema and seeding for the auto-replenishment service.

One file, created from the CSV data pack on startup. Everything in it is made up.
"""
import csv
import datetime as dt
import os
import sqlite3

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(os.path.dirname(BASE), "data")
DB_PATH = os.path.join(BASE, "ops.db")

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE skus (
  sku TEXT PRIMARY KEY, brand TEXT, category TEXT, title TEXT, ean TEXT,
  hsn TEXT, gst_rate REAL, mrp REAL, landing_price REAL, selling_price REAL,
  length_cm REAL, width_cm REAL, height_cm REAL, weight_g REAL,
  case_pack INTEGER, vendor TEXT, brand_owner TEXT);

CREATE TABLE hsn_gst_map (hsn_prefix TEXT PRIMARY KEY, gst_rate REAL);

CREATE TABLE purchase_orders (
  po_no TEXT PRIMARY KEY, vendor TEXT NOT NULL, po_date TEXT NOT NULL,
  expiry_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
  idempotency_key TEXT NOT NULL UNIQUE);

CREATE TABLE po_lines (
  id INTEGER PRIMARY KEY, po_no TEXT NOT NULL REFERENCES purchase_orders(po_no),
  sku TEXT NOT NULL, ean TEXT, qty REAL NOT NULL, confirmed_qty REAL,
  landing_price REAL NOT NULL, mrp REAL NOT NULL);

CREATE TABLE asns (
  asn_no TEXT PRIMARY KEY, po_no TEXT NOT NULL REFERENCES purchase_orders(po_no),
  asn_date TEXT NOT NULL);
CREATE TABLE asn_lines (
  id INTEGER PRIMARY KEY, asn_no TEXT NOT NULL REFERENCES asns(asn_no),
  po_no TEXT NOT NULL, sku TEXT NOT NULL, qty REAL NOT NULL);

CREATE TABLE grns (
  grn_no TEXT PRIMARY KEY, po_no TEXT NOT NULL REFERENCES purchase_orders(po_no),
  grn_date TEXT NOT NULL);
CREATE TABLE grn_lines (
  id INTEGER PRIMARY KEY, grn_no TEXT NOT NULL REFERENCES grns(grn_no),
  po_no TEXT NOT NULL, sku TEXT NOT NULL,
  received_qty REAL NOT NULL, accepted_qty REAL NOT NULL, rejected_qty REAL NOT NULL);

-- Every stock movement is a ledger row. On-hand is the sum; nothing is overwritten.
CREATE TABLE stock_ledger (
  id INTEGER PRIMARY KEY, sku TEXT NOT NULL, qty_delta REAL NOT NULL,
  reason TEXT NOT NULL, ref TEXT, ts TEXT NOT NULL);

CREATE TABLE claims (
  claim_id TEXT PRIMARY KEY, side TEXT NOT NULL, ref TEXT NOT NULL, sku TEXT NOT NULL,
  qty REAL NOT NULL, value REAL NOT NULL, raised_on TEXT NOT NULL,
  claim_by TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open');

CREATE TABLE vendor_invoices (
  invoice_no TEXT PRIMARY KEY, po_no TEXT NOT NULL, invoice_total REAL NOT NULL,
  status TEXT NOT NULL, reason TEXT);

CREATE TABLE customer_pos (
  cpo_no TEXT PRIMARY KEY, customer TEXT NOT NULL, expiry_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open');
CREATE TABLE customer_po_lines (
  id INTEGER PRIMARY KEY, cpo_no TEXT NOT NULL REFERENCES customer_pos(cpo_no),
  sku TEXT NOT NULL, qty REAL NOT NULL, landing_price REAL NOT NULL, mrp REAL NOT NULL);

CREATE TABLE sale_orders (
  so_no TEXT PRIMARY KEY, cpo_no TEXT NOT NULL REFERENCES customer_pos(cpo_no),
  so_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'allocated');
CREATE TABLE so_lines (
  id INTEGER PRIMARY KEY, so_no TEXT NOT NULL REFERENCES sale_orders(so_no),
  sku TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL, allocated_qty REAL NOT NULL);

CREATE TABLE customer_invoices (
  invoice_no TEXT PRIMARY KEY, so_no TEXT NOT NULL REFERENCES sale_orders(so_no),
  cpo_no TEXT NOT NULL, invoice_date TEXT NOT NULL, invoice_total REAL NOT NULL);
CREATE TABLE customer_invoice_lines (
  id INTEGER PRIMARY KEY, invoice_no TEXT NOT NULL REFERENCES customer_invoices(invoice_no),
  sku TEXT NOT NULL, ean TEXT, qty REAL NOT NULL, price REAL NOT NULL);

CREATE TABLE customer_asns (
  asn_no TEXT PRIMARY KEY, invoice_no TEXT NOT NULL REFERENCES customer_invoices(invoice_no),
  cpo_no TEXT NOT NULL, asn_date TEXT NOT NULL);
CREATE TABLE customer_grns (
  grn_no TEXT PRIMARY KEY, asn_no TEXT NOT NULL REFERENCES customer_asns(asn_no),
  grn_date TEXT NOT NULL);
CREATE TABLE customer_grn_lines (
  id INTEGER PRIMARY KEY, grn_no TEXT NOT NULL REFERENCES customer_grns(grn_no),
  sku TEXT NOT NULL, invoiced_qty REAL NOT NULL, accepted_qty REAL NOT NULL);

CREATE TABLE payments (
  id INTEGER PRIMARY KEY, cpo_no TEXT NOT NULL, paid_on TEXT NOT NULL,
  cash_applied REAL NOT NULL);

CREATE TABLE data_gaps (
  id INTEGER PRIMARY KEY, raised_on TEXT NOT NULL, entity TEXT NOT NULL,
  rule TEXT NOT NULL, detail TEXT NOT NULL);

CREATE TABLE counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""

SKU_NUMERIC = ("gst_rate", "mrp", "landing_price", "selling_price", "length_cm",
               "width_cm", "height_cm", "weight_g", "case_pack")


def connect(path=None):
    # FastAPI runs these sync endpoints on a worker thread, which is not the thread
    # that opened the file, so one shared handle has to be allowed across threads.
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _read(name, folder=None):
    with open(os.path.join(folder or DATA, name), newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def init(path=None, data_dir=None, opening_stock=True):
    """Create a fresh database and seed it from the CSV data pack."""
    path = path or DB_PATH
    if os.path.exists(path):
        os.remove(path)
    conn = connect(path)
    conn.executescript(SCHEMA)

    cols = ("sku", "brand", "category", "title", "ean", "hsn", "gst_rate", "mrp",
            "landing_price", "selling_price", "length_cm", "width_cm", "height_cm",
            "weight_g", "case_pack", "vendor", "brand_owner")
    rows = []
    for r in _read("sku_master.csv", data_dir):
        rows.append(tuple(_num(r[c]) if c in SKU_NUMERIC else r[c] for c in cols))
    conn.executemany(f"INSERT INTO skus VALUES ({','.join('?' * len(cols))})", rows)

    conn.executemany("INSERT INTO hsn_gst_map VALUES (?,?)",
                     [(r["hsn_prefix"], _num(r["gst_rate"]))
                      for r in _read("hsn_gst_map.csv", data_dir)])

    if opening_stock:
        # Opening stock, summed across the two channels in the pack.
        today = dt.date.today().isoformat()
        held = {}
        for r in _read("stock_on_hand.csv", data_dir):
            held[r["sku"]] = held.get(r["sku"], 0.0) + (_num(r["on_hand"]) or 0.0)
        conn.executemany(
            "INSERT INTO stock_ledger (sku, qty_delta, reason, ref, ts) VALUES (?,?,?,?,?)",
            [(sku, qty, "opening", "seed", today) for sku, qty in held.items() if qty])

    conn.commit()
    return conn


def next_no(conn, name, prefix, width=5):
    """Sequential document numbers, so a rerun on a fresh database is reproducible."""
    row = conn.execute("SELECT value FROM counters WHERE name = ?", (name,)).fetchone()
    value = (row["value"] if row else 0) + 1
    conn.execute("INSERT INTO counters (name, value) VALUES (?,?) "
                 "ON CONFLICT(name) DO UPDATE SET value = excluded.value", (name, value))
    return f"{prefix}{value:0{width}d}"


def on_hand(conn, sku):
    row = conn.execute("SELECT COALESCE(SUM(qty_delta), 0) AS q FROM stock_ledger "
                       "WHERE sku = ?", (sku,)).fetchone()
    return float(row["q"])


def allocated(conn, sku):
    """Stock promised to sale orders that have not shipped yet."""
    row = conn.execute(
        "SELECT COALESCE(SUM(l.allocated_qty), 0) AS q FROM so_lines l "
        "JOIN sale_orders s ON s.so_no = l.so_no "
        "WHERE l.sku = ? AND s.status IN ('allocated', 'invoiced', 'shipped')",
        (sku,)).fetchone()
    return float(row["q"])


def free_stock(conn, sku):
    return on_hand(conn, sku) - allocated(conn, sku)


def workday(start, days):
    """Add working days, skipping Saturday and Sunday."""
    date = start
    while days > 0:
        date += dt.timedelta(days=1)
        if date.weekday() < 5:
            days -= 1
    return date
