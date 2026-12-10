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
    # FastAPI may use the connection from a worker thread
    conn = sqlite3.connect(path or get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn):
    conn.executescript(SCHEMA)
    conn.executescript(INDEXES)
    conn.commit()


def list_measures(conn):
    rows = conn.execute(
        "SELECT code, name, source, category, unit FROM measures ORDER BY category, code"
    ).fetchall()
    return [dict(row) for row in rows]


def measure_exists(conn, code):
    row = conn.execute("SELECT 1 FROM measures WHERE code = ?", (code,)).fetchone()
    return row is not None


def tract_values_for_measure(conn, measure, state=None, year=None, limit=100):
    sql = (
        "SELECT v.geoid, t.county_fips, v.value, v.year "
        "FROM tract_values v JOIN tracts t ON t.geoid = v.geoid "
        "WHERE v.measure_code = ?"
    )
    params = [measure]
    if state is not None:
        sql += " AND t.state = ?"
        params.append(state)
    if year is not None:
        sql += " AND v.year = ?"
        params.append(year)
    sql += " ORDER BY v.geoid LIMIT ?"
    params.append(limit)
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def get_tract(conn, geoid):
    row = conn.execute("SELECT geoid, state FROM tracts WHERE geoid = ?", (geoid,)).fetchone()
    if row is None:
        return None
    values = conn.execute(
        "SELECT measure_code, value FROM tract_values WHERE geoid = ? ORDER BY year",
        (geoid,),
    ).fetchall()
    # ordered by year, so a later year overwrites an earlier one
    return {
        "geoid": row["geoid"],
        "state": row["state"],
        "values": {v["measure_code"]: v["value"] for v in values},
    }


DATASET_COLUMNS = "id, filename, gcs_path, source, description, row_count, uploaded_at"


def insert_dataset(conn, filename, gcs_path, source, description, row_count, uploaded_at):
    cur = conn.execute(
        "INSERT INTO datasets (filename, gcs_path, source, description, row_count, uploaded_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (filename, gcs_path, source, description, row_count, uploaded_at),
    )
    conn.commit()
    return get_dataset(conn, cur.lastrowid)


def list_datasets(conn):
    rows = conn.execute(f"SELECT {DATASET_COLUMNS} FROM datasets ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def get_dataset(conn, dataset_id):
    row = conn.execute(
        f"SELECT {DATASET_COLUMNS} FROM datasets WHERE id = ?", (dataset_id,)
    ).fetchone()
    return dict(row) if row else None


def update_dataset(conn, dataset_id, changes):
    """changes: dict with any of 'source', 'description'."""
    allowed = {k: v for k, v in changes.items() if k in ("source", "description")}
    if allowed:
        sets = ", ".join(f"{k} = ?" for k in allowed)
        conn.execute(f"UPDATE datasets SET {sets} WHERE id = ?", [*allowed.values(), dataset_id])
        conn.commit()
    return get_dataset(conn, dataset_id)


def delete_dataset(conn, dataset_id):
    conn.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
    conn.commit()


def measures_by_category(conn):
    rows = conn.execute("SELECT code, category FROM measures").fetchall()
    return {row["code"]: row["category"] for row in rows}


def tract_matrix(conn, measures, state=None):
    """One row per tract with a value for each requested measure (missing ones omitted)."""
    placeholders = ", ".join("?" for _ in measures)
    sql = (
        "SELECT t.geoid, t.county_fips, t.population, v.measure_code, v.value "
        "FROM tracts t JOIN tract_values v ON v.geoid = t.geoid "
        f"WHERE v.measure_code IN ({placeholders})"
    )
    params = list(measures)
    if state is not None:
        sql += " AND t.state = ?"
        params.append(state)
    sql += " ORDER BY t.geoid, v.year"
    tracts = {}
    for row in conn.execute(sql, params):
        tract = tracts.setdefault(row["geoid"], {
            "geoid": row["geoid"],
            "county_fips": row["county_fips"],
            "population": row["population"],
            "values": {},
        })
        tract["values"][row["measure_code"]] = row["value"]
    return list(tracts.values())
