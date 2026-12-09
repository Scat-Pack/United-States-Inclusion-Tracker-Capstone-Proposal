"""Pydantic request and response models (see the API contract in the design doc)."""

from typing import Dict, List

from pydantic import BaseModel


class Health(BaseModel):
    status: str


class Measure(BaseModel):
    code: str
    name: str
    source: str
    category: str
    unit: str


class TractValue(BaseModel):
    geoid: str
    county_fips: str
    value: float
    year: int


class TractList(BaseModel):
    measure: str
    count: int
    results: List[TractValue]


class TractProfile(BaseModel):
    geoid: str
    state: str
    values: Dict[str, float]
