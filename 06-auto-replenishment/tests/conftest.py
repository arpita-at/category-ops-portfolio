"""Fixtures: a fresh database per test, seeded from the data pack, on a fixed date.

Every test gets its own SQLite file in a temp folder, so nothing leaks between
tests and no test depends on the order it runs in.
"""
import datetime as dt
import os
import sys

import pytest
from fastapi.testclient import TestClient

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # 06-auto-replenishment
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import db, deps, main                   # noqa: E402
from jobs.run_day import sellable                # noqa: E402

DATA = os.path.join(os.path.dirname(ROOT), "data")
AS_OF = dt.date(2026, 11, 30)                     # a Monday, so working days are easy to read
ORDER_QTY = 12.0


@pytest.fixture
def as_of():
    return AS_OF


@pytest.fixture
def data_dir():
    return DATA


@pytest.fixture
def conn(tmp_path):
    """The live database the app will use, so a test can look at rows directly."""
    connection = db.init(path=str(tmp_path / "ops.db"), data_dir=DATA)
    yield connection
    connection.close()


@pytest.fixture
def client(conn):
    deps.configure(conn, AS_OF)
    # No context manager on purpose: the startup hook would swap in the real database.
    return TestClient(main.app)


@pytest.fixture
def picks(conn):
    """Three SKUs with free stock whose master data passes everything C1 to C8 read."""
    found = sellable(conn, 3, ORDER_QTY)
    assert len(found) == 3, "the data pack should hold three clean, in-stock SKUs"
    return [dict(row, qty=ORDER_QTY) for row in found]
