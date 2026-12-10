from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.frontend import api_client

DASHBOARD_PATH = str(Path(__file__).resolve().parents[1] / 'src/frontend/app.py')

MEASURES = [
    {'code': 'insurance', 'name': 'Health Insurance Coverage', 'source': 'mastercard',
     'category': 'condition', 'unit': 'percent'},
    {'code': 'depression', 'name': 'Depression among adults', 'source': 'cdc_places',
     'category': 'outcome', 'unit': 'percent'},

]


def make_tracts(measure, n=30):
    return {
        'measure': measure,
        'count': n,
        'results': [
            {'geoid': f'131210{i:05d}', 'county_fips': '13121', 'value': 10.0 + i, 'year': 2023}
            for i in range(n)
        ],
    }


def fake_response(status_code=200, json_body=None, text=''):
    resp = Mock()
    resp.status_code = status_code
    resp.text = text
    resp.reason = 'Error'
    if json_body is None:
        resp.json.side_effect = ValueError('no json')
    else:
        resp.json.return_value = json_body
    return resp


# API CLIENT


def test_get_measures_success(monkeypatch):
    get = Mock(return_value=fake_response(json_body=MEASURES))
    monkeypatch.setattr(api_client.requests, 'get', get)
    assert api_client.get_measures() == MEASURES
    assert get.call_args.args[0].endswith('/measures')


def test_get_tracts_sends_params(monkeypatch):
    get = Mock(return_value=fake_response(json_body=make_tracts('depression', 2)))
    monkeypatch.setattr(api_client.requests, 'get', get)
    result = api_client.get_tracts('depression', state='GA', year=2023, limit=2)
    assert result['count'] == 2
    assert get.call_args.kwargs['params'] == {
        'state': 'GA', 'measure': 'depression', 'limit': 2, 'year': 2023,
    }


def test_get_tracts_omits_year_when_none(monkeypatch):
    get = Mock(return_value=fake_response(json_body=make_tracts('depression', 1)))
    monkeypatch.setattr(api_client.requests, 'get', get)
    api_client.get_tracts('depression')
    assert 'year' not in get.call_args.kwargs['params']


def test_api_url_from_env(monkeypatch):
    monkeypatch.setenv('API_URL', 'http://example.test:8000/')
    get = Mock(return_value=fake_response(json_body=[]))
    monkeypatch.setattr(api_client.requests, 'get', get)
    api_client.get_measures()
    assert get.call_args.args[0] == 'http://example.test:8000/measures'


def test_http_error_without_json(monkeypatch):
    response = fake_response(500, None, 'Internal Server Error')
    monkeypatch.setattr(api_client.requests, 'get', Mock(return_value=response))
    with pytest.raises(api_client.ApiError, match='500: Internal Server Error'):
        api_client.get_measures()


def test_non_json_success_raises(monkeypatch):
    response = fake_response(200, None, "<html>")
    monkeypatch.setattr(api_client.requests, 'get', Mock(return_value=response))
    with pytest.raises(api_client.ApiError, match='non-JSON'):
        api_client.get_measures()


# DASHBOARD


@pytest.fixture(autouse=True)
def clear_streamlit_cache():
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def live_api(monkeypatch):
    calls = []

    def get_tracts(measure, state='GA', year=None, limit=5000):
        calls.append(measure)
        return make_tracts(measure)

    monkeypatch.setattr(api_client, 'get_measures', lambda: MEASURES)
    monkeypatch.setattr(api_client, 'get_tracts', get_tracts)
    return calls


def run_app():
    return AppTest.from_file(DASHBOARD_PATH, default_timeout=30).run()


def test_app_renders_picker_chart_and_table(live_api):
    at = run_app()
    assert not at.exception
    assert at.selectbox[0].options == [
        'Health Insurance Coverage (condition)', 'Depression among adults (outcome)',
    ]
    assert len(at.get('plotly_chart')) == 1
    assert len(at.dataframe) == 1
    assert len(at.dataframe[0].value) == 30
    assert live_api == ['insurance']


