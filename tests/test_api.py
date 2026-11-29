"""Endpoint behaviour, input validation and forecast caching."""
import pytest

from app.forecasting import model as M

MODELS = ["ensemble", "holt", "ridge", "random_forest"]
PROJECTS = ["none", "solar_park", "afforestation", "watershed", "industrial", "smart_agri"]
PREDICT_KEYS = {"state", "zone", "year", "is_historical", "historical_range", "model_type",
                "project_type", "project_scale", "results"}
RESULT_KEYS = {"name", "category", "domain", "unit", "value", "baseline_2015", "latest_historical_2025",
               "cagr_2015_2025_pct", "change_vs_2025_pct", "type", "model_used", "r2_score",
               "methodology", "source", "confidence_range", "project_delta"}
RANKING_KEYS = {"state", "zone", "year", "value", "unit", "type", "cagr_2015_2025_pct"}


def predict(client, **overrides):
    return client.post("/api/predict", json={"state": "Punjab", "year": 2030, **overrides})


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert (body["states"], body["rows"]) == (28, 308)


def test_states(client):
    response = client.get("/api/states")
    assert response.status_code == 200
    body = response.json()
    assert len(body["states"]) == len(body["state_zones"]) == 28
    assert body["historical_years"] == [2015, 2025]


@pytest.mark.parametrize("year", [2020, 2030, 2050])
def test_predict_contract(client, year):
    response = predict(client, year=year)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == PREDICT_KEYS
    assert len(body["results"]) == 22
    for result in body["results"].values():
        assert set(result) == RESULT_KEYS
        if year > 2025:
            low, high = result["confidence_range"]
            assert low <= result["value"] <= high


@pytest.mark.parametrize("model_type", MODELS)
def test_predict_accepts_every_model(client, model_type):
    response = predict(client, model_type=model_type)
    assert response.status_code == 200
    assert response.json()["model_type"] == model_type


@pytest.mark.parametrize("project_type", PROJECTS + [None])
def test_predict_accepts_every_project(client, project_type):
    assert predict(client, project_type=project_type, project_scale_mw_or_ha=10).status_code == 200


@pytest.mark.parametrize("field,value", [
    ("model_type", "banana"), ("model_type", ""), ("model_type", "Ensemble"), ("model_type", None),
    ("project_type", "banana"), ("project_type", ""), ("project_type", "Solar_Park"),
])
def test_predict_rejects_unknown_types(client, field, value):
    response = predict(client, **{field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize("url", [
    "/api/state-comparison?year=2025",
    "/api/parameter-trend?state=Punjab&parameter=pm25_concentration",
    "/api/health-index?year=2025",
])
def test_query_endpoints_reject_unknown_model_type(client, url):
    response = client.get(url + "&model_type=banana")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "model_type"]


def test_unknown_state_is_still_400(client):
    assert predict(client, state="Atlantis").status_code == 400


@pytest.mark.parametrize("year,kind", [(2025, "Historical"), (2030, "Predicted")])
def test_state_comparison(client, year, kind):
    response = client.get("/api/state-comparison", params={"parameter": "pm25_concentration", "year": year})
    assert response.status_code == 200
    rankings = response.json()["rankings"]
    assert len(rankings) == 28
    assert all(set(row) == RANKING_KEYS and row["type"] == kind for row in rankings)
    values = [row["value"] for row in rankings]
    assert values == sorted(values, reverse=True)


def test_state_comparison_unknown_parameter_is_400(client):
    assert client.get("/api/state-comparison", params={"parameter": "banana"}).status_code == 400


def test_state_comparison_does_not_refit_on_later_requests(client):
    M._fit_series.cache_clear()
    query = {"parameter": "pm25_concentration", "year": 2030, "model_type": "ensemble"}
    first = client.get("/api/state-comparison", params=query).json()
    fits = M._fit_series.cache_info().misses
    assert fits == 28 * 22

    assert client.get("/api/state-comparison", params=query).json() == first
    for change in ({"parameter": "carbon_emissions"}, {"year": 2050}, {"model_type": "ridge"}):
        assert client.get("/api/state-comparison", params={**query, **change}).status_code == 200
    assert M._fit_series.cache_info().misses == fits
