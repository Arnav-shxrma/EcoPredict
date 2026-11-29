"""Day Zero arithmetic and edge cases, checked against independent calculations."""
import pytest

from app import analytics
from app.forecasting import day_zero as dz
from app.forecasting.growth import compute_growth


def cgwb(extractable=10.0, extraction=8.0, published=None):
    return {"annual_extractable_gw_bcm": extractable, "current_annual_extraction_bcm": extraction,
            "net_gw_availability_future_bcm": published}


def growing(start=100.0, end=200.0):
    return compute_growth({2019: start, 2023: end})


def brute_force(extent, rate, buffer, extractable, mm):
    total, first_exceed, first_zero = 0.0, None, None
    for t in range(201):
        draw = extent * (1 + rate) ** t * 100 * 10_000 * (mm / 1000) / 1_000_000_000
        if first_exceed is None and buffer > 0 and draw >= buffer:
            first_exceed = t
        total += max(0.0, draw - buffer)
        if total >= extractable:
            first_zero = t
            break
    return first_exceed, first_zero


def test_unit_conversion():
    assert dz.kikar_water_draw_bcm(1, 1) == pytest.approx(1000 / 1e9)        # 1 mm over 1 sq km = 1,000 m3
    assert dz.kikar_water_draw_bcm(1, 1000) == pytest.approx(0.001)          # 1 m over 1 sq km = 0.001 BCM
    assert dz.kikar_water_draw_bcm(100, 1241) == pytest.approx(0.1241)


def test_depleting_state_matches_an_independent_calculation():
    growth = growing()
    result = dz.assess(growth, cgwb(), 1241)
    exceed, zero = brute_force(200, growth["cagr_pct"] / 100, 2.0, 10.0, 1241)
    assert result["day_zero_status"] == "projected" and result["risk_class"] == "active_depletion_risk"
    assert result["years_until_kikar_exceeds_net_buffer"] == exceed
    assert result["years_to_cumulative_day_zero"] == result["years_to_day_zero"] == zero
    assert result["day_zero_year"] == 2023 + zero
    assert result["kikar_share_of_buffer_pct"] == pytest.approx(200 * 1241 / 1e6 / 2.0 * 100)
    assert result["trajectory"][-1]["cumulative_excess_bcm"] >= 10.0 > result["trajectory"][-2]["cumulative_excess_bcm"]
    assert zero >= exceed


def test_over_exploited_region_has_no_buffer():
    result = dz.assess(growing(), cgwb(10.0, 15.0), 1241)
    assert result["r_avail_bcm"] == 0 and result["no_remaining_buffer"]
    assert result["years_until_kikar_exceeds_net_buffer"] is None
    assert result["kikar_share_of_buffer_pct"] is None
    assert result["years_to_day_zero"] == brute_force(200, growing()["cagr_pct"] / 100, 0.0, 10.0, 1241)[1]


def test_published_net_availability_is_preferred():
    assert dz.remaining_buffer(cgwb(published=1.5)) == (1.5, "net_gw_availability_future_bcm")
    value, basis = dz.remaining_buffer(cgwb())
    assert value == 2.0 and basis.startswith("max(0")
    assert dz.remaining_buffer(cgwb(extractable=None)) == (None, None)


@pytest.mark.parametrize("end", [100.0, 50.0])
def test_non_increasing_kikar_is_not_projected(end):
    result = dz.assess(growing(100.0, end), cgwb(), 1241)
    assert result["day_zero_status"] == "not_projected_non_increasing_kikar"
    assert result["risk_class"] == "no_projected_depletion"
    assert result["years_to_day_zero"] is None and result["day_zero_year"] is None and result["trajectory"] == []


@pytest.mark.parametrize("series,water", [({2023: 100.0}, cgwb()), ({}, cgwb()), ({2019: 1.0, 2023: 2.0}, None)])
def test_missing_inputs_are_insufficient(series, water):
    result = dz.assess(compute_growth(series), water, 1241)
    assert result["day_zero_status"] == "insufficient_data"
    assert result["years_to_day_zero"] is None and result["day_zero_year"] is None


