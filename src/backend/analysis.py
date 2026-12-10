"""Statistics behind /correlations and /priority.

Higher is better for every condition; higher is worse for every outcome.
"""

import numpy as np
import pandas as pd

CONTROLS = ["income_growth", "gini", "female_above_poverty"]


def to_frame(tracts):
    """List of tract dicts (from db.tract_matrix) -> one row per tract, one column per measure."""
    rows = [{"geoid": t["geoid"], "county_fips": t["county_fips"],
             "population": t["population"], **t["values"]} for t in tracts]
    return pd.DataFrame(rows)


def pearson(x, y, weights=None):
    if weights is None:
        weights = np.ones(len(x))
    w = weights / weights.sum()
    dx = x - np.sum(w * x)
    dy = y - np.sum(w * y)
    denom = np.sqrt(np.sum(w * dx * dx) * np.sum(w * dy * dy))
    return float(np.sum(w * dx * dy) / denom) if denom > 0 else None


def residuals(y, controls):
    """What's left of y after a linear fit on the controls (with an intercept)."""
    design = np.column_stack([np.ones(len(y)), controls])
    coef, *_ = np.linalg.lstsq(design, y, rcond=None)
    return y - design @ coef


def correlation(df, condition, outcome, controls=CONTROLS):
    cols = [condition, outcome, *controls]
    data = df.dropna(subset=[c for c in cols if c in df.columns])
    if any(c not in data.columns for c in cols) or len(data) < len(controls) + 3:
        return {"condition": condition, "outcome": outcome, "n": len(data),
                "r": None, "r_controlled": None, "r_weighted": None}
    x = data[condition].to_numpy(float)
    y = data[outcome].to_numpy(float)
    z = data[controls].to_numpy(float)
    population = data["population"].fillna(0).to_numpy(float)
    weighted = pearson(x, y, population) if population.sum() > 0 else None
    return {
        "condition": condition,
        "outcome": outcome,
        "n": int(len(data)),
        "r": _round(pearson(x, y)),
        "r_controlled": _round(pearson(residuals(x, z), residuals(y, z))),
        "r_weighted": _round(weighted),
    }


def priority(df, condition, outcome, share=0.2, limit=50):
    """Tracts in the worst `share` on both the condition (low) and the outcome (high)."""
    data = df.dropna(subset=[condition, outcome]).copy()
    if data.empty:
        return []
    data["condition_percentile"] = data[condition].rank(pct=True)
    data["outcome_percentile"] = data[outcome].rank(pct=True)
    worst = data[(data["condition_percentile"] <= share)
                 & (data["outcome_percentile"] >= 1 - share)].copy()
    worst["need_score"] = (1 - worst["condition_percentile"]) + worst["outcome_percentile"]
    worst = worst.sort_values(["need_score", "geoid"], ascending=[False, True]).head(limit)
    return [
        {
            "geoid": row.geoid,
            "county_fips": row.county_fips,
            "population": None if pd.isna(row.population) else int(row.population),
            "condition_value": float(getattr(row, condition)),
            "outcome_value": float(getattr(row, outcome)),
            "condition_percentile": round(float(row.condition_percentile), 3),
            "outcome_percentile": round(float(row.outcome_percentile), 3),
            "need_score": round(float(row.need_score), 3),
        }
        for row in worst.itertuples()
    ]


def _round(value):
    return None if value is None else round(value, 3)
