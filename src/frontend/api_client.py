import os

import requests

DEFAULT_API_URL = 'http://localhost:8000'
TIMEOUT_SECONDS = 10


class ApiError(Exception):
    pass


def base_url():
    return os.environ.get('API_URL', DEFAULT_API_URL).rstrip('/')


def error_detail(response):
    try:
        body = response.json()
    except ValueError:
        return response.text or response.reason
    if isinstance(body, dict) and 'detail' in body:
        return body['detail']
    return body


def get(path, params=None):
    try:
        response = requests.get(
            f'{base_url()}{path}', params=params, timeout=TIMEOUT_SECONDS
        )
    except requests.exceptions.RequestException as e:
        raise ApiError(
            f'Could not reach the API at {base_url()}. Is the backend running?'
        ) from e
    if response.status_code >= 400:
        raise ApiError(f'API error {response.status_code}: {error_detail(response)}')
    try:
        return response.json()
    except ValueError as e:
        raise ApiError(f'API returned a non-JSON response from {path}') from e


def check_api():
    return get('/health')


def get_measures():
    return get('/measures')


def get_tracts(measure, state='GA', year=None, limit=5000):
    params = {'measure': measure, 'state': state, 'limit': limit}
    if year is not None:
        params['year'] = year
    return get('/tracts', params=params)


def get_tract_profile(geoid):
    return get(f'/tracts/{geoid}')
