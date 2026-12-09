"""FastAPI app: Community Conditions & Long-Term Health."""

from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Path, Query

from src.backend import db
from src.backend.models import Health, Measure, TractList, TractProfile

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
