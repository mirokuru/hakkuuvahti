"""Hälytysten tila SQLitessä (PLAN §1): sama kohde hälytetään vain kerran, ja työkalu kirjaa
itse, milloin se näki kohteen ensimmäisen kerran (julkaisu- ja hälytysviiveen mittaus, PLAN §11)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from . import config

DB = config.ROOT / "data" / "state.sqlite"
STATUSES = ("uusi", "tarkistettu", "ilmoitettu", "vaara_halytys")

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    area TEXT NOT NULL,
    level INTEGER NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'uusi',
    note TEXT,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS alerts_area ON alerts(area);
"""


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    return con


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def upsert(con: sqlite3.Connection, alert: dict) -> dict:
    """Uusi hälytys -> first_seen = nyt. Olemassa oleva -> päivitetään sisältö ja last_seen, tila säilyy.
    Palauttaa hälytyksen tilakenttineen."""
    ts = now()
    row = con.execute("SELECT first_seen, status, note FROM alerts WHERE id = ?", (alert["id"],)).fetchone()
    if row is None:
        first, status, note = ts, "uusi", None
        con.execute("INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?)",
                    (alert["id"], alert["alue"], alert["taso"], ts, ts, status, None,
                     json.dumps(alert, ensure_ascii=False)))
    else:
        first, status, note = row
        con.execute("UPDATE alerts SET level = ?, last_seen = ?, payload = ? WHERE id = ?",
                    (alert["taso"], ts, json.dumps(alert, ensure_ascii=False), alert["id"]))
    con.commit()
    return {**alert, "tyokalu_nki_ensin": first, "tila": status, "huomio": note}


def stored(con: sqlite3.Connection, alert_id: str) -> dict:
    """Tallennettu hälytys tilakenttineen sellaisenaan (ei päivitä last_seen-aikaa): viimeksi_voimassa = last_seen."""
    first, last, status, note, payload = con.execute(
        "SELECT first_seen, last_seen, status, note, payload FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    return {**json.loads(payload), "tyokalu_nki_ensin": first, "tila": status, "huomio": note,
            "viimeksi_voimassa": last[:10]}


def set_status(alert_id: str, status: str, note: str | None = None) -> None:
    if status not in STATUSES:
        raise ValueError(f"tila: {STATUSES}")
    con = connect()
    n = con.execute("UPDATE alerts SET status = ?, note = COALESCE(?, note) WHERE id = ?",
                    (status, note, alert_id)).rowcount
    con.commit()
    if not n:
        raise KeyError(alert_id)
