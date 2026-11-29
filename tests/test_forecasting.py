"""2050 forecasts for every region and model, and the two back-tests."""
import math

import pytest

from app.forecasting import backtest as bt
from app.forecasting import model as M

EXTENT = "prosopis_invaded_extent_sq_km"
MODELS = ["ensemble", "holt", "ridge", "random_forest"]
METHODS = {"naive", *MODELS}


@pytest.mark.parametrize("model_type", MODELS)
def test_every_region_forecasts_to_2050(store, model_type):
    for region in store.regions:
        path = M.extent_forecast(store, region, model_type)
        assert list(path) == list(range(2026, 2051)), region
        limit = store.area_limit(region)
        for item in path.values():
            low, high = item["range"]
            assert math.isfinite(item["value"]) and 0 <= item["value"] <= limit, (region, item)
            assert 0 <= low <= item["value"] <= high + 1e-6, (region, item)


@pytest.mark.parametrize("model_type", MODELS)
def test_no_runaway_extrapolation(store, model_type):
    for region in store.measured_states + [store.national]:
        series = store.series(region, EXTENT)
        assert M.extent_forecast(store, region, model_type)[2050]["value"] < 2 * max(series.values()), region


def test_measured_states_are_fitted_and_others_held_flat(store):
    for region in store.states:
        path = M.extent_forecast(store, region, "ensemble")
        values = {round(item["value"], 9) for item in path.values()}
        statuses = {item["status"] for item in path.values()}
        data_class = store.data_class(region)
        if data_class == "measured":
            assert statuses == {"forecast"}
        else:
            assert len(values) == 1 and values == {round(store.series(region, EXTENT)[2025], 9)}
            assert statuses == {"estimate_held_flat" if data_class == "estimate" else "ecological_zero"}


def test_all_india_forecast_is_the_sum_of_measured_states(store):
    national = M.extent_forecast(store, store.national, "holt")
    for year in (2026, 2040, 2050):
        total = sum(M.extent_forecast(store, s, "holt")[year]["value"] for s in store.measured_states)
        assert national[year]["value"] == pytest.approx(total)


def test_forecast_needs_consecutive_years():
    for series in ({2019: 1.0, 2021: 2.0, 2023: 3.0}, {2024: 1.0, 2025: 2.0}):
        with pytest.raises(ValueError):
            M.forecast_values(series, "ensemble")


def test_damping_bounds_a_straight_trend():
    series = {year: 100.0 + 10 * (year - 2015) for year in range(2015, 2026)}
    path = M.forecast_values(series, "ridge")
    # 25 further years at under 10 a year, damped by 0.9 per year, add less than 9 years' worth of change.
    assert 200 < path[2050][0] < 200 + 9 * 10


@pytest.mark.parametrize("model_type", MODELS)
def test_derived_parameters_follow_the_forecast_area(client, model_type):
    body = client.post("/api/predict", json={"state": "Rajasthan", "year": 2050, "model_type": model_type}).json()
    results = body["results"]
    area = results[EXTENT]["value"]
    assert results[EXTENT]["measurement_type"] == "model_forecast"
    assert results["prosopis_water_consumption_bcm_yr"]["value"] == pytest.approx(area * 1241 / 1e6)
    assert results["prosopis_carbon_stock_tonnes_c"]["value"] == pytest.approx(area * 3200)


def test_backtest_runs_for_every_region(client, store):
    for region in store.regions:
        response = client.get(f"/api/backtest?state={region}")
        assert response.status_code == 200, region
        body = response.json()
        assert set(body["mape_pct"]) == METHODS and set(body["series_rolling"]["mape_pct"]) == METHODS
        if store.data_class(region) == "measured":
            assert body["status"] in ("tested", "series_only")
            assert body["series_rolling"]["n_points"] == 21
            assert all(v is not None and v >= 0 for v in body["series_rolling"]["mape_pct"].values())
        else:
            assert body["status"] == "not_testable_constant_series" and body["reason"]
            assert all(v is None for v in body["mape_pct"].values())


def test_survey_holdout_scores_only_later_official_figures(store):
    report = bt.backtest(store, "All-India")
    points = report["survey_holdout"]["points"]
    assert report["status"] == "tested" and report["survey_holdout"]["n_points"] == len(points) == 8
    assert {p["state"] for p in points} == {"Andhra Pradesh", "Gujarat", "Haryana", "Rajasthan"}
    assert all(p["year"] > p["origin"] and p["year"] in (2021, 2023) for p in points)
    assert "gap-filled" in report["warning"]


def test_survey_holdout_does_not_see_later_figures(store, monkeypatch):
    before = bt._survey_points(store, "Rajasthan")
    published = store.classes["Rajasthan"]["published_extent_sq_km"]
    monkeypatch.setitem(published, "2023", 99999.0)
    after = bt._survey_points(store, "Rajasthan")
    assert [p["predicted"] for p in after] == [p["predicted"] for p in before]
    assert after[-1]["actual"] != before[-1]["actual"]