@pytest.mark.parametrize("data_class,status,risk", [
    ("zero", "no_depletion_zero_kikar", "zero_kikar_water_draw"),
    ("estimate", "not_assessed_estimate_only", "not_assessed_estimate_only"),
])
def test_zero_and_estimate_states_get_no_date(data_class, status, risk):
    extent = 0.0 if data_class == "zero" else 50.0
    growth = compute_growth({year: extent for year in range(2015, 2026)}, [], data_class)
    result = dz.assess(growth, cgwb(), 1241)
    assert (result["day_zero_status"], result["risk_class"]) == (status, risk)
    assert result["day_zero_year"] is None and result["trajectory"] == []
    assert result["kikar_draw_bcm"] == pytest.approx(extent * 1241 / 1e6)


def test_beyond_200_years():
    result = dz.assess(growing(1.0, 1.0001), cgwb(1000.0, 0.0), 1241)
    assert result["day_zero_status"] == "beyond_200_year_horizon" and result["years_to_day_zero"] is None


def test_extent_cannot_exceed_land_area():
    result = dz.assess(growing(), cgwb(1000.0, 0.0), 1241, area_limit_sq_km=500.0)
    assert max(point["extent_sq_km"] for point in result["trajectory"]) == 500.0
    assert result["extent_capped_from_year"] is not None
    assert result["day_zero_status"] == "beyond_200_year_horizon"


def test_a_given_area_path_replaces_compound_growth():
    result = dz.assess(growing(), cgwb(10.0, 8.0, published=0.1), 1241, path=[200.0, 300.0, 400.0])
    assert [p["extent_sq_km"] for p in result["trajectory"][:4]] == [200.0, 300.0, 400.0, 400.0]
    excess = [max(0.0, e * 1241 / 1e6 - 0.1) for e in [200, 300] + [400] * 199]
    running = [sum(excess[:i + 1]) for i in range(len(excess))]
    assert result["years_to_day_zero"] == next(i for i, v in enumerate(running) if v >= 10.0)


def test_gwra_2025_net_availability_drives_day_zero(store):
    report = analytics.day_zero_report(store)
    for record in [report["all_india"], *report["states"]]:
        published = store.cgwb[record["state"]]["net_gw_availability_future_bcm"]
        assert record["cgwb_assessment_year"] == 2025
        assert record["r_avail_basis"] == "net_gw_availability_future_bcm" and record["r_avail_bcm"] == published
    rajasthan = next(r for r in report["states"] if r["state"] == "Rajasthan")
    assert (rajasthan["r_avail_bcm"], rajasthan["annual_extractable_gw_bcm"]) == (0.93, 11.62)
    growth = store.growth("Rajasthan")
    exceed, zero = brute_force(growth["end_extent_sq_km"], growth["cagr_pct"] / 100, 0.93, 11.62, 1241)
    assert (rajasthan["years_until_kikar_exceeds_net_buffer"], rajasthan["years_to_day_zero"]) == (exceed, zero)
    assert report["all_india"]["r_avail_bcm"] == 186.49


def test_all_india_is_computed_separately(store):
    report = analytics.day_zero_report(store)
    national = report["all_india"]
    expected = dz.assess(store.growth("All-India"), store.cgwb["All-India"], 1241, store.area_limit("All-India"))
    assert national["day_zero_status"] == expected["day_zero_status"]
    assert national["extent_base_sq_km"] == pytest.approx(store.series("All-India", "prosopis_invaded_extent_sq_km")[2025])
    assert len(report["states"]) == 28 and all(s["state"] != "All-India" for s in report["states"])


def test_verified_results(store):
    report = analytics.day_zero_report(store)
    states = {s["state"]: s for s in report["states"]}
    assert {n: s["day_zero_year"] for n, s in states.items() if s["day_zero_status"] == "projected"} == {"Rajasthan": 2065}
    risks = [s["risk_class"] for s in states.values()]
    assert (risks.count("active_depletion_risk"), risks.count("no_projected_depletion"),
            risks.count("not_assessed_estimate_only"), risks.count("zero_kikar_water_draw")) == (1, 6, 10, 11)
    assert report["all_india"]["day_zero_status"] == "not_projected_non_increasing_kikar"


def test_rajasthan_date_depends_on_the_assumptions(store):
    record = next(s for s in analytics.day_zero_report(store)["states"] if s["state"] == "Rajasthan")
    cases = {c["case"]: c for c in record["sensitivity"]}
    assert cases["area follows the damped 2050 forecast, then stays flat"]["day_zero_year"] is None
    assert cases["2023 edition shift: upper quartile"]["day_zero_status"] == "not_projected_non_increasing_kikar"
    assert cases["2023 edition shift: lower quartile"]["day_zero_year"] < record["day_zero_year"]


