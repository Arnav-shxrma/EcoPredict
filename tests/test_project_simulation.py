"""There are no verified Kikar project coefficients, so projects must not change any value."""
import pytest

PROJECTS = ["solar_park", "afforestation", "watershed", "industrial", "smart_agri"]


@pytest.mark.parametrize("project", PROJECTS)
@pytest.mark.parametrize("year", [2023, 2030])
def test_projects_change_nothing_and_say_so(client, project, year):
    body = {"state": "Haryana", "year": year}
    baseline = client.post("/api/predict", json=body).json()
    simulated = client.post("/api/predict", json={**body, "project_type": project, "project_scale_mw_or_ha": 1000}).json()
    assert simulated["results"] == baseline["results"]
    assert simulated["project_effect_status"] == "not_supported_no_verified_coefficients"
    assert all(r["project_delta"] == 0 for r in simulated["results"].values())


@pytest.mark.parametrize("project", ["none", None])
def test_no_project(client, project):
    response = client.post("/api/predict", json={"state": "Haryana", "year": 2030, "project_type": project})
    assert response.json()["project_effect_status"] == "no_project"
