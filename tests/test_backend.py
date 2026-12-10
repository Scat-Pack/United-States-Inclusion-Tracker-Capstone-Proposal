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


# --- /datasets CRUD ---

CSV_BYTES = b"tractfips,value\n13121001100,1.5\n13121001200,2.5\n"


def upload(client, name="places.csv", data=CSV_BYTES, source="cdc_places", description="GA"):
    return client.post(
        "/datasets",
        files={"file": (name, data)},
        data={"source": source, "description": description},
    )


def test_upload_csv(client, fake_storage):
    response = upload(client)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["filename"] == "places.csv"
    assert body["source"] == "cdc_places"
    assert body["row_count"] == 2
    assert body["uploaded_at"].endswith("Z")
    [(path, (data, content_type))] = fake_storage.files.items()
    assert path.startswith("datasets/") and path.endswith("/places.csv")
    assert data == CSV_BYTES
    assert content_type == "text/csv"


def test_upload_xlsx_counts_largest_sheet(client, tmp_path):
    path = tmp_path / "igs.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame({"a": [1]}).to_excel(writer, sheet_name="Readme", index=False)
        pd.DataFrame({"a": [1, 2, 3]}).to_excel(writer, sheet_name="Data", index=False)
    response = upload(client, name="igs.xlsx", data=path.read_bytes(), source="mastercard")
    assert response.status_code == 201
    assert response.json()["row_count"] == 3


def test_upload_rejects_other_file_types(client, fake_storage):
    response = upload(client, name="notes.txt", data=b"hello")
    assert response.status_code == 422
    assert fake_storage.files == {}


def test_upload_rejects_unreadable_file(client):
    response = upload(client, name="broken.xlsx", data=b"not a spreadsheet")
    assert response.status_code == 422
    assert response.json() == {"detail": "Could not read broken.xlsx"}


def test_upload_too_large(client, monkeypatch, fake_storage):
    monkeypatch.setenv("MAX_UPLOAD_MB", "0")
    response = upload(client)
    assert response.status_code == 413
    assert fake_storage.files == {}


def test_upload_requires_source(client):
    response = client.post("/datasets", files={"file": ("a.csv", CSV_BYTES)})
    assert response.status_code == 422


def test_upload_cleans_file_name(client, fake_storage):
    response = upload(client, name="my data (1).csv")
    assert response.json()["filename"] == "my data (1).csv"
    [path] = fake_storage.files
    assert path.endswith("/my_data__1_.csv")


def test_list_datasets(client):
    assert client.get("/datasets").json() == []
    upload(client)
    upload(client, name="second.csv")
    body = client.get("/datasets").json()
    assert [d["filename"] for d in body] == ["places.csv", "second.csv"]


def test_get_dataset_has_signed_url(client):
    upload(client)
    response = client.get("/datasets/1")
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "places.csv"
    assert body["download_url"].startswith("https://storage.googleapis.com/")
    assert "X-Goog-Expires=900" in body["download_url"]


def test_get_dataset_not_found(client):
    response = client.get("/datasets/99")
    assert response.status_code == 404
    assert response.json() == {"detail": "Dataset 99 not found"}


def test_update_dataset(client):
    upload(client)
    response = client.put("/datasets/1", json={"description": "Georgia PLACES 2025"})
    assert response.status_code == 200
    assert response.json()["description"] == "Georgia PLACES 2025"
    assert response.json()["source"] == "cdc_places"


def test_update_dataset_needs_a_field(client):
    upload(client)
    assert client.put("/datasets/1", json={}).status_code == 422


def test_update_dataset_not_found(client):
    assert client.put("/datasets/5", json={"source": "x"}).status_code == 404


def test_delete_dataset(client, fake_storage):
    upload(client)
    response = client.delete("/datasets/1")
    assert response.status_code == 204
    assert fake_storage.files == {}
    assert client.get("/datasets/1").status_code == 404


def test_delete_dataset_not_found(client):
    assert client.delete("/datasets/7").status_code == 404


def test_storage_not_configured(monkeypatch):
    from src.backend import main

    monkeypatch.delenv("GCS_BUCKET", raising=False)
    with pytest.raises(main.HTTPException) as error:
        main.get_storage()
    assert error.value.status_code == 503


