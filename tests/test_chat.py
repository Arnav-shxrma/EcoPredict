"""The assistant: answers come from the live data, schemas are strict, and unknown questions are not guessed."""
import inspect
import math
import re

import pytest

from app import analytics, chat

KEYS = {"answer", "matched_topic", "referenced_entities", "suggested_followups"}
EXTENT = "prosopis_invaded_extent_sq_km"


def ask(client, message, **extra):
    response = client.post("/api/chat", json={"message": message, **extra})
    assert response.status_code == 200, (message, response.text)
    body = response.json()
    assert set(body) == KEYS and body["answer"] and len(body["suggested_followups"]) <= 4
    return body


def test_state_question_uses_live_numbers(client, store):
    body = ask(client, "How much Kikar area does Gujarat have?")
    assert body["matched_topic"] == "state_data" and body["referenced_entities"][0] == "Gujarat"
    assert f"{store.series('Gujarat', EXTENT)[2025]:,.1f}" in body["answer"]
    summary = ask(client, "Tell me about Rajasthan")
    assert summary["matched_topic"] == "state_summary"
    for fact in ("295.8", "147.11%", "0.93 BCM", "2065"):
        assert fact in summary["answer"], fact


@pytest.mark.parametrize("question,fragment", [
    ("2050 forecast for Rajasthan", "in 2050"),
    ("growth rate in Rajasthan", "+4.72% a year"),
    ("carbon stock in Rajasthan", "946,490 tonnes C"),
    ("biomass in Rajasthan", "1,656,358 tonnes"),
    ("native species loss in Rajasthan", "78.0%"),
    ("groundwater extraction in Rajasthan", "17.10 BCM"),
])
def test_each_state_measure(client, question, fragment):
    body = ask(client, question)
    assert body["matched_topic"] == "state_data" and fragment in body["answer"], body["answer"]


def test_every_region_gets_a_summary(client, store):
    for region in store.regions:
        body = ask(client, f"Tell me about {region}")
        assert body["matched_topic"] == "state_summary" and region in body["referenced_entities"], region
        assert not re.search(r"\bNone\b|\bnan\b", body["answer"]), (region, body["answer"])


@pytest.mark.parametrize("question", [
    "What is All-India Day Zero?", "day zero", "When will India run out of water?",
])
def test_all_india_day_zero(client, store, question):
    spread = analytics.day_zero_report(store)["all_india"]["uncontrolled_spread"]
    body = ask(client, question)
    assert body["matched_topic"] == "national_day_zero" and "All-India" in body["referenced_entities"]
    for fact in (str(spread["day_zero_year"]), f"{spread['years_to_day_zero']} years", "1.25 BCM", "186.49 BCM",
                 "extreme assumption", "no date"):
        assert fact in body["answer"], fact


def test_state_day_zero_and_method(client):
    rajasthan = ask(client, "What is the Day Zero for Rajasthan?")
    assert rajasthan["matched_topic"] == "state_day_zero" and "2065" in rajasthan["answer"]
    unmapped = ask(client, "What is the day zero in Bihar?")
    assert "not mapped" in unmapped["answer"]
    method = ask(client, "How is Day Zero calculated?")
    assert method["matched_topic"] == "day_zero_method" and "1,241 mm" in method["answer"]


@pytest.mark.parametrize("question", [
    "Explain the scale & units", "What is the scale?", "What does sq km mean?", "What does BCM mean?",
    "What does stage of extraction mean?",
])
def test_scale_and_units(client, question):
    body = ask(client, question)
    assert body["matched_topic"] == "scale_units"
    for fact in ("100 hectares", "billion cubic metres", "extraction / extractable x 100", "above 100% over-exploited"):
        assert fact in body["answer"], fact


def test_kikar_description_sources_and_limits(client):
    assert ask(client, "What is Prosopis juliflora?")["matched_topic"] == "kikar_info"
    assert ask(client, "What is Kikar?")["matched_topic"] == "kikar_info"
    sources = ask(client, "What are the sources?")
    assert sources["matched_topic"] == "sources"
    assert {"isfr2023_v2", "gwra2025", "kaur2012"} <= set(sources["referenced_entities"])
    assert "https://cgwb.gov.in/GWRA/GWRA_2025.pdf" in sources["answer"]
    limits = ask(client, "How reliable is this data?")
    assert limits["matched_topic"] == "limitations" and "Only 4 of 1,914" in limits["answer"]
    assert "no real forecasting skill" in limits["answer"]


def test_compare_and_ranking(client):
    body = ask(client, "Compare Rajasthan vs Gujarat")
    assert body["matched_topic"] == "compare" and body["referenced_entities"] == ["Rajasthan", "Gujarat"]
    assert "2065" in body["answer"] and "not growing" in body["answer"]
    ranking = ask(client, "Which state has the most Kikar?")
    assert ranking["matched_topic"] == "ranking" and ranking["referenced_entities"][0] == "Rajasthan"
    assert "stand-in, area not mapped" in ranking["answer"]
    assert "Only Rajasthan shows growth" in ask(client, "which state is growing fastest")["answer"]


