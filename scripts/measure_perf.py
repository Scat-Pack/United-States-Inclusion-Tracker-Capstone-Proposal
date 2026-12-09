"""Time key API endpoints (design doc, Performance analysis).

Start the API first (uvicorn src.backend.main:app), then:
    python scripts/measure_perf.py --indexes off   # before
    python scripts/measure_perf.py --indexes on    # after
Add --dataset-id N to also time GET /datasets/{id} (needs Cloud Storage).
"""

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backend import db  # noqa: E402

INDEX_NAMES = [
    "idx_tract_values_measure_geoid",
    "idx_tract_values_geoid",
    "idx_tracts_state",
]

PLAN_QUERIES = {
    "GET /tracts": (
        "SELECT v.geoid, t.county_fips, v.value, v.year FROM tract_values v "
        "JOIN tracts t ON t.geoid = v.geoid WHERE v.measure_code = ? AND t.state = ? "
        "ORDER BY v.geoid LIMIT ?",
        ("depression", "GA", 5000),
    ),
    "GET /tracts/{geoid}": (
        "SELECT measure_code, value FROM tract_values WHERE geoid = ? ORDER BY year",
        ("13121005501",),
    ),
}


def set_indexes(db_path, on):
    conn = db.connect(db_path)
    if on:
        db.create_schema(conn)
    else:
        for name in INDEX_NAMES:
            conn.execute(f"DROP INDEX IF EXISTS {name}")
        conn.commit()
    conn.close()


def query_plans(db_path):
    conn = db.connect(db_path)
    plans = {}
    for label, (sql, params) in PLAN_QUERIES.items():
        rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall()
        plans[label] = [row["detail"] for row in rows]
    conn.close()
    return plans


def time_endpoint(session, url, n):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        response = session.get(url, timeout=30)
        times.append((time.perf_counter() - start) * 1000)
        response.raise_for_status()
    times.sort()
    p95 = times[max(0, round(0.95 * n) - 1)]
    return statistics.median(times), p95


def main(argv=None):
    parser = argparse.ArgumentParser(description="Time key API endpoints.")
    parser.add_argument("--url", default=os.getenv("API_URL", "http://localhost:8000"))
    parser.add_argument("--db", default=os.getenv("DB_PATH", str(ROOT / "data" / "health.db")))
    parser.add_argument("--n", type=int, default=50)
    parser.add_argument("--indexes", choices=["on", "off"], default="on")
    parser.add_argument("--geoid", default="13121005501")
    parser.add_argument("--dataset-id", type=int)
    args = parser.parse_args(argv)

    set_indexes(args.db, args.indexes == "on")
    endpoints = {
        "GET /tracts (GA, depression, all rows)":
            "/tracts?state=GA&measure=depression&limit=5000",
        "GET /tracts/{geoid}": f"/tracts/{args.geoid}",
        "GET /datasets": "/datasets",
    }
    if args.dataset_id is not None:
        endpoints["GET /datasets/{id} (signed URL)"] = f"/datasets/{args.dataset_id}"

    print(f"Indexes {args.indexes}, {args.n} calls each, {args.url}\n")
    print("| Endpoint | Median (ms) | p95 (ms) |")
    print("|---|---|---|")
    with requests.Session() as session:
        session.get(args.url + "/health", timeout=10).raise_for_status()  # warm-up
        for label, path in endpoints.items():
            median, p95 = time_endpoint(session, args.url + path, args.n)
            print(f"| {label} | {median:.1f} | {p95:.1f} |")

    print("\nQuery plans:")
    for label, details in query_plans(args.db).items():
        print(f"  {label}: {'; '.join(details)}")


if __name__ == "__main__":
    main()
