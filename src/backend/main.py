"""FastAPI app: Community Conditions & Long-Term Health."""

import io
import os
import re
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import PurePath
from typing import List, Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Path, Query, Response, UploadFile

from src.backend import analysis, db
from src.backend.models import (
    CorrelationList,
    Dataset,
    DatasetDetail,
    DatasetUpdate,
    Health,
    Measure,
    PriorityList,
    TractList,
    TractMatrix,
    TractProfile,
)
from src.backend.storage import GCSStorage

load_dotenv()

ALLOWED_EXTENSIONS = {".csv": "text/csv",
                      ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}

app = FastAPI(
    title="Community Conditions & Long-Term Health API",
    description="Census-tract community conditions (Mastercard) and health outcomes (CDC).",
    version="0.2.0",
)


def get_conn():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def max_upload_bytes():
    return int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024


@lru_cache
def _storage(bucket_name):
    return GCSStorage(bucket_name)


def get_storage():
    bucket_name = os.getenv("GCS_BUCKET")
    if not bucket_name:
        raise HTTPException(status_code=503, detail="Cloud Storage is not configured")
    return _storage(bucket_name)


@app.get("/health", response_model=Health)
def health():
    return {"status": "ok"}


@app.get("/measures", response_model=List[Measure])
def list_measures(conn=Depends(get_conn)):
    return db.list_measures(conn)


@app.get("/tracts", response_model=TractList)
def list_tracts(
    measure: str = Query(..., description="Measure code, e.g. depression"),
    state: Optional[str] = Query(None, pattern=r"^[A-Za-z]{2}$", description="e.g. GA"),
    year: Optional[int] = Query(None, ge=2000, le=2100),
    limit: int = Query(100, ge=1, le=5000),
    conn=Depends(get_conn),
):
    if not db.measure_exists(conn, measure):
        raise HTTPException(status_code=404, detail=f"Measure {measure} not found")
    results = db.tract_values_for_measure(
        conn, measure, state=state.upper() if state else None, year=year, limit=limit
    )
    return {"measure": measure, "count": len(results), "results": results}


@app.get("/tracts/{geoid}", response_model=TractProfile)
def get_tract(
    geoid: str = Path(..., pattern=r"^\d{11}$", description="11-digit tract code"),
    conn=Depends(get_conn),
):
    tract = db.get_tract(conn, geoid)
    if tract is None:
        raise HTTPException(status_code=404, detail=f"Tract {geoid} not found")
    return tract


StateParam = Query(None, pattern=r"^[A-Za-z]{2}$", description="e.g. GA")


def normalize_state(state):
    return state.upper() if state else None


def check_measure(categories, code, category=None):
    if code not in categories:
        raise HTTPException(status_code=404, detail=f"Measure {code} not found")
    if category and categories[code] != category:
        raise HTTPException(status_code=422, detail=f"{code} is not a {category}")


@app.get("/tract-values", response_model=TractMatrix)
def tract_values(
    measures: Optional[str] = Query(None, description="Comma-separated codes; default all"),
    state: Optional[str] = StateParam,
    conn=Depends(get_conn),
):
    categories = db.measures_by_category(conn)
    if measures:
        codes = [c.strip() for c in measures.split(",") if c.strip()]
    else:
        codes = sorted(categories)
    for code in codes:
        check_measure(categories, code)
    results = db.tract_matrix(conn, codes, normalize_state(state))
    return {"state": normalize_state(state), "measures": codes, "count": len(results),
            "results": results}


