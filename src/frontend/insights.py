"""Shared helpers for the insight pages in src/frontend/pages/."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from src.frontend import api_client

STATE = 'GA'
CAUTION = ('Tracts are compared side by side, so these charts show associations '
           'between neighborhood conditions and health, not causes.')
SOURCES = 'Sources: Mastercard Inclusive Growth Score (2024), CDC PLACES (2023).'

# Palette (dataviz reference instance): categorical slots and a one-hue sequential ramp
SERIES = ['#257de0', '#f47230', '#00b894']
SEQUENTIAL = ['#cce3fd', '#84b9f3', '#338ced', '#1b64be', '#0e3d7e']
COUNTY_SHAPES = Path(__file__).resolve().parent / 'assets' / 'ga_counties.geojson'


def stop_on_error(func, *args, **kwargs):
    """Call the API; show the error and stop the page instead of crashing."""
    try:
        return func(*args, **kwargs)
    except api_client.ApiError as e:
        st.error(str(e))
        st.stop()


@st.cache_data(ttl=300, show_spinner=False)
def measures():
    return api_client.get_measures()


@st.cache_data(ttl=300, show_spinner='Loading tract data...')
def tract_frame():
    """Every measure for every Georgia tract: one row per tract."""
    body = api_client.get_tract_values(state=STATE)
    rows = [{'geoid': t['geoid'], 'county_fips': t['county_fips'],
             'population': t['population'], **t['values']} for t in body['results']]
    return pd.DataFrame(rows)


@st.cache_data(ttl=300, show_spinner=False)
def correlations():
    return pd.DataFrame(api_client.get_correlations(state=STATE)['results'])


@st.cache_data(show_spinner=False)
def county_shapes():
    return json.loads(COUNTY_SHAPES.read_text())


def county_names():
    return {f['id']: f['properties']['NAME'] for f in county_shapes()['features']}


def by_category(all_measures, category):
    return [m for m in all_measures if m['category'] == category]


def label(measure):
    unit = '' if measure['unit'] == 'percent' else f" ({measure['unit']})"
    return f"{measure['name']}{unit}"


def pick(title, options, default_code=None, key=None):
    """Selectbox over measure dicts; returns the chosen measure."""
    codes = [m['code'] for m in options]
    index = codes.index(default_code) if default_code in codes else 0
    code = st.selectbox(title, codes, index=index, key=key,
                        format_func=lambda c: label(options[codes.index(c)]))
    return options[codes.index(code)]


def weighted_mean(values, weights):
    mask = values.notna() & weights.notna()
    if not mask.any() or weights[mask].sum() == 0:
        return float('nan')
    return float((values[mask] * weights[mask]).sum() / weights[mask].sum())


def footer():
    st.caption(f'{CAUTION} {SOURCES}')


def strength(r):
    size = abs(r)
    if size < 0.1:
        return 'no clear'
    if size < 0.3:
        return 'a weak'
    if size < 0.5:
        return 'a moderate'
    return 'a strong'


def describe(r, condition, outcome):
    """Plain-English sentence for a correlation between a condition and an outcome."""
    if r is None or pd.isna(r):
        return 'Not enough tracts with both values to measure a link.'
    if abs(r) < 0.1:
        return (f"There's no clear link between {condition['name'].lower()} and "
                f"{outcome['name'].lower()} across Georgia tracts.")
    direction = 'lower' if r < 0 else 'higher'
    return (f"There's {strength(r)} link: tracts with more {condition['name'].lower()} "
            f"tend to have {direction} {outcome['name'].lower()} (r = {r:.2f}).")
