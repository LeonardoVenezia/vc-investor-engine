"""SQLite storage for the investor engine.

One `firms` table keyed by (source, source_id); every source adapter upserts
into it. `last_seen_at` lets the maintenance engine detect records that stopped
appearing in their source (a fund that shut down or stopped filing).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS firms (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,            -- e.g. 'sec_era', 'sec_ria', 'openvc'
    source_id TEXT NOT NULL,         -- stable id inside the source, e.g. CRD#
    name TEXT NOT NULL,
    legal_name TEXT,
    kind TEXT,                       -- 'vc', 'pe', 'hedge', 'family_office', ...
    website TEXT,
    email TEXT,
    phone TEXT,
    city TEXT,
    region TEXT,                     -- state / province
    country TEXT,
    vc_funds INTEGER,
    pe_funds INTEGER,
    gross_assets_usd REAL,
    status TEXT,                     -- source-reported status, e.g. 'ACTIVE'
    last_filing_at TEXT,             -- ISO date from the source, if any
    first_seen_at TEXT NOT NULL,     -- ISO datetime, set by this engine
    last_seen_at TEXT NOT NULL,      -- ISO datetime, bumped on every sighting
    raw_json TEXT,                   -- full source record, for re-processing
    UNIQUE (source, source_id)
);

CREATE TABLE IF NOT EXISTS ingest_log (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    ran_at TEXT NOT NULL,
    rows_read INTEGER,
    rows_written INTEGER,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_firms_country ON firms (country);
CREATE INDEX IF NOT EXISTS idx_firms_kind ON firms (kind);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_firm(conn: sqlite3.Connection, firm: dict, now: str) -> None:
    """Insert or refresh a firm. Existing first_seen_at is preserved."""
    conn.execute(
        """
        INSERT INTO firms (
            source, source_id, name, legal_name, kind, website, email, phone,
            city, region, country, vc_funds, pe_funds, gross_assets_usd,
            status, last_filing_at, first_seen_at, last_seen_at, raw_json
        ) VALUES (
            :source, :source_id, :name, :legal_name, :kind, :website, :email,
            :phone, :city, :region, :country, :vc_funds, :pe_funds,
            :gross_assets_usd, :status, :last_filing_at, :now, :now, :raw_json
        )
        ON CONFLICT (source, source_id) DO UPDATE SET
            name = excluded.name,
            legal_name = excluded.legal_name,
            kind = excluded.kind,
            website = excluded.website,
            phone = excluded.phone,
            city = excluded.city,
            region = excluded.region,
            country = excluded.country,
            vc_funds = excluded.vc_funds,
            pe_funds = excluded.pe_funds,
            gross_assets_usd = excluded.gross_assets_usd,
            status = excluded.status,
            last_filing_at = excluded.last_filing_at,
            last_seen_at = excluded.last_seen_at,
            raw_json = excluded.raw_json
        """,
        {**firm, "now": now},
    )


def log_ingest(conn: sqlite3.Connection, source: str, ran_at: str,
               rows_read: int, rows_written: int, notes: str = "") -> None:
    conn.execute(
        "INSERT INTO ingest_log (source, ran_at, rows_read, rows_written, notes)"
        " VALUES (?, ?, ?, ?, ?)",
        (source, ran_at, rows_read, rows_written, notes),
    )