def test_storage_uses_bucket_from_env(monkeypatch):
    from src.backend import main

    monkeypatch.setenv("GCS_BUCKET", "test-bucket")
    monkeypatch.setattr(main, "GCSStorage", lambda name: ("storage for", name))
    main._storage.cache_clear()
    assert main.get_storage() == ("storage for", "test-bucket")
    main._storage.cache_clear()


# --- storage.py with a stand-in Google client ---

class StubBlob:
    def __init__(self, bucket, path):
        self.bucket, self.path = bucket, path

    def upload_from_string(self, data, content_type):
        self.bucket.files[self.path] = data

    def exists(self):
        return self.path in self.bucket.files

    def delete(self):
        del self.bucket.files[self.path]

    def generate_signed_url(self, version, expiration, method):
        return f"signed:{self.path}:{version}:{int(expiration.total_seconds())}:{method}"


class StubBucket:
    def __init__(self):
        self.files = {}

    def blob(self, path):
        return StubBlob(self, path)


class StubClient:
    def __init__(self):
        self.buckets = {}

    def bucket(self, name):
        return self.buckets.setdefault(name, StubBucket())


def test_gcs_storage_operations():
    from src.backend.storage import GCSStorage

    client = StubClient()
    storage = GCSStorage("raw", client=client)
    storage.upload("a/b.csv", b"x", "text/csv")
    assert client.buckets["raw"].files == {"a/b.csv": b"x"}
    assert storage.signed_url("a/b.csv") == "signed:a/b.csv:v4:900:GET"
    storage.delete("a/b.csv")
    storage.delete("a/b.csv")  # deleting a missing file is not an error
    assert client.buckets["raw"].files == {}


def test_gcs_storage_builds_real_client(monkeypatch):
    from google.cloud import storage as gcs

    from src.backend.storage import GCSStorage

    monkeypatch.setattr(gcs, "Client", StubClient)
    assert isinstance(GCSStorage("raw").bucket, StubBucket)


# --- analysis endpoints: /tract-values, /correlations, /priority ---

@pytest.fixture
def analysis_client(tmp_path):
    """12 GA tracts where lower insurance goes with higher depression."""
    from fastapi.testclient import TestClient

    from src.backend.main import app, get_conn

    conn = db.connect(tmp_path / "analysis.db")
    db.create_schema(conn)
    conn.executemany(
        "INSERT INTO measures (code, name, source, category, unit) VALUES (?, ?, ?, ?, ?)",
        [
            ("insurance", "Health Insurance Coverage", "mastercard", "condition", "percent"),
            ("depression", "Depression among adults", "cdc_places", "outcome", "percent"),
            ("income_growth", "Personal Income Growth", "mastercard", "control", "percent"),
            ("gini", "Gini Coefficient", "mastercard", "control", "index"),
            ("female_above_poverty", "Female Above Poverty", "mastercard", "control",
             "percent"),
        ],
    )
    tracts, values = [], []
    for i in range(12):
        geoid = f"131210{i:05d}"
        tracts.append((geoid, "13121", "GA", 1000 + 100 * i))
        values += [
            (geoid, "insurance", 2024, 70.0 + 2 * i),
            (geoid, "depression", 2023, 30.0 - i + (i % 3) * 0.5),
            (geoid, "income_growth", 2024, 10.0 + (i % 4)),
            (geoid, "gini", 2024, 40.0 + (i % 5)),
            (geoid, "female_above_poverty", 2024, 80.0 + (i % 2)),
        ]
    tracts.append(("01001020100", "01001", "AL", 500))
    values.append(("01001020100", "insurance", 2024, 90.0))
    conn.executemany("INSERT INTO tracts (geoid, county_fips, state, population) "
                     "VALUES (?, ?, ?, ?)", tracts)
    conn.executemany("INSERT INTO tract_values (geoid, measure_code, year, value) "
                     "VALUES (?, ?, ?, ?)", values)
    conn.commit()
    app.dependency_overrides[get_conn] = lambda: conn
    yield TestClient(app)
    app.dependency_overrides.clear()
    conn.close()


def test_tract_values_all_measures(analysis_client):
    body = analysis_client.get("/tract-values", params={"state": "GA"}).json()
    assert body["count"] == 12
    assert body["measures"] == sorted(
        ["insurance", "depression", "income_growth", "gini", "female_above_poverty"])
    first = body["results"][0]
    assert first["geoid"] == "13121000000"
    assert first["population"] == 1000
    assert first["values"]["insurance"] == 70.0


