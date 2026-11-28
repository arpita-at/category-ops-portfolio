"""Auto-replenishment service: P2P and O2C over one SQLite database.

Interactive API docs at http://127.0.0.1:8000/docs once the app is running.

    uvicorn app.main:app --reload     (from the 06-auto-replenishment folder)
"""
from fastapi import FastAPI

from . import db, o2c, p2p
from .deps import configure, get_conn

app = FastAPI(
    title="Category Ops: auto-replenishment",
    version="1.0.0",
    description="Procure to pay and order to cash on a made-up data pack. "
                "Master data rules come from project 2, the ASN checks from project 4.",
)
app.include_router(p2p.router)
app.include_router(o2c.router)


@app.on_event("startup")
def startup():
    configure(db.init())


@app.get("/health", tags=["meta"])
def health():
    conn = get_conn()
    return {
        "status": "ok",
        "skus": conn.execute("SELECT COUNT(*) AS c FROM skus").fetchone()["c"],
        "open_purchase_orders": conn.execute(
            "SELECT COUNT(*) AS c FROM purchase_orders WHERE status = 'open'").fetchone()["c"],
        "open_claims": conn.execute(
            "SELECT COUNT(*) AS c FROM claims WHERE status = 'open'").fetchone()["c"],
    }