@app.get("/correlations", response_model=CorrelationList)
def correlations(
    state: Optional[str] = StateParam,
    condition: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    conn=Depends(get_conn),
):
    """Condition-vs-outcome correlations: raw, controlled for the 3 income controls,
    and population-weighted."""
    categories = db.measures_by_category(conn)
    if condition:
        check_measure(categories, condition, "condition")
    if outcome:
        check_measure(categories, outcome, "outcome")
    conditions = [condition] if condition else sorted(
        c for c, k in categories.items() if k == "condition")
    outcomes = [outcome] if outcome else sorted(
        c for c, k in categories.items() if k == "outcome")
    controls = [c for c in analysis.CONTROLS if c in categories]
    frame = analysis.to_frame(
        db.tract_matrix(conn, conditions + outcomes + controls, normalize_state(state)))
    results = [analysis.correlation(frame, c, o, controls)
               for c in conditions for o in outcomes] if not frame.empty else []
    return {"state": normalize_state(state), "controls": controls, "count": len(results),
            "results": results}


@app.get("/priority", response_model=PriorityList)
def priority(
    condition: str = Query(...),
    outcome: str = Query(...),
    state: Optional[str] = StateParam,
    share: float = Query(0.2, gt=0, le=0.5, description="Worst share on each measure"),
    limit: int = Query(50, ge=1, le=500),
    conn=Depends(get_conn),
):
    """High-need tracts: worst `share` on the condition (low) and on the outcome (high)."""
    categories = db.measures_by_category(conn)
    check_measure(categories, condition, "condition")
    check_measure(categories, outcome, "outcome")
    frame = analysis.to_frame(
        db.tract_matrix(conn, [condition, outcome], normalize_state(state)))
    results = analysis.priority(frame, condition, outcome, share, limit) if not frame.empty else []
    return {"condition": condition, "outcome": outcome, "state": normalize_state(state),
            "share": share, "count": len(results), "results": results}


def count_rows(data, extension):
    """Row count of an uploaded file; for XLSX, the largest sheet."""
    buffer = io.BytesIO(data)
    if extension == ".csv":
        return len(pd.read_csv(buffer, dtype=str))
    sheets = pd.read_excel(buffer, sheet_name=None, dtype=str)
    return max((len(sheet) for sheet in sheets.values()), default=0)


def find_dataset(conn, dataset_id):
    dataset = db.get_dataset(conn, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_id} not found")
    return dataset


@app.post("/datasets", response_model=Dataset, status_code=201)
def upload_dataset(
    file: UploadFile = File(...),
    source: str = Form(...),
    description: Optional[str] = Form(None),
    conn=Depends(get_conn),
    storage=Depends(get_storage),
):
    filename = PurePath(file.filename or "").name
    extension = PurePath(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=422, detail="Only .csv and .xlsx files are accepted")

    data = file.file.read(max_upload_bytes() + 1)
    if len(data) > max_upload_bytes():
        raise HTTPException(status_code=413, detail="File is too large")
    try:
        row_count = count_rows(data, extension)
    except Exception:
        raise HTTPException(status_code=422, detail=f"Could not read {filename}")

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    gcs_path = f"datasets/{uuid.uuid4().hex}/{safe_name}"
    storage.upload(gcs_path, data, ALLOWED_EXTENSIONS[extension])
    uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return db.insert_dataset(conn, filename, gcs_path, source, description, row_count,
                             uploaded_at)


@app.get("/datasets", response_model=List[Dataset])
def list_datasets(conn=Depends(get_conn)):
    return db.list_datasets(conn)


@app.get("/datasets/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: int, conn=Depends(get_conn), storage=Depends(get_storage)):
    dataset = find_dataset(conn, dataset_id)
    return {**dataset, "download_url": storage.signed_url(dataset["gcs_path"])}


@app.put("/datasets/{dataset_id}", response_model=Dataset)
def update_dataset(dataset_id: int, changes: DatasetUpdate, conn=Depends(get_conn)):
    find_dataset(conn, dataset_id)
    return db.update_dataset(conn, dataset_id, changes.model_dump(exclude_none=True))


@app.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: int, conn=Depends(get_conn), storage=Depends(get_storage)):
    dataset = find_dataset(conn, dataset_id)
    storage.delete(dataset["gcs_path"])
    db.delete_dataset(conn, dataset_id)
    return Response(status_code=204)
