"""Pydantic request and response models (see the API contract in the design doc)."""

from typing import Dict, List, Optional

from pydantic import BaseModel, model_validator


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


class Dataset(BaseModel):
    id: int
    filename: str
    source: Optional[str] = None
    description: Optional[str] = None
    row_count: Optional[int] = None
    uploaded_at: str


class DatasetDetail(Dataset):
    download_url: str


class DatasetUpdate(BaseModel):
    source: Optional[str] = None
    description: Optional[str] = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.source is None and self.description is None:
            raise ValueError("Give source, description or both")
        return self


class TractRow(BaseModel):
    geoid: str
    county_fips: str
    population: Optional[int] = None
    values: Dict[str, float]


class TractMatrix(BaseModel):
    state: Optional[str] = None
    measures: List[str]
    count: int
    results: List[TractRow]


class Correlation(BaseModel):
    condition: str
    outcome: str
    n: int
    r: Optional[float] = None
    r_controlled: Optional[float] = None
    r_weighted: Optional[float] = None


class CorrelationList(BaseModel):
    state: Optional[str] = None
    controls: List[str]
    count: int
    results: List[Correlation]


class PriorityTract(BaseModel):
    geoid: str
    county_fips: str
    population: Optional[int] = None
    condition_value: float
    outcome_value: float
    condition_percentile: float
    outcome_percentile: float
    need_score: float


class PriorityList(BaseModel):
    condition: str
    outcome: str
    state: Optional[str] = None
    share: float
    count: int
    results: List[PriorityTract]
