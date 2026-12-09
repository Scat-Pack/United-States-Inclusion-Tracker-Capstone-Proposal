import pytest
from fastapi.testclient import TestClient

from src.backend import db
from src.backend.main import app, get_conn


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


@pytest.fixture
def client(db_conn):
    """API test client that uses the temporary database."""
    app.dependency_overrides[get_conn] = lambda: db_conn
    yield TestClient(app)
    app.dependency_overrides.clear()
