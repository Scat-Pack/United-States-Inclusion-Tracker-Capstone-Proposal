# API Documentation

Base URL (local): `http://localhost:8000`. FastAPI also serves interactive docs at
`/docs` and the OpenAPI schema at `/openapi.json`.

Errors always use FastAPI's shape: `{"detail": "..."}`.

| Status | When |
|---|---|
| 404 | Unknown measure, tract or dataset id |
| 413 | Upload larger than `MAX_UPLOAD_MB` (default 25 MB) |
| 422 | Bad input: missing or invalid parameter, wrong file type, unreadable file |
| 503 | Cloud Storage not configured (`GCS_BUCKET` missing) |

## Endpoints

| Method + path | Purpose |
|---|---|
| `GET /health` | Liveness check |
| `GET /measures` | All measures with category and unit |
| `GET /tracts` | Tract values for one measure |
| `GET /tracts/{geoid}` | Every measure for one tract |
| `POST /datasets` | Upload a CSV/XLSX to Cloud Storage and record it |
| `GET /datasets` | List uploaded datasets |
| `GET /datasets/{id}` | One dataset plus a 15-minute signed download URL |
| `PUT /datasets/{id}` | Edit a dataset's `source` and/or `description` |
| `DELETE /datasets/{id}` | Remove the file from the bucket and its record |
| `GET /tract-values` | Several measures for every tract in one call |
| `GET /correlations` | Condition-vs-outcome correlations |
| `GET /priority` | High-need tracts: worst on both a condition and an outcome |

### GET /health

```json
{"status": "ok"}
```

### GET /measures

17 measures: 5 conditions and 3 controls (Mastercard, 2024) and 9 outcomes
(CDC PLACES, 2023). Values are percentages, except `gini` (index, 0–100).

```json
[
  {"code": "affordable_housing", "name": "Affordable Housing", "source": "mastercard",
   "category": "condition", "unit": "percent"},
  {"code": "depression", "name": "Depression among adults", "source": "cdc_places",
   "category": "outcome", "unit": "percent"}
]
```

### GET /tracts

| Parameter | Required | Notes |
|---|---|---|
| `measure` | yes | A code from `/measures`; unknown code → 404 |
| `state` | no | Two letters, e.g. `GA` (any case) |
| `year` | no | e.g. `2023` |
| `limit` | no | 1–5000, default 100 |

Results are sorted by `geoid`.

`GET /tracts?state=GA&measure=depression&limit=2`

```json
{
  "measure": "depression",
  "count": 2,
  "results": [
    {"geoid": "13001950100", "county_fips": "13001", "value": 24.4, "year": 2023},
    {"geoid": "13001950201", "county_fips": "13001", "value": 20.8, "year": 2023}
  ]
}
```

### GET /tracts/{geoid}

`geoid` must be 11 digits (otherwise 422). Unknown tract → 404.

`GET /tracts/13121005501`

```json
{
  "geoid": "13121005501",
  "state": "GA",
  "values": {"depression": 21.3, "diabetes": 12.2, "insurance": 88.5,
             "affordable_housing": 83.0, "gini": 50.9}
}
```

(Shortened; the real response has all 17 measures.)

### POST /datasets → 201

Multipart form: `file` (`.csv` or `.xlsx`), `source` (required), `description`
(optional). The file is stored privately in the bucket under
`datasets/<random id>/<file name>`. For XLSX, `row_count` is the row count of the
largest sheet.

```json
{"id": 1, "filename": "places_tract_2025_ga.csv", "source": "cdc_places",
 "description": "CDC PLACES Georgia tracts", "row_count": 2784,
 "uploaded_at": "2026-12-09T14:02:11Z"}
```

### GET /datasets

A list of the objects above, oldest first.

### GET /datasets/{id}

Same fields plus `download_url`, a V4 signed URL valid for 15 minutes. The
bucket itself is never public.

### PUT /datasets/{id}

JSON body with `source`, `description` or both. An empty body → 422.

```json
{"description": "CDC PLACES 2025 release, Georgia"}
```

