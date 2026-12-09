import sqlite3

import pandas as pd
import pytest

from scripts import load_data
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


# --- loader (scripts/load_data.py) ---

@pytest.mark.parametrize("raw, expected", [
    ("13073 030308", "13073030308"),
    ("13121005501", "13121005501"),
    ("13121005501.0", "13121005501"),
    ("1312100550", None),
    ("abc", None),
])
def test_clean_tract(raw, expected):
    assert load_data.clean_tract(raw) == expected


def write_sample_files(tmp_path):
    places = pd.DataFrame({
        "StateAbbr": ["GA", "GA", "AL"],
        "CountyFIPS": ["13121", "13121", "01001"],
        "TractFIPS": ["13121001100", "13121001200", "01001020100"],
        "TotalPopulation": ["4,200", "3100", "1500"],
        **{col: ["20.5", "18.0", "15.0"] for col in load_data.PLACES_COLUMNS.values()},
    })
    places_path = tmp_path / "places.csv"
    places.to_csv(places_path, index=False)

    header = [load_data.MASTERCARD_TRACT_COLUMN] + list(load_data.MASTERCARD_COLUMNS.values())
    rows = [
        ["13121 001100"] + [80.0] * 8,
        ["13121001200"] + [70.0, None, 60.0, 50.0, 40.0, 5.0, 45.0, 85.0],
        ["13121980000"] + [1.0] * 8,
    ]
    mastercard = pd.DataFrame([["group"] * len(header), header] + rows)
    mastercard_path = tmp_path / "igs.xlsx"
    mastercard.to_excel(mastercard_path, sheet_name=load_data.MASTERCARD_SHEET,
                        index=False, header=False)
    return places_path, mastercard_path


def test_load_builds_database(tmp_path):
    places_path, mastercard_path = write_sample_files(tmp_path)
    conn = db.connect(tmp_path / "load.db")
    report = load_data.load(conn, "GA", places_path, mastercard_path)

    assert report["tracts"] == 2
    assert report["mastercard_not_in_places"] == ["13121980000"]
    assert report["match_rate"] == 0.5
    assert conn.execute("SELECT COUNT(*) FROM measures").fetchone()[0] == 17
    pop = conn.execute("SELECT population FROM tracts WHERE geoid = '13121001100'").fetchone()
    assert pop[0] == 4200
    years = {r[0] for r in conn.execute("SELECT DISTINCT year FROM tract_values")}
    assert years == {2023, 2024}
    conn.close()


def test_load_is_repeatable(tmp_path):
    places_path, mastercard_path = write_sample_files(tmp_path)
    conn = db.connect(tmp_path / "load.db")
    first = load_data.load(conn, "GA", places_path, mastercard_path)
    load_data.load(conn, "GA", places_path, mastercard_path)
    count = conn.execute("SELECT COUNT(*) FROM tract_values").fetchone()[0]
    assert count == first["values"]
    conn.close()


def test_mastercard_missing_column_stops(tmp_path):
    bad = pd.DataFrame([["group"], [load_data.MASTERCARD_TRACT_COLUMN], ["13121001100"]])
    path = tmp_path / "bad.xlsx"
    bad.to_excel(path, sheet_name=load_data.MASTERCARD_SHEET, index=False, header=False)
    with pytest.raises(SystemExit):
        load_data.read_mastercard(path)


# --- read endpoints ---

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_measures(client):
    response = client.get("/measures")
    assert response.status_code == 200
    codes = {m["code"] for m in response.json()}
    assert codes == {"insurance", "depression"}
    assert set(response.json()[0]) == {"code", "name", "source", "category", "unit"}


def test_tracts_for_measure(client):
    response = client.get("/tracts", params={"state": "GA", "measure": "depression"})
    assert response.status_code == 200
    body = response.json()
    assert body["measure"] == "depression"
    assert body["count"] == 3
    assert body["results"][0] == {
        "geoid": "13089020100", "county_fips": "13089", "value": 24.0, "year": 2023,
    }


def test_tracts_limit_and_year(client):
    response = client.get("/tracts", params={"measure": "depression", "limit": 1})
    assert response.json()["count"] == 1
    response = client.get("/tracts", params={"measure": "depression", "year": 2024})
    assert response.json()["count"] == 0


def test_tracts_state_is_case_insensitive(client):
    response = client.get("/tracts", params={"state": "ga", "measure": "insurance"})
    assert response.json()["count"] == 2


def test_tracts_other_state_is_empty(client):
    response = client.get("/tracts", params={"state": "AL", "measure": "insurance"})
    assert response.status_code == 200
    assert response.json() == {"measure": "insurance", "count": 0, "results": []}


def test_tracts_unknown_measure(client):
    response = client.get("/tracts", params={"measure": "nope"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Measure nope not found"}


@pytest.mark.parametrize("params", [
    {},
    {"measure": "depression", "limit": 0},
    {"measure": "depression", "limit": 5001},
    {"measure": "depression", "state": "Georgia"},
    {"measure": "depression", "year": "abc"},
])
def test_tracts_bad_input(client, params):
    assert client.get("/tracts", params=params).status_code == 422


def test_tract_profile(client):
    response = client.get("/tracts/13121001100")
    assert response.status_code == 200
    assert response.json() == {
        "geoid": "13121001100",
        "state": "GA",
        "values": {"insurance": 88.1, "depression": 21.4},
    }


def test_tract_profile_not_found(client):
    response = client.get("/tracts/13121999999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Tract 13121999999 not found"}


@pytest.mark.parametrize("geoid", ["1312100110", "1312100110A", "131210011000"])
def test_tract_profile_bad_geoid(client, geoid):
    assert client.get(f"/tracts/{geoid}").status_code == 422


def test_get_conn_opens_and_closes(tmp_path, monkeypatch):
    from src.backend import main

    monkeypatch.setenv("DB_PATH", str(tmp_path / "x.db"))
    gen = main.get_conn()
    conn = next(gen)
    assert conn.execute("SELECT 1").fetchone()[0] == 1
    with pytest.raises(StopIteration):
        next(gen)