def national(store):
    return analytics.day_zero_report(store)["all_india"]["uncontrolled_spread"]


def test_spread_extent_grows_only_when_growing_and_stops_at_the_land_area():
    assert dz.spread_extent(100.0, 10.0, 2) == pytest.approx(121.0)
    assert dz.spread_extent(100.0, -5.0, 50) == 100.0 == dz.spread_extent(100.0, 0.0, 50)
    assert dz.spread_extent(100.0, 10.0, 200, 500.0) == 500.0
    assert dz.spread_extent(0.0, 10.0, 5, 500.0) == 0.0


def test_uncontrolled_spread_without_a_growing_state_gives_no_date():
    parts = [{"extent_sq_km": 100.0, "cagr_pct": -1.0, "area_limit_sq_km": 1000.0}]
    result = dz.uncontrolled_spread(parts, 1.0, 10.0, 1241)
    assert result["day_zero_status"] == "not_projected_non_increasing_kikar"
    assert result["years_to_day_zero"] is None and result["trajectory"] == []
    assert result["kikar_draw_bcm"] == pytest.approx(100 * 1241 / 1e6)


def test_all_india_uncontrolled_spread_matches_an_independent_calculation(store):
    spread = national(store)
    growth = {s: store.growth(s) for s in store.measured_states}
    growing = {s for s, g in growth.items() if g["cagr_pct"] > 0}
    assert growing == {"Rajasthan"} == {s["state"] for s in spread["expanding_states"]}
    assert set(spread["held_flat_states"]) == set(store.measured_states) - growing
    buffer, extractable = 186.49, 407.75
    total, exceeds, zero = 0.0, None, None
    for t in range(201):
        area = sum(min(g["end_extent_sq_km"] * (1 + max(g["cagr_pct"], 0) / 100) ** t, store.area_limit(s))
                   for s, g in growth.items())
        draw = area * 1241 * 1000 / 1e9
        if exceeds is None and draw >= buffer:
            exceeds = t
        total += max(0.0, draw - buffer)
        if total >= extractable:
            zero = t
            break
    assert (spread["years_to_day_zero"], spread["day_zero_year"]) == (zero, 2025 + zero) == (144, 2169)
    assert spread["year_draw_exceeds_buffer"] == 2025 + exceeds == 2160


def test_all_india_spread_response_fields(client, store):
    spread = client.get("/api/day-zero").json()["all_india"]["uncontrolled_spread"]
    assert spread["day_zero_status"] == "projected" and spread["base_year"] == 2025
    assert (spread["r_avail_bcm"], spread["annual_extractable_gw_bcm"]) == (186.49, 407.75)
    assert spread["kikar_draw_bcm"] == pytest.approx(store.series("All-India", "prosopis_invaded_extent_sq_km")[2025]
                                                     * 1241 / 1e6)
    assert spread["share_of_spare_used_pct"] == pytest.approx(spread["kikar_draw_bcm"] / 186.49 * 100)
    rajasthan = spread["expanding_states"][0]
    assert 60 < rajasthan["share_of_state_area_at_day_zero_pct"] < 70
    assert rajasthan["extent_at_day_zero_sq_km"] < rajasthan["state_area_sq_km"]
    path = spread["trajectory"]
    assert (path[0]["year"], path[-1]["year"]) == (2025, 2169)
    assert path[-1]["cumulative_excess_bcm"] >= 407.75 > path[-2]["cumulative_excess_bcm"]
    assert "Rajasthan keeps growing" in spread["assumption"]


def test_all_india_spread_shows_how_much_the_date_depends_on_assumptions(store):
    spread = national(store)
    cases = {c["case"]: c for c in spread["sensitivity"]}
    assert cases["water use: full cover, high"]["day_zero_year"] < spread["day_zero_year"]
    assert cases["water use: average over invaded area"]["day_zero_year"] is None
    assert cases["2023 edition shift: lower quartile"]["day_zero_year"] < spread["day_zero_year"]
    assert cases["2023 edition shift: upper quartile"]["day_zero_status"] == "not_projected_non_increasing_kikar"
    baselines = {b["case"]: b for b in spread["baselines"]}
    assert baselines["net national trend (all measured states together)"]["day_zero_year"] is None
    assert baselines["damped 2050 forecast, then flat"]["day_zero_year"] is None
