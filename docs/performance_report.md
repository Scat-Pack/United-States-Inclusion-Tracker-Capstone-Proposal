# Performance Report (Phase 2)

**Author:** Jacob Benoit (backend)

## Setup

FastAPI served by uvicorn on localhost, reading the Georgia SQLite database
(2,784 tracts, 17 measures, 47,319 values). `scripts/measure_perf.py` calls each
endpoint 50 times with `requests` and `time.perf_counter()` and reports the median
and 95th percentile (p95). I ran it once with the three `tract_values`/`tracts`
indexes dropped and once with them in place.

## Results

| Endpoint | Before: median / p95 (ms) | After: median / p95 (ms) |
|---|---|---|
| `GET /tracts?state=GA&measure=depression&limit=5000` | 10.7 / 22.7 | 8.3 / 18.8 |
| `GET /tracts/{geoid}` | 2.6 / 2.8 | 0.9 / 1.0 |
| `GET /datasets` | 0.9 / 1.0 | 0.9 / 0.9 |
| `GET /datasets/{id}` (signed URL) | _to be measured against the real bucket_ | |

## What was slow and why

`EXPLAIN QUERY PLAN` showed both tract queries scanning the whole `tract_values`
table (`SCAN tract_values`). With 47,319 rows, every call to `/tracts/{geoid}`
read all of them to find the 17 values for one tract, and `/tracts` read all of
them to pick out one measure.

## The fix

Indexes on `tract_values(measure_code, geoid)`, `tract_values(geoid)` and
`tracts(state)`. After adding them the plans became `SEARCH tract_values USING
INDEX`, and the `ORDER BY geoid` sort in `/tracts` disappeared because the index
is already in that order. `/tracts/{geoid}` became about 3× faster, and the
`/tracts` query itself dropped from 4.9 ms to 2.8 ms.

## What's left

Most of the remaining `/tracts` time is building and sending about 2,800 rows of
JSON, not the database. That's fine for Georgia. Phase 3 loads every U.S. tract
(about 30 times more rows), so we will re-run this script, keep `limit` low in
the dashboard, and add caching to the heavier Phase 3 endpoints.
