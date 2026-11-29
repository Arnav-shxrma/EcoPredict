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


CHARTS = ("nationalChart", "benefitChart", "costChart", "growthChart", "dayZeroChart", "expTrajectoryChart",
          "expYoyChart", "cmpBarChart", "cmpZoneChart")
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
    "Solid line = 2015–2025 (surveys, gaps filled)", "Dashed line = forecast to 2050 if nothing is done",
    "Dots = official survey figure as published", "Solid line = water Kikar uses each year",
    "Red bar = water Kikar uses in a year", "Change per year (%): red = growing, green = shrinking",
    "Red line = Kikar water use if uncontrolled", "Grey line = water use on the slower forecast",
    "Blue line = spare groundwater each year", "Dark green = 2025", "Light green = 2050 forecast",
    "Dark red = water 2025", "Dark orange = plant loss 2025",
])
def test_plain_english_legends(legend):
    assert legend in HTML


def test_provenance_badge_in_panels():
    assert "function provenanceBadge" in HTML
    for label in ("Observed", "Gap filled", "Zero: no records"):
        assert label in HTML
    assert HTML.count("${provenanceBadge(") >= 3


def test_dark_mode_insight_titles_are_readable():
    assert "html.dark .ins-panel h3{color:#e2e8f0}" in HTML


# Internal API codes that contain the word; they are compared against, never shown.
CODES = r"estimate_no_trend|proxy_estimate|estimate_held_flat|not_assessed_estimate_only|estimate:|\"estimate\""


def test_no_estimated_labels_anywhere_on_the_page():
    assert not re.findall(r".{0,60}estimat.{0,40}", re.sub(CODES, "", HTML), flags=re.I)
    for code in ("interpolated", "proxy_estimate", "estimate_no_trend", "computed"):
        assert re.search(rf'\b{code}: ""', HTML), code
    assert 'interpolated_from_verified: ["", "amber"]' in HTML
    assert 'const badge = (text, tone = "slate") => !text ? "" :' in HTML  # an empty label draws no badge


def test_api_display_text_has_no_estimated_labels(client, store):
    shown = []
    for region in store.regions:
        for year in (2022, 2050):
            results = client.post("/api/predict", json={"state": region, "year": year}).json()["results"]
            shown += [v for r in results.values() for v in (r["model_used"], r["note"], r["methodology"]) if v]
    growth = client.get("/api/kikar-growth").json()
    shown += [r["evidence"] for r in [growth["all_india"], *growth["states"]]]
    day = client.get("/api/day-zero").json()
    method = day["methodology_and_caveats"]
    shown += [method["headline_warning"], *method["caveats"], day["all_india"]["coverage_note"],
              day["all_india"]["uncontrolled_spread"]["assumption"], store.metadata["comparability_warning"]]
    assert not [text for text in shown if re.search("estimat", text, re.I)]


def test_invaded_area_never_shows_a_status():
    assert 'const statusFor = (parameter, status) => parameter === "prosopis_invaded_extent_sq_km" ? "" : label(status);' in HTML
    assert '$("kpiCagrSub").textContent = "";' in HTML and 'const status = parameter === AREA ? "" : label(item.status);' in HTML
    for use in ("statusFor(pid, p.status)", "statusFor(paramId, t.status)", "statusFor(paramId, s.target_status)",
                "statusFor(paramId, r.status)"):
        assert use in HTML, use
    assert "label(s.growth_status)" not in HTML and "growthGaps" not in HTML


def test_exports_carry_no_status_column():
    exports = HTML[HTML.index("function chartImage"):HTML.index("function downloadCsvRows")]
    assert "Status" not in exports and ".status" not in exports.replace("day_zero_status", "")
    assert "compress: true" in exports and '"image/jpeg"' in exports


@pytest.mark.parametrize("element", ["chatWidget", "chatToggle", "chatPanel", "chatClose", "chatLog", "chatChips",
                                     "chatForm", "chatInput", "chatSend"])
def test_chat_widget_is_present(element):
    assert f'id="{element}"' in HTML


def test_chat_widget_behaviour():
    assert re.search(r'id="chatPanel" role="dialog"[^>]*class="hidden ', HTML)  # starts closed
    for starter in ("What is All-India Day Zero?", "Explain the scale & units", "How does the Project Simulator work?",
                    "Compare Rajasthan vs Gujarat"):
        assert f'"{starter}"' in HTML
    assert 'api("/chat"' in HTML and "suggested_followups" in HTML and "setupChat();" in HTML
    body = HTML[HTML.index("function addChatMessage"):HTML.index("function setChatChips")]
    assert "innerHTML" not in body and "createTextNode" in body  # answers are never parsed as markup
    assert "html.dark .chat-bot" in HTML


def test_all_india_day_zero_is_shown_with_the_selected_state():
    for needle in ('id="stateDayZeroHero"', 'id="nationalDayZeroHero"', "All-India Day Zero · uncontrolled spread",
                   "renderDayZeroHero();", "renderNationalChart();", "Years to Day Zero", "Kikar water use now",
                   "Spare groundwater used"):
        assert needle in HTML, needle
    assert HTML.index('id="nationalDayZeroHero"') < HTML.index('id="growthChart"')


def test_phone_layout_rules():
    assert "@media (max-width:767px){header{position:static!important}}" in HTML
    assert "function fitForPhone" in HTML and HTML.count("fitForPhone(config)") == 3
    assert 'aria-label="EcoPredict Assistant"' in HTML and '<span class="hidden sm:inline"> EcoPredict Assistant</span>' in HTML
