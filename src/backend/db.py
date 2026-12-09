"""SQLite connection and schema."""

import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracts (
    geoid TEXT PRIMARY KEY,
    county_fips TEXT NOT NULL,
    state TEXT NOT NULL,
    population INTEGER,
    urban_rural TEXT
);

CREATE TABLE IF NOT EXISTS measures (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('condition', 'outcome', 'control')),
    unit TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tract_values (
    geoid TEXT NOT NULL REFERENCES tracts (geoid),
    measure_code TEXT NOT NULL REFERENCES measures (code),
    year INTEGER NOT NULL,
    value REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    gcs_path TEXT NOT NULL,
    source TEXT,
    description TEXT,
    row_count INTEGER,
    uploaded_at TEXT NOT NULL
);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS idx_tract_values_measure_geoid
    ON tract_values (measure_code, geoid);
CREATE INDEX IF NOT EXISTS idx_tract_values_geoid ON tract_values (geoid);
CREATE INDEX IF NOT EXISTS idx_tracts_state ON tracts (state);
"""


def get_db_path():
    return os.getenv("DB_PATH", "data/health.db")


def connect(path=None):
    conn = sqlite3.connect(path or get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn):
    conn.executescript(SCHEMA)
    conn.executescript(INDEXES)
    conn.commit()
