"""Shared dependencies: the database handle and the simulated clock."""
import datetime as dt

from . import db

_state = {"conn": None, "today": None}


def configure(conn, as_of=None):
    _state["conn"] = conn
    _state["today"] = as_of


def get_conn():
    if _state["conn"] is None:
        _state["conn"] = db.connect()
    return _state["conn"]


def today(conn=None):
    """The simulated date, so a run is reproducible. Falls back to the real date."""
    return _state["today"] or dt.date.today()