def test_changing_measure_fetches_new_data(live_api):
    at = run_app()
    at.selectbox[0].set_value('depression').run()
    assert not at.exception
    assert live_api[-1] == 'depression'
    assert len(at.get('plotly_chart')) == 1


def test_lowest_toggle_rerenders(live_api):
    at = run_app()
    at.radio[0].set_value('Lowest').run()
    assert not at.exception
    assert len(at.get('plotly_chart')) == 1


def test_api_down_shows_error_not_crash(monkeypatch):
    def down():
        raise api_client.ApiError('Could not reach the API at http://localhost:8000.')

    monkeypatch.setattr(api_client, 'get_measures', down)
    at = run_app()
    assert not at.exception
    assert 'Could not reach the API' in at.error[0].value
    assert len(at.selectbox) == 0


def test_tracts_error_shows_message(monkeypatch):
    def bad_tracts(*args, **kwargs):
        raise api_client.ApiError('API error 500: boom')

    monkeypatch.setattr(api_client, 'get_measures', lambda: MEASURES)
    monkeypatch.setattr(api_client, 'get_tracts', bad_tracts)
    at = run_app()
    assert not at.exception
    assert 'API error 500: boom' in at.error[0].value


def test_no_measures_shows_warning(monkeypatch):
    monkeypatch.setattr(api_client, 'get_measures', lambda: [])
    at = run_app()
    assert not at.exception
    assert 'No measures' in at.warning[0].value


def test_connection_error(monkeypatch):
    get = Mock(side_effect=requests.exceptions.ConnectionError("offline"))
    monkeypatch.setattr(api_client.requests, "get", get)
    with pytest.raises(api_client.ApiError, match="Could not reach the API"):
        api_client.get_measures()


def test_http_error_detail(monkeypatch):
    response = fake_response(404, {"detail": "Unknown measure"})
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    with pytest.raises(api_client.ApiError, match="404: Unknown measure"):
        api_client.get_tracts("unknown")


# INSIGHT PAGES (src/frontend/pages/)

PAGES_DIR = Path(__file__).resolve().parents[1] / 'src/frontend/pages'

ALL_MEASURES = [
    {'code': code, 'name': name, 'source': source, 'category': category, 'unit': unit}
    for code, name, source, category, unit in [
        ('affordable_housing', 'Affordable Housing', 'mastercard', 'condition', 'percent'),
        ('internet_access', 'Internet Access', 'mastercard', 'condition', 'percent'),
        ('income_growth', 'Personal Income Growth', 'mastercard', 'control', 'percent'),
        ('gini', 'Gini Coefficient', 'mastercard', 'control', 'index'),
        ('female_above_poverty', 'Female Above Poverty', 'mastercard', 'control', 'percent'),
        ('diabetes', 'Diabetes among adults', 'cdc_places', 'outcome', 'percent'),
        ('depression', 'Depression among adults', 'cdc_places', 'outcome', 'percent'),
        ('heart_disease', 'Coronary heart disease among adults', 'cdc_places', 'outcome',
         'percent'),
    ]
]


def fake_tract_values(n=40):
    results = []
    for i in range(n):
        county = '13121' if i % 2 else '13089'
        results.append({'geoid': f'{county}{i:06d}', 'county_fips': county,
                        'population': 1000 + 10 * i, 'values': {
                            'affordable_housing': 60 + i % 30, 'internet_access': 70 + i * 0.5,
                            'income_growth': 10 + i % 7, 'gini': 40 + i % 9,
                            'female_above_poverty': 80 + i % 5,
                            'diabetes': 20 - i * 0.2, 'depression': 22 - i * 0.1 + i % 3,
                            'heart_disease': 8 - i * 0.05}})
    return {'state': 'GA', 'measures': [m['code'] for m in ALL_MEASURES], 'count': n,
            'results': results}


