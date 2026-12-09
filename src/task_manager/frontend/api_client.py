import requests
import os
# API Configuration

DEFAULT_API_URL = 'https://localhost:8000'
timeout_seconds = 10

class ApiError(Exception):
    pass

def base_url():
    '''API Address from the API URL environment variable'''
    return os.environ.get('API_URL', DEFAULT_API_URL).rstrip('/')

def error_detail(response):
    '''Pulls the FastAPI's {"details":..} message out of an error response.'''
    try:
        body = response.json()
    except ValueError:
        return response.text or response.reason
    if isinstance(body, dict) and 'details' in body:
        return body['details']
    return body

def get(path, params=None):
    url = f'{base_url()}{path}'
    try:
        response = requests.get(url, params=params, timeout=timeout_seconds)
    except requests.exceptions.RequestException as e:
        raise ApiError(f'Could not reach the API at {base_url()}. Is the backend running? (Check!)') from e
    if response.status_code >= 400:
        raise ApiError(f'API error {response.status_code}: {error_detail(response)}')
    try:
        return response.json()
    except ValueError as e:
        raise ApiError(f'API has returned a non-Json response from the {path}') from e

