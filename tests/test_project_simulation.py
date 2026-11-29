"""Project simulations may change forecasts, never observed history."""
import pytest

from app.forecasting import model as M

STATE = "Punjab"
PROJECTS = sorted(M.PROJECT_MODIFIERS)


@pytest.mark.parametrize("project", PROJECTS)
def test_historical_values_are_unchanged_by_projects(project, df, metadata):
    before = df.copy(deep=True)
    for _, observed in df[df.state == STATE].iterrows():
        results, is_historical, _ = M.predict_parameters(
            df, STATE, int(observed.year), metadata, project_type=project, project_scale=100_000.0
        )
        assert is_historical
        for pid, result in results.items():
            assert result["value"] == pytest.approx(observed[pid], abs=0.005), (project, observed.year, pid)
            assert result["project_delta"] == 0.0
            assert result["type"] == "Historical"
    assert df.equals(before)


@pytest.mark.parametrize("project", PROJECTS)
def test_projects_still_apply_to_forecast_years(project, df, metadata):
    base, _, _ = M.predict_parameters(df, STATE, 2030, metadata)
    simulated, is_historical, _ = M.predict_parameters(
        df, STATE, 2030, metadata, project_type=project, project_scale=250.0
    )
    assert not is_historical
    for pid, coefficient in M.PROJECT_MODIFIERS[project].items():
        assert simulated[pid]["project_delta"] == round(coefficient * 250.0, 2)
    assert any(simulated[p]["value"] != base[p]["value"] for p in M.PROJECT_MODIFIERS[project])


def test_api_returns_observed_values_for_a_historical_year_with_a_project(client):
    observed = next(r for r in client.get(f"/api/history/{STATE}").json() if r["year"] == 2020)
    response = client.post("/api/predict", json={
        "state": STATE, "year": 2020, "project_type": "solar_park", "project_scale_mw_or_ha": 1000,
    })
    assert response.status_code == 200
    renewable = response.json()["results"]["renewable_energy_generation"]
    assert renewable["value"] == pytest.approx(observed["renewable_energy_generation"], abs=0.005)
    assert renewable["project_delta"] == 0.0