def fake_correlations():
    results = []
    for c in ['affordable_housing', 'internet_access']:
        for o in ['diabetes', 'depression', 'heart_disease']:
            r = -0.6 if c == 'internet_access' else 0.05
            results.append({'condition': c, 'outcome': o, 'n': 40, 'r': r,
                            'r_controlled': r / 2, 'r_weighted': r})
    return {'state': 'GA', 'controls': ['income_growth', 'gini', 'female_above_poverty'],
            'count': len(results), 'results': results}


def fake_priority(condition, outcome, state='GA', share=0.2, limit=100):
    return {'condition': condition, 'outcome': outcome, 'state': state, 'share': share,
            'count': 2, 'results': [
                {'geoid': '13121000001', 'county_fips': '13121', 'population': 1010,
                 'condition_value': 50.0, 'outcome_value': 25.0, 'condition_percentile': 0.05,
                 'outcome_percentile': 0.97, 'need_score': 1.92},
                {'geoid': '13089000002', 'county_fips': '13089', 'population': None,
                 'condition_value': 52.0, 'outcome_value': 24.0, 'condition_percentile': 0.1,
                 'outcome_percentile': 0.95, 'need_score': 1.85}]}


@pytest.fixture
def insights_api(monkeypatch):
    monkeypatch.setattr(api_client, 'get_measures', lambda: ALL_MEASURES)
    monkeypatch.setattr(api_client, 'get_tract_values',
                        lambda measures=None, state='GA': fake_tract_values())
    monkeypatch.setattr(api_client, 'get_correlations', lambda state='GA': fake_correlations())
    monkeypatch.setattr(api_client, 'get_priority', fake_priority)


@pytest.mark.parametrize('page', sorted(p.name for p in PAGES_DIR.glob('*.py')))
def test_insight_page_renders(insights_api, page):
    at = AppTest.from_file(str(PAGES_DIR / page), default_timeout=60).run()
    assert not at.exception, at.exception
    assert not at.error


@pytest.mark.parametrize('page', sorted(p.name for p in PAGES_DIR.glob('*.py')))
def test_insight_page_api_down(monkeypatch, page):
    def down(*args, **kwargs):
        raise api_client.ApiError('Could not reach the API at http://localhost:8000.')

    monkeypatch.setattr(api_client, 'get_measures', down)
    at = AppTest.from_file(str(PAGES_DIR / page), default_timeout=60).run()
    assert not at.exception
    assert 'Could not reach the API' in at.error[0].value


def test_get_tract_values_params(monkeypatch):
    get = Mock(return_value=fake_response(json_body=fake_tract_values(1)))
    monkeypatch.setattr(api_client.requests, 'get', get)
    api_client.get_tract_values(['diabetes', 'gini'])
    assert get.call_args.args[0].endswith('/tract-values')
    assert get.call_args.kwargs['params'] == {'state': 'GA', 'measures': 'diabetes,gini'}
    api_client.get_tract_values()
    assert 'measures' not in get.call_args.kwargs['params']


def test_get_correlations_and_priority(monkeypatch):
    get = Mock(return_value=fake_response(json_body={'results': []}))
    monkeypatch.setattr(api_client.requests, 'get', get)
    api_client.get_correlations()
    assert get.call_args.args[0].endswith('/correlations')
    api_client.get_priority('internet_access', 'diabetes', share=0.1, limit=5)
    assert get.call_args.kwargs['params'] == {
        'condition': 'internet_access', 'outcome': 'diabetes', 'state': 'GA',
        'share': 0.1, 'limit': 5}


def test_describe_and_helpers():
    from src.frontend import insights

    housing = {'name': 'Affordable Housing'}
    diabetes = {'name': 'Diabetes among adults'}
    assert 'no clear link' in insights.describe(0.05, housing, diabetes)
    assert 'strong link' in insights.describe(-0.6, housing, diabetes)
    assert 'lower diabetes' in insights.describe(-0.6, housing, diabetes)
    assert 'moderate' in insights.describe(0.35, housing, diabetes)
    assert 'weak' in insights.describe(0.2, housing, diabetes)
    assert 'Not enough' in insights.describe(None, housing, diabetes)
