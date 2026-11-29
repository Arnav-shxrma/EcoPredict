"""Static sanity checks on the dashboard."""
import re
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parents[1] / "frontend" / "public" / "index.html").read_text(encoding="utf-8")


def test_dashboard_is_served(client):
    response = client.get("/")
    assert response.status_code == 200 and "Kikar" in response.text


@pytest.mark.parametrize("key", [
    "pm25", "pm10", "waste_generation", "renewable_energy", "carbon_emissions", "energy_consumption",
    "drought_vulnerability", "agricultural_productivity", "water_quality_index", "temperature_variation",
    "groundwater_recharge", "carbon_sequestration", "biodiversity_pressure", "soil_fertility",
])
def test_no_retired_parameter_keys(key):
    assert key not in HTML


@pytest.mark.parametrize("text", ["EMBEDDED_DB", "PARAM_META", "forecastSeriesLocal", "computeLocal", "PROJECT_MODIFIERS"])
def test_no_embedded_data_or_javascript_models(text):
    assert text not in HTML


@pytest.mark.parametrize("path", [
    "/health", "/states", "/parameters", "/predict", "/kikar-growth", "/day-zero", "/sources", "/parameter-trend",
    "/state-comparison",
])
def test_uses_live_endpoints(path):
    assert re.search(rf"api\([`\"']{path}|\$\{{base\}}{path}", HTML), path


def test_backend_address_and_offline_banner():
    assert "location.origin" in HTML and "http://localhost:8000/api" in HTML and 'id="errorBanner"' in HTML


def test_every_chart_card_has_an_enlarge_button():
    canvases = set(re.findall(r'<canvas id="([A-Za-z]+Chart)"', HTML)) - {"chartModalCanvas"}
    assert canvases == {"growthChart", "impactChart", "dayZeroChart", "expTrajectoryChart", "expYoyChart",
                        "cmpBarChart", "cmpZoneChart"}
    for canvas in canvases:
        assert f'data-enlarge="{canvas}"' in HTML, canvas
    assert 'data-enlarge="${id}"' in HTML  # the generated Insights Lab cards


def test_enlarge_modal_logic():
    for needle in ('id="chartModal"', 'id="chartModalClose"', "function openChartModal", "function closeChartModal",
                   'event.key === "Escape"', 'event.target.id === "chartModal"', "modalChart.destroy()",
                   "maintainAspectRatio: false"):
        assert needle in HTML, needle


@pytest.mark.parametrize("panel,text", [
    ("matrixPanel", "View 28-State Growth &amp; Impact Matrix"),
    ("balancePanel", "View Day Zero Water Balance &amp; Assumptions"),
    ("sourcesPanel", "View Verified Sources &amp; Citations"),
])
def test_panels_start_collapsed(panel, text):
    assert re.search(rf'data-panel="{panel}" aria-expanded="false"[^>]*>{re.escape(text)}<', HTML)
    assert re.search(rf'id="{panel}" class="hidden ', HTML)


def test_every_referenced_element_exists():
    referenced = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', HTML))
    created_at_runtime = {"insGrid"}
    missing = [i for i in referenced - created_at_runtime if f'id="{i}"' not in HTML and f'"{i}"' not in HTML.replace(f'$("{i}")', "")]
    assert not missing, missing
