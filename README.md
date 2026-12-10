# United-States-Inclusion-Tracker-Capstone-Proposal

[![CI](https://github.com/Scat-Pack/United-States-Inclusion-Tracker-Capstone-Proposal/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Scat-Pack/United-States-Inclusion-Tracker-Capstone-Proposal/actions/workflows/ci.yml)
The United States Inclusion Tracker is a full-stack web application that is aimed at identifying factors from our datasets of people within the United States. These key factors point out people that may be considered underserved compared to others who're well off based off environmental factors. This is our Final Project, developed by Jacob Benoit and Jeremiah Jude. 

Jacob Benoit will handle the backend side of this application. In charge of the Ingestion script, Cloud Storage, Cleaning pipeline, SQLite schema, FastAPI endpoints, API tests (Pytest), etc. Architecture, API endpoint, design schema review.

Jeremiah Jude will handle the frontend side of this application. In charge of Streamlit pages, charts, filters, CSV export, GitHub Actions CI/CD. Design work involving Architecture, dashboard, wireframes, API contract review, etc.

Planning:
We aim to create a successful application that fulfills our research. Once we finalize our data gathering, we will start the structure of the code within this codespace. We have a few milestone checkpoints for our project. Prerequisite: Our directory folders should be pre-set up, etc.

Our first milestone is to collect all data we need in order to start the development of the web application. Once the data is gathered and finalized, we aim to start the frontend and backend development of the code, using SQLite and FastAPI endpoints, along with creating a web server with Streamlit and implementing filters, CSV exports, and charts that help contribute to the designing/visualization of our project.

## Setup

Requires Python 3.11 or 3.12 (some pinned packages don't install on newer versions yet).

```bash
python3 -m venv .venv        # python3 must be 3.11 or 3.12
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in the values
```

`.env` settings:

| Variable | Purpose |
|---|---|
| `GOOGLE_APPLICATION_CREDENTIALS` | Full path to the service-account JSON key, kept outside the repo |
| `GCS_BUCKET` | Name of the private Cloud Storage bucket |
| `DB_PATH` | SQLite file, default `data/health.db` |
| `API_URL` | Where the dashboard finds the API, default `http://localhost:8000` |
| `MAX_UPLOAD_MB` | Optional upload limit for `POST /datasets`, default 25 |

### Google Cloud Storage

1. Create a project, then a bucket in a single region (e.g. us-east1) with
   uniform access and public access prevention on.
2. Create a service account and give it **Storage Object Admin** on the bucket.
3. Download a JSON key for it, store it outside the repo (e.g. `~/.gcp/`) and
   put its path in `GOOGLE_APPLICATION_CREDENTIALS`.

Tests never call Google Cloud, so they run without any of this.

### Data

Raw files go in `data/raw/` (never committed):

| File | Where it comes from |
|---|---|
| `places_tract_2025_ga.csv` | https://data.cdc.gov/resource/yjkw-uj5s.csv?stateabbr=GA&$limit=5000 |
| `igs_ga_2024.xlsx` | Mastercard Inclusive Growth Score app → Export Data: a Georgia tract with surroundings "Georgia", year 2024, the 8 metrics in `docs/api.md`, benchmark USA |

Build the database:

```bash
python scripts/load_data.py --state GA
```

It prints a match report: the share of CDC tracts that have all 5 Mastercard
conditions (target 95%).

## Running

```bash
uvicorn src.backend.main:app --reload      # API at http://localhost:8000 (docs at /docs)
streamlit run src/frontend/app.py          # dashboard at http://localhost:8501 (second terminal)
```

The dashboard reads the API address from `API_URL`. Pick a measure, then choose
**Highest** or **Lowest** to chart the 20 Georgia tracts at either end; the table
below lists every tract and can be sorted by clicking a column header.
Screenshots are in `docs/screenshots/`.

## Tests and code quality

```bash
pytest --cov=src/backend --cov-report=term-missing
flake8 src tests --max-line-length 100
```

## API

Full documentation with request and response examples: [`docs/api.md`](docs/api.md).

| Method + path | Purpose |
|---|---|
| `GET /health` | Liveness check |
| `GET /measures` | All measures with category and unit |
| `GET /tracts?state=&measure=&year=&limit=` | Tract values for one measure |
| `GET /tracts/{geoid}` | Every measure for one tract |
| `POST /datasets` | Upload a CSV/XLSX to Cloud Storage |
| `GET /datasets` | List uploaded datasets |
| `GET /datasets/{id}` | One dataset + 15-minute signed download URL |
| `PUT /datasets/{id}` | Edit source/description |
| `DELETE /datasets/{id}` | Remove file and record |

## Performance

See [`docs/performance_report.md`](docs/performance_report.md).

## Project Structure

Follows the project design doc.

```
├Final Project/
├── .github/
│   └── workflows/
│       └── ci.yml                  # GitHub Actions: flake8 + pytest on pushes and PRs
├── data/                           # only on your Mac, never committed
│   ├── raw/
│   │   ├── places_tract_2025_ga.csv        # CDC PLACES, Georgia
│   │   ├── igs_ga_2024.xlsx                # Mastercard export, Georgia 2024
│   │   └── tab20_tract20_tract10_st13.txt  # Census relationship file (no longer used)
│   └── health.db                   # built by load_data.py
├── docs/
│   ├── api.md                      # every endpoint, with examples and error codes
│   ├── performance_report.md       # 300-word report, before/after timings
│   └── screenshots/
│       ├── dashboard_depression_highest.png
│       └── dashboard_depression_lowest.png
├── scripts/
│   ├── load_data.py                # raw CSV/XLSX → SQLite, prints match report
│   └── measure_perf.py             # endpoint timing for the performance report
├── src/
│   ├── backend/
│   │   ├── init.py
│   │   ├── db.py                   # SQLite connection, schema, queries
│   │   ├── main.py                 # FastAPI app and all 9 endpoints
│   │   ├── models.py               # Pydantic request/response models
│   │   └── storage.py              # Google Cloud Storage wrapper
│   └── frontend/
│       ├── init.py
│       ├── api_client.py           # the only file that calls the API
│       └── app.py                  # Streamlit dashboard
├── tests/
│   ├── conftest.py                 # temp database, fake bucket, test client
│   ├── test_backend.py             # 52 tests: loader, endpoints, storage
│   └── test_frontend.py            # 14 tests: API client + dashboard
├── .env                            # only on your Mac, never committed
├── .env.example                    # variable names, no values
├── .gitignore
├── pytest.ini
├── README.md
└── requirements.txt
```

`data/`, `.env`, `*.db` and Google Cloud keys are never committed.

## Continuous integration (CI)

GitHub Actions runs `.github/workflows/ci.yml` on pushes to `main` and pull requests.
It installs dependencies using Python 3.11, checks `src` and `tests` with flake8
(maximum line length 100), and runs pytest with at least 80% backend coverage.
Tests use mocked HTTP responses, a temporary database and fake cloud storage;
no cloud credentials or raw datasets are required. Phase 2 does not deploy the app.