def test_project_simulator_explained_with_a_real_example(client):
    body = ask(client, "Explain the project simulator")
    assert body["matched_topic"] == "project_simulator"
    assert "switched off" in body["answer"] and "2065 -> " in body["answer"]


def test_what_if_area_cut_matches_independent_arithmetic(client, store):
    area = store.series("Rajasthan", EXTENT)[2025]
    rate = store.growth("Rajasthan")["cagr_pct"] / 100
    body = ask(client, "What if Rajasthan reduces Kikar by 30%?")
    assert body["matched_topic"] == "what_if" and body["referenced_entities"] == ["Rajasthan"]
    text = body["answer"]
    assert f"{area * 1241 / 1e6:.4f}".rstrip("0") in text and f"{area * 0.7 * 1241 / 1e6:.4f}".rstrip("0") in text
    assert f"{area * 0.7 * 3200:,.0f}" in text
    before, after = map(int, re.search(r"Day Zero: (\d{4}) -> (\d{4})", text).groups())
    # A 30% smaller start takes about ln(1/0.7)/ln(1+r) extra years to reach the same water use.
    assert before == 2065 and abs((after - before) - math.log(1 / 0.7) / math.log(1 + rate)) < 1.5


def test_what_if_variants(client):
    slower = ask(client, "what if Rajasthan slows growth by 50%")
    assert "Area: 295.8 -> 295.8" in slower["answer"]
    assert int(re.search(r"-> (\d{4})", slower["answer"].split("Day Zero:")[1]).group(1)) > 2065
    gone = ask(client, "What if Rajasthan removes all Kikar?")
    assert "no date within 200 years" in gone["answer"]
    national = ask(client, "What if India removes half its Kikar?")
    assert "uncontrolled-spread date 2169 -> " in national["answer"]
    assert "not mapped" in ask(client, "What if Bihar reduces Kikar by 20%?")["answer"]
    assert "nothing to change" in ask(client, "What if Goa removes all Kikar?")["answer"]
    assert "more than 100%" in ask(client, "What if Rajasthan cuts Kikar by 150%")["answer"]
    assert "Tell me a state" in ask(client, "what if kikar is reduced")["answer"]


def test_context_state_is_used_only_when_the_question_points_to_it(client):
    here = ask(client, "What is the area here?", state="Haryana")
    assert here["referenced_entities"][0] == "Haryana"
    both = ask(client, "Compare it with Gujarat", state="Rajasthan")
    assert both["referenced_entities"] == ["Gujarat", "Rajasthan"]
    assert ask(client, "What is All-India Day Zero?", state="Goa")["matched_topic"] == "national_day_zero"


def test_names_are_matched_sensibly(store):
    engine = chat.ChatEngine(store)
    assert engine.regions("forecast for rajastan") == ["Rajasthan"]
    assert engine.regions("carbon in TN and UP") == ["Tamil Nadu", "Uttar Pradesh"]
    assert engine.regions("is the trend up or down") == []
    assert engine.regions("Orissa") == ["Odisha"]


@pytest.mark.parametrize("message", ["", "   "])
def test_empty_input(client, message):
    body = ask(client, message)
    assert body["matched_topic"] == "empty_input" and body["suggested_followups"]


@pytest.mark.parametrize("message", ["What's the weather today?", "asdfghjkl", "Is up a good state?",
                                     "<script>alert(1)</script>"])
def test_unknown_input_is_not_guessed(client, message):
    body = ask(client, message)
    assert body["matched_topic"] == "unknown" and "won't guess" in body["answer"]
    assert "<script>" not in body["answer"]


def test_union_territory_is_out_of_scope(client):
    body = ask(client, "Kikar in Delhi?")
    assert body["matched_topic"] == "out_of_scope_region" and "not covered" in body["answer"]


@pytest.mark.parametrize("payload", [
    {}, {"message": None}, {"message": 7}, {"message": "x" * 501}, {"message": "hi", "extra": 1},
    {"message": "hi", "state": 5},
])
def test_request_schema_is_strict(client, payload):
    assert client.post("/api/chat", json=payload).status_code == 422


@pytest.mark.parametrize("starter", chat.STARTERS)
def test_starters_and_their_followups_are_answerable(client, starter):
    body = ask(client, starter)
    assert body["matched_topic"] not in ("unknown", "empty_input")
    for followup in body["suggested_followups"]:
        assert ask(client, followup)["matched_topic"] not in ("unknown", "empty_input"), followup


def test_no_outside_service_is_used():
    source = inspect.getsource(chat)
    for needle in ("import requests", "httpx", "urllib", "openai", "anthropic", "api_key"):
        assert needle not in source.lower()
