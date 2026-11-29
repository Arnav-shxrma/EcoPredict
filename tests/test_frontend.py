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


CHARTS = ("growthChart", "impactChart", "dayZeroChart", "expTrajectoryChart", "expYoyChart", "cmpBarChart",
          "cmpZoneChart")
INSIGHT_CHARTS = ("insExtentChart", "insGbifChart", "insShareChart", "insScenarioChart")


def test_every_chart_card_has_an_enlarge_button():
    canvases = set(re.findall(r'<canvas id="([A-Za-z]+Chart)"', HTML)) - {"chartModalCanvas"}
    assert canvases == set(CHARTS)
    for canvas in canvases:
        assert f'data-enlarge="{canvas}"' in HTML, canvas
    assert 'data-enlarge="${id}"' in HTML  # the generated Insights Lab cards


@pytest.mark.parametrize("canvas", CHARTS)
def test_every_chart_has_a_theory_box_directly_below(canvas):
    pattern = rf'<canvas id="{canvas}"></canvas></div>\s*<div id="{canvas}Theory" class="theory"></div>'
    assert re.search(pattern, HTML)


@pytest.mark.parametrize("canvas", INSIGHT_CHARTS)
def test_every_insight_chart_is_generated_with_a_theory_box(canvas):
    assert f'["{canvas}", ' in HTML
    assert '<canvas id="${id}"></canvas></div><div id="${id}Theory" class="theory"></div>' in HTML


@pytest.mark.parametrize("canvas", CHARTS + INSIGHT_CHARTS)
def test_every_chart_passes_its_theory_to_draw_chart(canvas):
    # drawChart(key, canvasId, title, build, theory) fills the box under the chart and in the enlarged view.
    assert re.search(rf'drawChart\("[A-Za-z]+", "{canvas}"', HTML)
    assert '$(`${canvasId}Theory`).innerHTML = theoryHtml(theory);' in HTML
    assert '$("chartModalTheory").innerHTML = theoryHtml(entry.theory);' in HTML and 'id="chartModalTheory"' in HTML


@pytest.mark.parametrize("legend", [
    "Solid line = 2015–2025 (survey figures + estimates)", "Dashed line = forecast to 2050 if nothing is done",
    "Dots = official survey figure as published", "Solid line = water Kikar uses each year",
    "Red bar = water Kikar uses in a year", "Change per year (%): red = growing, green = shrinking",
])
def test_plain_english_legends(legend):
    assert legend in HTML


def test_provenance_badge_in_panels():
    assert "function provenanceBadge" in HTML
    for label in ("Observed", "Estimated / gap filled", "Zero: no records"):
        assert label in HTML
    assert HTML.count("${provenanceBadge(") >= 3


def test_dark_mode_insight_titles_are_readable():
    assert "html.dark .ins-panel h3{color:#e2e8f0}" in HTML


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
