import pytest
from fastapi.testclient import TestClient

from src.backend import db
from src.backend.main import app, get_conn, get_storage


@pytest.fixture
def db_conn(tmp_path):
    """Temporary SQLite database with the schema and a few sample tracts."""
    conn = db.connect(tmp_path / "test.db")
    db.create_schema(conn)
    conn.executemany(
        "INSERT INTO tracts (geoid, county_fips, state, population) VALUES (?, ?, ?, ?)",
        [
            ("13121001100", "13121", "GA", 4200),
            ("13121001200", "13121", "GA", 3100),
            ("13089020100", "13089", "GA", 5150),
        ],
    )
    conn.executemany(
        "INSERT INTO measures (code, name, source, category, unit) VALUES (?, ?, ?, ?, ?)",
        [
            ("insurance", "Health Insurance Coverage", "mastercard", "condition", "percent"),
            ("depression", "Depression among adults", "cdc_places", "outcome", "percent"),
        ],
    )
    conn.executemany(
        "INSERT INTO tract_values (geoid, measure_code, year, value) VALUES (?, ?, ?, ?)",
        [
            ("13121001100", "insurance", 2024, 88.1),
            ("13121001100", "depression", 2023, 21.4),
            ("13121001200", "insurance", 2024, 91.2),
            ("13121001200", "depression", 2023, 18.9),
            ("13089020100", "depression", 2023, 24.0),
        ],
    )
    conn.commit()
    yield conn
    conn.close()


class FakeStorage:
    """Stands in for storage.GCSStorage so tests never call Google Cloud."""

    def __init__(self):
        self.files = {}

    def upload(self, path, data, content_type):
        self.files[path] = (data, content_type)

    def delete(self, path):
        self.files.pop(path, None)

    def signed_url(self, path, minutes=15):
        return f"https://storage.googleapis.com/fake-bucket/{path}?X-Goog-Expires={minutes * 60}"


@pytest.fixture
def fake_storage():
    return FakeStorage()


@pytest.fixture
def client(db_conn, fake_storage):
    """API test client that uses the temporary database and fake storage."""
    app.dependency_overrides[get_conn] = lambda: db_conn
    app.dependency_overrides[get_storage] = lambda: fake_storage
    yield TestClient(app)
    app.dependency_overrides.clear()
