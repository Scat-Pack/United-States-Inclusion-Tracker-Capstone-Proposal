import requests
import os
# API Configuration

API_URL = os.getenv("API_URL", 'http://localhost:8000')

# CHECK API CONNECTION
def check_api():
    try:
        response = requests.get(
            f"{API_URL}/health",
            timeout=10
        )

        response.raise_for_status()
        return True

    except requests.exceptions.RequestException as e:
        return False

# Fetch available measures
def fetch_measures():
    try:
        response = requests.get(
            f"{API_URL}/measures",
            timeout=10
        )

        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f'Unable to fetch tract data: {e}') from e

#Fetch census tract data
def fetch_tract_data(measure, state='GA', year=None, limit=5000):
    params = {
        'state': state,
        'measure': measure,
        'limit': limit
    }

    if year is not None:
        params['year'] = year

    try:
        response = requests.get(
            f"{API_URL}/tracts",
            params=params,
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f'Unable to fetch tract data: {e}') from e

# Fetch individual census tract
def fetch_tract_profile(geoid):
    try:
        response = requests.get(
            f"{API_URL}/tracts/{geoid}",
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f'Unable to fetch tract data: {e}') from e