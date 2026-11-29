"""Growth rates: computed from two or more observations, otherwise an explicit status and no number."""
import pytest

from app.forecasting.growth import compute_growth, national_rollup


def test_multi_year_growth_uses_first_and_last_observation():
    result = compute_growth({2019: 100.0, 2021: 5.0, 2023: 121.0})
    assert result["growth_status"] == "computed"
    assert (result["start_year"], result["end_year"]) == (2019, 2023)
    assert result["abs_change_sq_km_yr"] == pytest.approx(21 / 4)
    assert result["cagr_pct"] == pytest.approx((1.21 ** 0.25 - 1) * 100)
    assert result["survey_years"] == [2019, 2021, 2023] and result["low_sample_warning"]


def test_four_observations_clear_the_low_sample_warning():
    assert not compute_growth({2017: 1, 2019: 2, 2021: 3, 2023: 4})["low_sample_warning"]


def test_one_observation_is_insufficient():
    result = compute_growth({2023: 50.0})
    assert result["growth_status"] == "insufficient_data"
    assert result["cagr_pct"] is None and result["abs_change_sq_km_yr"] is None
    assert result["end_extent_sq_km"] == 50.0 and result["low_sample_warning"]


@pytest.mark.parametrize("series", [{}, {2019: None, 2023: None}])
def test_no_observation_is_not_reported(series):
    result = compute_growth(series)
    assert result["growth_status"] == "not_reported" and result["cagr_pct"] is None
    assert result["n_observed_years"] == 0


def test_zero_start_is_never_divided_by():
    result = compute_growth({2019: 0.0, 2023: 10.0})
    assert result["growth_status"] == "insufficient_data" and result["cagr_pct"] is None


def test_rollup_sums_only_a_like_for_like_set():
    rollup = national_rollup({
        "A": {2019: 10, 2021: 12, 2023: 20}, "B": {2019: 30, 2023: 30},
        "C": {2019: 5, 2021: 6}, "D": {2023: 900}, "E": {},
    })
    assert rollup["comparable_states"] == ["A", "B"]
    assert rollup["excluded_states_with_data"] == ["C", "D"]
    assert rollup["survey_years"] == [2019, 2023]  # 2021 is missing for B, so no 2021 total
    assert (rollup["start_extent_sq_km"], rollup["end_extent_sq_km"]) == (40, 50)


def test_rollup_without_comparable_states():
    assert national_rollup({"A": {2023: 1}})["growth_status"] == "insufficient_data"
    assert national_rollup({"A": {}})["growth_status"] == "not_reported"


@pytest.mark.parametrize("state,years,status", [
    ("Andhra Pradesh", [2019, 2021], "computed"), ("Gujarat", [2019, 2021], "computed"),
    ("Haryana", [2019, 2021, 2023], "computed"), ("Rajasthan", [2019, 2021, 2023], "computed"),
    ("Punjab", [2023], "insufficient_data"), ("Tamil Nadu", [2023], "insufficient_data"),
    ("Uttar Pradesh", [2023], "insufficient_data"),
])
def test_verified_states(store, state, years, status):
    result = store.growth(state)
    assert (result["survey_years"], result["growth_status"]) == (years, status)


def test_all_28_states_and_all_india(store):
    statuses = {state: store.growth(state)["growth_status"] for state in store.states}
    assert len(statuses) == 28
    assert sorted(statuses.values()).count("computed") == 4
    assert sorted(statuses.values()).count("insufficient_data") == 3
    assert sorted(statuses.values()).count("not_reported") == 21
    national = store.growth("All-India")
    assert national["comparable_states"] == ["Haryana", "Rajasthan"]
    assert national["cagr_pct"] == pytest.approx(((704.03 / 216) ** 0.25 - 1) * 100)
