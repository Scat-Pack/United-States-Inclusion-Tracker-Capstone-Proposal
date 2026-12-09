"""Load the raw source files into the SQLite database.

Usage: python scripts/load_data.py --state GA
"""

import argparse
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backend import db  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"

# CDC PLACES tract file (data/raw/places_tract_2025_<state>.csv). No year column.
PLACES_YEAR = 2023
PLACES_COLUMNS = {
    "depression": "depression_crudeprev",
    "mental_distress": "mhlth_crudeprev",
    "diabetes": "diabetes_crudeprev",
    "heart_disease": "chd_crudeprev",
    "stroke": "stroke_crudeprev",
    "copd": "copd_crudeprev",
    "cancer": "cancer_crudeprev",
    "binge_drinking": "binge_crudeprev",
    "smoking": "csmoking_crudeprev",
}

# Mastercard Inclusive Growth Score export (data/raw/igs_<state>_2024.xlsx).
# Headers checked against the Georgia 2024 export on Dec 9, 2026.
# The export already uses 2020 tract boundaries, so it joins to
# CDC PLACES on the tract code directly.
MASTERCARD_YEAR = 2024
MASTERCARD_SHEET = "Compared to USA"
MASTERCARD_HEADER_ROW = 1  # 0-based; row 0 holds the group labels
MASTERCARD_TRACT_COLUMN = "Census Tract FIPS code"

# key = our measure code, value = exact export header (underlying value,
# not the percentile score)
MASTERCARD_COLUMNS = {
    "insurance": "Health Insurance Coverage Tract, %",
    "affordable_housing": "Affordable Housing Tract, %",
    "park_land": "Acres of Park Land Tract, %",
    "internet_access": "Internet Access Tract, %",
    "travel_time": "Travel Time to Work Tract, %",
    "income_growth": "Personal Income Tract, %",
    "gini": "Gini Coefficient Tract",
    "female_above_poverty": "Female Above Poverty Tract, %",
}

# (code, name, source, category, unit)
MEASURES = [
    ("insurance", "Health Insurance Coverage", "mastercard", "condition", "percent"),
    ("affordable_housing", "Affordable Housing", "mastercard", "condition", "percent"),
    ("park_land", "Acres of Park Land", "mastercard", "condition", "percent"),
    ("internet_access", "Internet Access", "mastercard", "condition", "percent"),
    ("travel_time", "Travel Time to Work", "mastercard", "condition", "percent"),
    ("income_growth", "Personal Income Growth", "mastercard", "control", "percent"),
    ("gini", "Gini Coefficient", "mastercard", "control", "index"),
    ("female_above_poverty", "Female Above Poverty", "mastercard", "control", "percent"),
    ("depression", "Depression among adults", "cdc_places", "outcome", "percent"),
    ("mental_distress", "Frequent mental distress among adults", "cdc_places", "outcome",
     "percent"),
    ("diabetes", "Diabetes among adults", "cdc_places", "outcome", "percent"),
    ("heart_disease", "Coronary heart disease among adults", "cdc_places", "outcome",
     "percent"),
    ("stroke", "Stroke among adults", "cdc_places", "outcome", "percent"),
    ("copd", "COPD among adults", "cdc_places", "outcome", "percent"),
    ("cancer", "Cancer (non-skin) or melanoma among adults", "cdc_places", "outcome",
     "percent"),
    ("binge_drinking", "Binge drinking among adults", "cdc_places", "outcome", "percent"),
    ("smoking", "Current cigarette smoking among adults", "cdc_places", "outcome", "percent"),
]

CONDITIONS = [m[0] for m in MEASURES if m[3] == "condition"]


def clean_tract(code):
    """Return an 11-character tract code, or None if it isn't one."""
    text = str(code).replace(" ", "").strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text if len(text) == 11 and text.isdigit() else None


def read_places(path, state):
    df = pd.read_csv(path, dtype=str)
    df.columns = df.columns.str.lower()
    df = df[df["stateabbr"] == state].copy()
    df["geoid"] = df["tractfips"].map(clean_tract)
    df = df.dropna(subset=["geoid"])
    tracts = pd.DataFrame({
        "geoid": df["geoid"],
        "county_fips": df["countyfips"].str.zfill(5),
        "state": df["stateabbr"],
        "population": pd.to_numeric(df["totalpopulation"].str.replace(",", ""),
                                    errors="coerce").astype("Int64"),
    })
    values = to_long(df, PLACES_COLUMNS, PLACES_YEAR)
    return tracts, values