### DELETE /datasets/{id} → 204

Deletes the file from the bucket, then the record.

### GET /tract-values

| Parameter | Required | Notes |
|---|---|---|
| `measures` | no | Comma-separated codes, e.g. `internet_access,diabetes`; default all 17. Unknown code → 404 |
| `state` | no | Two letters, e.g. `GA` |

One row per tract, sorted by `geoid`. A measure a tract has no value for is left out
of its `values`.

`GET /tract-values?state=GA&measures=internet_access,diabetes`

```json
{
  "state": "GA",
  "measures": ["internet_access", "diabetes"],
  "count": 2784,
  "results": [
    {"geoid": "13001950100", "county_fips": "13001", "population": 3018,
     "values": {"diabetes": 17.8, "internet_access": 71.8}}
  ]
}
```

(Shortened to one tract.)

### GET /correlations

| Parameter | Required | Notes |
|---|---|---|
| `state` | no | Two letters, e.g. `GA` |
| `condition` | no | One condition code; default all 5. Unknown → 404, not a condition → 422 |
| `outcome` | no | One outcome code; default all 9. Unknown → 404, not an outcome → 422 |

Pearson correlation across tracts for each condition-outcome pair (45 pairs with no
filters), computed three ways:

- `r`: raw correlation.
- `r_controlled`: partial correlation after removing what the three controls
  (`income_growth`, `gini`, `female_above_poverty`) explain, using a linear fit.
- `r_weighted`: correlation weighted by tract population.

`n` is the number of tracts with all the needed values. `r` values are `null` when
there are too few tracts. A negative `r` means tracts with better conditions tend to
have lower disease rates.

`GET /correlations?state=GA&condition=internet_access&outcome=diabetes`

```json
{
  "state": "GA",
  "controls": ["income_growth", "gini", "female_above_poverty"],
  "count": 1,
  "results": [
    {"condition": "internet_access", "outcome": "diabetes", "n": 2782,
     "r": -0.615, "r_controlled": -0.475, "r_weighted": -0.609}
  ]
}
```

### GET /priority

| Parameter | Required | Notes |
|---|---|---|
| `condition` | yes | A condition code (low values count as worse) |
| `outcome` | yes | An outcome code (high values count as worse) |
| `state` | no | Two letters, e.g. `GA` |
| `share` | no | Worst share on each measure, over 0 and up to 0.5; default 0.2 |
| `limit` | no | 1–500, default 50 |

Returns tracts in the worst `share` of the state on **both** measures, ranked by
`need_score` = (1 − condition percentile) + outcome percentile (maximum 2).

`GET /priority?condition=internet_access&outcome=diabetes&state=GA&limit=1`

```json
{
  "condition": "internet_access", "outcome": "diabetes", "state": "GA",
  "share": 0.2, "count": 1,
  "results": [
    {"geoid": "13021011500", "county_fips": "13021", "population": 1010,
     "condition_value": 35.8, "outcome_value": 34.6,
     "condition_percentile": 0.001, "outcome_percentile": 1.0, "need_score": 1.999}
  ]
}
```

## Source data: Mastercard export headers

The loader (`scripts/load_data.py`) reads sheet **"Compared to USA"** of the
Mastercard export, with headers on the second row. Tract codes are in
`Census Tract FIPS code`. Each metric also has a `Score` and a `Base` (USA
benchmark) column, which are ignored.

| Our code | Export header (underlying value) |
|---|---|
| `insurance` | `Health Insurance Coverage Tract, %` |
| `affordable_housing` | `Affordable Housing Tract, %` |
| `park_land` | `Acres of Park Land Tract, %` |
| `internet_access` | `Internet Access Tract, %` |
| `travel_time` | `Travel Time to Work Tract, %` |
| `income_growth` | `Personal Income Tract, %` |
| `gini` | `Gini Coefficient Tract` |
| `female_above_poverty` | `Female Above Poverty Tract, %` |

The 2024 export already uses 2020 tract boundaries, so it joins to CDC PLACES on
the tract code directly.
