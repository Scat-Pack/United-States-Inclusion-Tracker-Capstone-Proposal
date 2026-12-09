import sqlite3

import pytest

from src.backend import db


def test_schema_creates_tables(db_conn):
    rows = db_conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    names = {row["name"] for row in rows}
    assert {"tracts", "measures", "tract_values", "datasets"} <= names


def test_schema_creates_indexes(db_conn):
    rows = db_conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'").fetchall()
    names = {row["name"] for row in rows}
    assert {
        "idx_tract_values_measure_geoid",
        "idx_tract_values_geoid",
        "idx_tracts_state",
    } <= names


def test_create_schema_is_repeatable(db_conn):
    db.create_schema(db_conn)
    count = db_conn.execute("SELECT COUNT(*) FROM tracts").fetchone()[0]
    assert count == 3


def test_tract_codes_stay_text(db_conn):
    row = db_conn.execute(
        "SELECT typeof(geoid) AS t, geoid FROM tracts WHERE geoid = '13089020100'"
    ).fetchone()
    assert row["t"] == "text"
    assert len(row["geoid"]) == 11


def test_tract_values_reject_unknown_tract(db_conn):
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            "INSERT INTO tract_values (geoid, measure_code, year, value) "
            "VALUES ('99999999999', 'depression', 2023, 1.0)"
        )


def test_measure_category_is_checked(db_conn):
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            "INSERT INTO measures (code, name, source, category, unit) "
            "VALUES ('x', 'X', 'test', 'other', 'percent')"
        )


def test_db_path_reads_env(monkeypatch):
    monkeypatch.setenv("DB_PATH", "custom.db")
    assert db.get_db_path() == "custom.db"
