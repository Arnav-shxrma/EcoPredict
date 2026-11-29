"""Endpoint behaviour on the Kikar dataset: contracts, null handling, validation and caching."""
import pytest

from app import main

MODELS = ["ensemble", "holt", "ridge", "random_forest"]
PROJECTS = ["none", "solar_park", "afforestation", "watershed", "industrial", "smart_agri"]
PREDICT_KEYS = {"state", "zone", "year", "is_historical", "historical_range", "model_type",
                "project_type", "project_scale", "project_effect_status", "results"}
EXTENT = "prosopis_invaded_extent_sq_km"


def predict(client, **overrides):
    return client.post("/api/predict", json={"state": "Rajasthan", "year": 2030, **overrides})


def test_health_and_states(client):
    body = client.get("/api/health").json()
    assert (body["status"], body["states"], body["rows"]) == ("ok", 28, 29 * 11 * 9)
    states = client.get("/api/states").json()
    assert len(states["states"]) == len(states["state_zones"]) == 28
    assert states["national_region"] == "All-India" and states["historical_years"] == [2015, 2025]


@pytest.mark.parametrize("year", [2015, 2023, 2025, 2026, 2050])
def test_every_region_predicts_without_errors(client, store, year):
    for region in store.regions:
        response = predict(client, state=region, year=year)
        assert response.status_code == 200, (region, response.text[:300])
        body = response.json()
        assert set(body) == PREDICT_KEYS and len(body["results"]) == 9
        for result in body["results"].values():
            if result["value"] is None:
                assert result["status"] not in ("reported", "derived", "projected")
            else:
                assert result["measurement_type"] != "not_reported"
            assert result["low_sample_warning"] == (result["n_observed_years"] < 4)


def test_recorded_years_return_dataset_values_and_gaps(client):
    observed = predict(client, year=2023).json()["results"]
    assert observed[EXTENT]["value"] == 642.73 and observed[EXTENT]["measurement_type"] == "observed"
    assert observed[EXTENT]["source_url"].startswith("http")
    gap = predict(client, year=2022).json()["results"][EXTENT]
    assert gap["value"] is None and gap["status"] == "not_reported"


def test_2050_projection_is_supported_and_flagged(client):
    haryana = predict(client, state="Haryana", year=2050).json()["results"][EXTENT]
    assert haryana["status"] == "projected" and haryana["value"] > 61.3
    assert haryana["low_sample_warning"] and haryana["n_observed_years"] == 3
    assert haryana["comparability_warning"]
    rajasthan = predict(client, year=2050).json()["results"][EXTENT]
    assert rajasthan["value"] is None and rajasthan["status"] == "extrapolation_exceeds_state_area"
    punjab = predict(client, state="Punjab", year=2050).json()["results"][EXTENT]
    assert punjab["value"] is None and punjab["status"] == "insufficient_data"
    goa = predict(client, state="Goa", year=2050).json()["results"][EXTENT]
    assert goa["value"] is None and goa["status"] == "not_reported"


@pytest.mark.parametrize("model_type", MODELS)
def test_predict_accepts_every_model_and_states_it_was_not_fitted(client, model_type):
    result = predict(client, model_type=model_type).json()["results"][EXTENT]
    assert f"'{model_type}' not fitted" in result["model_used"]


