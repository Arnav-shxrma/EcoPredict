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
    assert result["day_zero_status"] == "projected"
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
    assert result["years_to_day_zero"] is None and result["day_zero_year"] is None and result["trajectory"] == []


@pytest.mark.parametrize("series,water", [({2023: 100.0}, cgwb()), ({}, cgwb()), ({2019: 1.0, 2023: 2.0}, None)])
def test_missing_inputs_are_insufficient(series, water):
    result = dz.assess(compute_growth(series), water, 1241)
    assert result["day_zero_status"] == "insufficient_data"
    assert result["years_to_day_zero"] is None and result["day_zero_year"] is None


def test_beyond_200_years():
    result = dz.assess(growing(1.0, 1.0001), cgwb(1000.0, 0.0), 1241)
    assert result["day_zero_status"] == "beyond_200_year_horizon" and result["years_to_day_zero"] is None


def test_extent_cannot_exceed_land_area():
    result = dz.assess(growing(), cgwb(1000.0, 0.0), 1241, area_limit_sq_km=500.0)
    assert max(point["extent_sq_km"] for point in result["trajectory"]) == 500.0
    assert result["extent_capped_from_year"] is not None
    assert result["day_zero_status"] == "beyond_200_year_horizon"


def test_all_india_is_computed_separately(store):
    report = analytics.day_zero_report(store)
    national = report["all_india"]
    expected = dz.assess(store.growth("All-India"), store.cgwb["All-India"], 1241, store.area_limit("All-India"))
    assert national["years_to_day_zero"] == expected["years_to_day_zero"]
    assert national["extent_base_sq_km"] == pytest.approx(704.03)
    assert len(report["states"]) == 28 and all(s["state"] != "All-India" for s in report["states"])


def test_verified_results(store):
    report = analytics.day_zero_report(store)
    projected = {s["state"]: s["day_zero_year"] for s in report["states"] if s["day_zero_status"] == "projected"}
    assert projected == {"Haryana": 2073, "Rajasthan": 2028}
    assert report["all_india"]["day_zero_year"] == 2044