def read_mastercard(path):
    df = pd.read_excel(path, sheet_name=MASTERCARD_SHEET, header=MASTERCARD_HEADER_ROW,
                       dtype={MASTERCARD_TRACT_COLUMN: str})
    missing = [h for h in MASTERCARD_COLUMNS.values() if h not in df.columns]
    if missing:
        raise SystemExit(f"Mastercard export is missing columns: {missing}")
    df["geoid"] = df[MASTERCARD_TRACT_COLUMN].map(clean_tract)
    df = df.dropna(subset=["geoid"])
    return to_long(df, MASTERCARD_COLUMNS, MASTERCARD_YEAR)


def to_long(df, columns, year):
    """Turn one-column-per-measure rows into (geoid, measure_code, year, value) rows."""
    frames = []
    for code, column in columns.items():
        part = pd.DataFrame({
            "geoid": df["geoid"],
            "measure_code": code,
            "year": year,
            "value": pd.to_numeric(df[column], errors="coerce"),
        })
        frames.append(part.dropna(subset=["value"]))
    return pd.concat(frames, ignore_index=True)


def match_rate(tracts, mastercard_values):
    """Share of PLACES tracts that have a value for all 5 conditions."""
    conditions = mastercard_values[mastercard_values["measure_code"].isin(CONDITIONS)]
    counts = conditions.groupby("geoid")["measure_code"].nunique()
    complete = set(counts[counts == len(CONDITIONS)].index)
    matched = tracts["geoid"].isin(complete).sum()
    return matched / len(tracts) if len(tracts) else 0.0


def load(conn, state, places_path, mastercard_path):
    db.create_schema(conn)
    tracts, places_values = read_places(places_path, state)
    mastercard_values = read_mastercard(mastercard_path)

    known = set(tracts["geoid"])
    extra = sorted(set(mastercard_values["geoid"]) - known)
    mastercard_values = mastercard_values[mastercard_values["geoid"].isin(known)]

    conn.execute(
        "DELETE FROM tract_values WHERE geoid IN (SELECT geoid FROM tracts WHERE state = ?)",
        (state,),
    )
    conn.executemany(
        "INSERT OR REPLACE INTO measures (code, name, source, category, unit) "
        "VALUES (?, ?, ?, ?, ?)",
        MEASURES,
    )
    conn.executemany(
        "INSERT OR REPLACE INTO tracts (geoid, county_fips, state, population) "
        "VALUES (?, ?, ?, ?)",
        [(r.geoid, r.county_fips, r.state, None if pd.isna(r.population) else int(r.population))
         for r in tracts.itertuples()],
    )
    values = pd.concat([places_values, mastercard_values], ignore_index=True)
    conn.executemany(
        "INSERT INTO tract_values (geoid, measure_code, year, value) VALUES (?, ?, ?, ?)",
        [(r.geoid, r.measure_code, int(r.year), float(r.value)) for r in values.itertuples()],
    )
    conn.commit()

    return {
        "tracts": len(tracts),
        "values": len(values),
        "match_rate": match_rate(tracts, mastercard_values),
        "mastercard_not_in_places": extra,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Load raw data into SQLite.")
    parser.add_argument("--state", default="GA")
    parser.add_argument("--db", default=os.getenv("DB_PATH", str(ROOT / "data" / "health.db")))
    args = parser.parse_args(argv)

    state = args.state.upper()
    places_path = RAW_DIR / f"places_tract_2025_{state.lower()}.csv"
    mastercard_path = RAW_DIR / f"igs_{state.lower()}_2024.xlsx"

    conn = db.connect(args.db)
    try:
        report = load(conn, state, places_path, mastercard_path)
    finally:
        conn.close()

    print(f"Loaded {report['tracts']} {state} tracts, {report['values']} values into {args.db}")
    print(f"Match report: {report['match_rate']:.1%} of PLACES tracts have all "
          f"{len(CONDITIONS)} conditions (target 95%)")
    if report["mastercard_not_in_places"]:
        print(f"Mastercard tracts not in PLACES (skipped): "
              f"{', '.join(report['mastercard_not_in_places'])}")


if __name__ == "__main__":
    main()