def test_tract_values_selected_measures(analysis_client):
    body = analysis_client.get(
        "/tract-values", params={"measures": "insurance, depression"}).json()
    assert body["measures"] == ["insurance", "depression"]
    assert body["count"] == 13  # no state filter: includes the AL tract
    assert set(body["results"][0]["values"]) <= {"insurance", "depression"}


def test_tract_values_unknown_measure(analysis_client):
    response = analysis_client.get("/tract-values", params={"measures": "insurance,nope"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Measure nope not found"}


def test_tract_values_bad_state(analysis_client):
    assert analysis_client.get("/tract-values", params={"state": "Georgia"}).status_code == 422


def test_correlations_matrix(analysis_client):
    body = analysis_client.get("/correlations", params={"state": "ga"}).json()
    assert body["state"] == "GA"
    assert body["controls"] == ["income_growth", "gini", "female_above_poverty"]
    assert body["count"] == 1
    result = body["results"][0]
    assert (result["condition"], result["outcome"], result["n"]) == ("insurance", "depression", 12)
    assert result["r"] < -0.9
    assert result["r_controlled"] < -0.9
    assert result["r_weighted"] < -0.9


def test_correlations_filtered(analysis_client):
    body = analysis_client.get(
        "/correlations", params={"condition": "insurance", "outcome": "depression"}).json()
    assert body["count"] == 1


@pytest.mark.parametrize("params, status", [
    ({"condition": "depression"}, 422),
    ({"outcome": "insurance"}, 422),
    ({"condition": "nope"}, 404),
])
def test_correlations_bad_measure(analysis_client, params, status):
    assert analysis_client.get("/correlations", params=params).status_code == status


def test_correlations_empty_state(analysis_client):
    body = analysis_client.get("/correlations", params={"state": "TX"}).json()
    assert body["count"] == 0


def test_priority(analysis_client):
    body = analysis_client.get("/priority", params={
        "condition": "insurance", "outcome": "depression", "state": "GA", "share": 0.25,
    }).json()
    assert body["share"] == 0.25
    geoids = [r["geoid"] for r in body["results"]]
    assert geoids == ["13121000000", "13121000001", "13121000002"]  # 3 of 12 = 25%
    top = body["results"][0]
    assert top["condition_value"] == 70.0
    assert top["condition_percentile"] <= 0.25
    assert top["outcome_percentile"] >= 0.75
    assert top["need_score"] >= body["results"][1]["need_score"]


def test_priority_limit_and_empty(analysis_client):
    body = analysis_client.get("/priority", params={
        "condition": "insurance", "outcome": "depression", "share": 0.5, "limit": 1}).json()
    assert body["count"] == 1
    body = analysis_client.get("/priority", params={
        "condition": "insurance", "outcome": "depression", "state": "TX"}).json()
    assert body["count"] == 0


@pytest.mark.parametrize("params", [
    {"condition": "insurance"},
    {"condition": "insurance", "outcome": "depression", "share": 0},
    {"condition": "insurance", "outcome": "depression", "share": 0.9},
    {"condition": "depression", "outcome": "depression"},
])
def test_priority_bad_input(analysis_client, params):
    assert analysis_client.get("/priority", params=params).status_code == 422


def test_pearson_and_correlation_edge_cases():
    import numpy as np

    from src.backend import analysis

    assert analysis.pearson(np.array([1.0, 1.0, 1.0]), np.array([1.0, 2.0, 3.0])) is None
    frame = pd.DataFrame({"geoid": ["a", "b"], "population": [1, 1],
                          "insurance": [1.0, 2.0], "depression": [2.0, 1.0]})
    result = analysis.correlation(frame, "insurance", "depression")
    assert result["r"] is None and result["n"] == 2
    no_pop = pd.DataFrame({
        "geoid": list("abcdefg"), "population": [None] * 7,
        "insurance": [1.0, 2, 3, 4, 5, 6, 7], "depression": [7.0, 6, 5, 4, 3, 2, 1.5],
        "income_growth": [1.0, 3, 2, 5, 4, 6, 1], "gini": [3.0, 1, 2, 2, 5, 1, 4],
        "female_above_poverty": [2.0, 2, 1, 3, 1, 4, 2],
    })
    assert analysis.correlation(no_pop, "insurance", "depression")["r_weighted"] is None
    assert analysis.priority(frame.iloc[0:0], "insurance", "depression") == []
