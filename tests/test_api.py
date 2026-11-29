"""Endpoint behaviour on the Kikar dataset: contracts, null handling, validation and caching."""
import pytest

from app import main
from app.forecasting.model import MODEL_LABELS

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


def test_dataset_years_return_modelled_values_beside_official_figures(client):
    survey = predict(client, year=2023).json()["results"][EXTENT]
    assert survey["reported_value"] == 642.73 and survey["value"] < 642.73
    assert survey["measurement_type"] == "derived_from_verified" and survey["source_url"].startswith("http")
    gap = predict(client, year=2022).json()["results"][EXTENT]
    assert gap["value"] > 0 and gap["reported_value"] is None
    assert gap["measurement_type"] == "interpolated_from_verified"
    observed = predict(client, year=2019).json()["results"][EXTENT]
    assert observed["value"] == 162 and observed["measurement_type"] == "observed"


def test_2050_forecast_is_supported_and_flagged(client):
    haryana = predict(client, state="Haryana", year=2050).json()["results"][EXTENT]
    assert haryana["status"] == "forecast" and haryana["value"] >= 0
    assert haryana["low_sample_warning"] and haryana["n_observed_years"] == 3
    assert haryana["comparability_warning"] and haryana["latest_observed_value"] == 61.3
    punjab = predict(client, state="Punjab", year=2050).json()["results"][EXTENT]
    assert punjab["status"] == "forecast" and punjab["n_observed_years"] == 1
    bihar = predict(client, state="Bihar", year=2050).json()["results"][EXTENT]
    assert bihar["status"] == "estimate_held_flat" and bihar["value_low"] == 0 < bihar["value"] < bihar["value_high"]
    goa = predict(client, state="Goa", year=2050).json()["results"][EXTENT]
    assert goa["value"] == 0 and goa["status"] == "ecological_zero" and goa["latest_observed_value"] is None


@pytest.mark.parametrize("model_type", MODELS)
def test_predict_uses_the_requested_model(client, model_type):
    result = predict(client, model_type=model_type).json()["results"][EXTENT]
    assert result["model_used"].startswith(MODEL_LABELS[model_type])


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


def test_history_is_complete_for_modelled_parameters(client):
    history = client.get("/api/history/rajasthan").json()
    assert [row["year"] for row in history] == list(range(2015, 2026))
    by_year = {row["year"]: row for row in history}
    assert by_year[2019][EXTENT] == 162 and by_year[2018][EXTENT] > 0
    assert by_year[2018]["details"][EXTENT]["measurement_type"] == "interpolated_from_verified"
    assert by_year[2018]["prosopis_agroforestry_stem_stock_millions"] is None  # context parameter keeps its gap


def test_parameter_trend_reaches_2050(client):
    body = client.get(f"/api/parameter-trend?state=Haryana&parameter={EXTENT}&end_year=2050").json()
    assert len(body["trajectory"]) == 36 and body["summary"]["target_status"] == "forecast"
    assert all(point["value"] is not None for point in body["trajectory"])
    assert [p["reported_value"] for p in body["trajectory"] if p["reported_value"] is not None] == [54, 29, 61.3]
    assert body["provenance"]["null_pct"] == 0
    gbif = client.get("/api/parameter-trend?state=Goa&parameter=prosopis_gbif_occurrences&end_year=2030").json()
    assert gbif["sampling_effort_bias_warning"] and gbif["summary"]["target_status"] == "not_forecast_effort_biased"
    assert gbif["provenance"] is None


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


def test_kikar_growth_endpoint(client, store):
    body = client.get("/api/kikar-growth").json()
    states = {s["state"]: s for s in body["states"]}
    assert len(states) == 28
    rajasthan = states["Rajasthan"]
    assert rajasthan["survey_years"] == [2019, 2021, 2023] and rajasthan["growth_status"] == "computed"
    series = store.series("Rajasthan", EXTENT)
    assert rajasthan["cagr_pct"] == pytest.approx(((series[2025] / series[2015]) ** 0.1 - 1) * 100)
    water = rajasthan["negative_impacts"]["prosopis_water_consumption_bcm_yr"]
    assert water["value"] == pytest.approx(series[2025] * 1241 / 1e6, abs=1e-5)
    assert rajasthan["negative_impacts"]["native_species_richness_loss_pct"]["value"] == 78
    assert "prosopis_soil_erosion_tonnes_per_yr" in rajasthan["context_impacts"]
    assert states["Bihar"]["growth_status"] == "estimate_no_trend" and states["Bihar"]["cagr_pct"] is None
    goa = states["Goa"]
    assert goa["growth_status"] == "verified_zero" and goa["provenance"]["zero_pct"] == 100
    for record in [body["all_india"], *body["states"]]:
        share = record["provenance"]
        assert share["null_pct"] == 0 and share["total_values"] == 66
        parts = ("observed_pct", "derived_pct", "coefficient_pct", "interpolated_pct", "zero_pct")
        assert sum(share[k] for k in parts) == pytest.approx(100, abs=0.05)
    overall = body["provenance"]
    assert overall["total_values"] == sum(overall["counts"].values()) == 29 * 66
    national = body["all_india"]
    assert len(national["comparable_states"]) == 7 and "not a full national total" in national["coverage_note"]


def test_day_zero_endpoint(client):
    body = client.get("/api/day-zero").json()
    assert len(body["states"]) == 28 and body["all_india"]["state"] == "All-India"
    assert "unreliable" in body["methodology_and_caveats"]["headline_warning"]
    states = {s["state"]: s for s in body["states"]}
    rajasthan = states["Rajasthan"]
    assert rajasthan["day_zero_status"] == "projected" and rajasthan["cgwb_assessment_year"] == 2025
    assert rajasthan["day_zero_year"] == rajasthan["base_year"] + rajasthan["years_to_day_zero"]
    assert states["Gujarat"]["day_zero_status"] == "not_projected_non_increasing_kikar"
    assert states["Bihar"]["day_zero_status"] == "not_assessed_estimate_only"
    assert states["Goa"]["day_zero_status"] == "no_depletion_zero_kikar" and states["Goa"]["kikar_draw_bcm"] == 0
    national = body["all_india"]
    assert (national["annual_extractable_gw_bcm"], national["r_avail_bcm"]) == (407.75, 186.49)


def test_sources_endpoint(client):
    sources = client.get("/api/sources").json()["sources"]
    assert len({s["source_id"] for s in sources}) == len(sources)
    assert all(s["url"].startswith("http") for s in sources)
    by_id = {s["source_id"]: s for s in sources}
    assert by_id["isfr2021"]["measurement_types"] == ["observed"]
    assert "peer_reviewed_coefficient" in by_id["shiferaw2021"]["measurement_types"]
    assert by_id["gwra2025"]["measurement_types"] == ["observed"]
    assert by_id["mungi2025"]["measurement_types"] == ["derived_from_verified"]


def test_health_index_is_retired(client):
    assert client.get("/api/health-index").status_code == 410