@pytest.mark.parametrize("field,value", [
    ("model_type", "banana"), ("model_type", ""), ("model_type", "Ensemble"), ("model_type", None),
    ("project_type", "banana"), ("project_type", ""), ("project_type", "Solar_Park"),
])
def test_predict_rejects_unknown_types(client, field, value):
    response = predict(client, **{field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize("url", [
    "/api/state-comparison?year=2023",
    f"/api/parameter-trend?state=Rajasthan&parameter={EXTENT}",
])
def test_query_endpoints_reject_unknown_model_type(client, url):
    response = client.get(url + "&model_type=banana")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "model_type"]


def test_unknown_names(client):
    assert predict(client, state="Atlantis").status_code == 400
    assert client.get("/api/history/Atlantis").status_code == 404
    assert client.get("/api/backtest?state=Atlantis").status_code == 404
    assert client.get("/api/state-comparison?parameter=pm25_concentration").status_code == 400
    assert client.get("/api/parameter-trend?state=Goa&parameter=pm25_concentration").status_code == 400


def test_history_keeps_nulls(client):
    history = client.get("/api/history/rajasthan").json()
    assert [row["year"] for row in history] == list(range(2015, 2026))
    by_year = {row["year"]: row for row in history}
    assert by_year[2019][EXTENT] == 162 and by_year[2018][EXTENT] is None
    assert by_year[2018]["details"][EXTENT]["status"] == "not_reported"


def test_parameter_trend_handles_gaps(client):
    body = client.get(f"/api/parameter-trend?state=Haryana&parameter={EXTENT}&end_year=2050").json()
    assert len(body["trajectory"]) == 36 and body["summary"]["target_status"] == "projected"
    assert all(point["yoy_pct"] is None for point in body["trajectory"] if point["year"] <= 2025)
    gbif = client.get("/api/parameter-trend?state=Goa&parameter=prosopis_gbif_occurrences&end_year=2030").json()
    assert gbif["sampling_effort_bias_warning"] and gbif["summary"]["target_status"] == "not_forecast_effort_biased"


@pytest.mark.parametrize("year", [2023, 2050])
def test_state_comparison_ranks_values_then_lists_gaps(client, store, year):
    for parameter in store.metadata["parameters"]:
        body = client.get(f"/api/state-comparison?parameter={parameter}&year={year}").json()
        values = [row["value"] for row in body["rankings"]]
        reported = [v for v in values if v is not None]
        assert len(values) == 28 and values == reported + [None] * (28 - len(reported))
        assert reported == sorted(reported, reverse=True) and body["reported_states"] == len(reported)
        assert body["all_india"]["state"] == "All-India"


def test_state_comparison_is_cached(client):
    main._comparison.cache_clear()
    url = "/api/state-comparison?year=2040"
    first = client.get(url).json()
    assert client.get(url).json() == first
    info = main._comparison.cache_info()
    assert (info.hits, info.misses) == (1, 1)


def test_kikar_growth_endpoint(client):
    body = client.get("/api/kikar-growth").json()
    states = {s["state"]: s for s in body["states"]}
    assert len(states) == 28
    rajasthan = states["Rajasthan"]
    assert rajasthan["survey_years"] == [2019, 2021, 2023] and rajasthan["growth_status"] == "computed"
    assert rajasthan["cagr_pct"] == pytest.approx(((642.73 / 162) ** 0.25 - 1) * 100)
    water = rajasthan["negative_impacts"]["prosopis_water_consumption_bcm_yr"]
    assert water["basis"] == "coefficient_scaled" and water["value"] == pytest.approx(642.73 * 1241 / 1e6, rel=1e-5)
    assert rajasthan["negative_impacts"]["native_species_richness_loss_pct"]["value"] == 78
    punjab, goa = states["Punjab"], states["Goa"]
    assert punjab["growth_status"] == "insufficient_data" and punjab["cagr_pct"] is None
    assert goa["growth_status"] == "not_reported" and goa["abs_change_sq_km_yr"] is None
    assert goa["positive_impacts"]["prosopis_carbon_stock_tonnes_c"]["value"] is None
    national = body["all_india"]
    assert national["comparable_states"] == ["Haryana", "Rajasthan"]
    assert national["end_extent_sq_km"] == pytest.approx(61.30 + 642.73)
    assert "not a national total" in national["coverage_note"]


def test_day_zero_endpoint(client):
    body = client.get("/api/day-zero").json()
    assert len(body["states"]) == 28 and body["all_india"]["state"] == "All-India"
    assert "unreliable" in body["methodology_and_caveats"]["headline_warning"]
    states = {s["state"]: s for s in body["states"]}
    assert states["Rajasthan"]["day_zero_status"] == "projected"
    assert states["Rajasthan"]["day_zero_year"] == states["Rajasthan"]["base_year"] + states["Rajasthan"]["years_to_day_zero"]
    assert states["Rajasthan"]["no_remaining_buffer"] and states["Rajasthan"]["cgwb_assessment_year"] == 2024
    assert states["Gujarat"]["day_zero_status"] == "not_projected_non_increasing_kikar"
    for name in ("Punjab", "Goa"):
        assert states[name]["day_zero_status"] == "insufficient_data"
        assert states[name]["years_to_day_zero"] is None and states[name]["day_zero_year"] is None
    national = body["all_india"]
    assert national["annual_extractable_gw_bcm"] == 406.194
    assert national["r_avail_bcm"] == pytest.approx(406.194 - 245.646)
    assert national["comparable_states"] == ["Haryana", "Rajasthan"]


def test_sources_endpoint(client):
    sources = client.get("/api/sources").json()["sources"]
    assert len({s["source_id"] for s in sources}) == len(sources)
    assert all(s["url"].startswith("http") for s in sources)
    by_id = {s["source_id"]: s for s in sources}
    assert by_id["isfr2021"]["measurement_types"] == ["observed"]
    assert "peer_reviewed_coefficient" in by_id["shiferaw2021"]["measurement_types"]
    assert by_id["rbi_hsis_t107"]["measurement_types"] == ["observed"]


def test_backtest_reports_insufficient_data(client, store):
    for state in store.regions:
        body = client.get(f"/api/backtest?state={state}").json()
        assert body["status"] == "insufficient_data" or state == "All-India"
        assert set(body["mape_pct"]) == {"naive", *MODELS}


def test_health_index_is_retired(client):
    assert client.get("/api/health-index").status_code == 410
