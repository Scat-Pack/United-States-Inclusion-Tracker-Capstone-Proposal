# Performance Report (Phase 2)

**Author:** Jacob Benoit (backend)

## Setup

FastAPI served by uvicorn on localhost (MacBook Air, Python 3.11), reading the
Georgia SQLite database (2,784 tracts, 17 measures, 47,319 values) and the real
Cloud Storage bucket. `scripts/measure_perf.py` calls each endpoint 50 times with
`requests` and `time.perf_counter()` and reports the median and 95th percentile
(p95). I ran it once with the three `tract_values`/`tracts` indexes dropped and
once with them in place.

## Results

| Endpoint | Before: median / p95 (ms) | After: median / p95 (ms) |
|---|---|---|
| `GET /tracts?state=GA&measure=depression&limit=5000` | 10.9 / 56.4 | 8.6 / 28.3 |
| `GET /tracts/{geoid}` | 3.2 / 15.0 | 1.2 / 1.6 |
| `GET /datasets` | 1.2 / 2.4 | 1.2 / 1.7 |
| `GET /datasets/{id}` (signed URL) | 2.2 / 3.8 | 1.9 / 2.4 |

## What was slow and why

`EXPLAIN QUERY PLAN` showed both tract queries scanning the whole `tract_values`
table (`SCAN tract_values`). With 47,319 rows, every call to `/tracts/{geoid}`
read all of them to find the 17 values for one tract, and `/tracts` read all of
them to pick out one measure, then sorted the result.

## The fix

Indexes on `tract_values(measure_code, geoid)`, `tract_values(geoid)` and
`tracts(state)`. After adding them the plans became `SEARCH tract_values USING
INDEX`, and the sort in `/tracts` disappeared because the index is already in
`geoid` order. `/tracts/{geoid}` became almost 3× faster, and its slowest calls
dropped from 15.0 ms to 1.6 ms. The `/tracts` p95 halved.

The `/datasets` endpoints didn't need an index: the table holds a handful of
rows. Signing a download URL takes about 2 ms because the URL is signed locally
with the service-account key, with no call to Google.

## What's left

Most of the remaining `/tracts` time is building and sending about 2,800 rows of
JSON, not the database. That's fine for Georgia. Phase 3 loads every U.S. tract
(about 30 times more rows), so we will re-run this script, keep `limit` low in
the dashboard, and add caching to the heavier Phase 3 endpoints.
