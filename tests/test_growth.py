"""Growth rates: computed only where a measured series gives a trend, otherwise an explicit status and no number."""
import pytest

from app.forecasting.growth import compute_growth


def test_multi_year_growth_uses_first_and_last_value():
    result = compute_growth({2019: 100.0, 2021: 5.0, 2023: 121.0})
    assert result["growth_status"] == "computed"
    assert (result["start_year"], result["end_year"]) == (2019, 2023)
    assert result["abs_change_sq_km_yr"] == pytest.approx(21 / 4)
    assert result["cagr_pct"] == pytest.approx((1.21 ** 0.25 - 1) * 100)
    assert result["survey_years"] == [2019, 2021, 2023] and result["low_sample_warning"]


def test_sample_size_counts_survey_years_not_filled_years():
    series = {year: 100.0 + year - 2015 for year in range(2015, 2026)}
    result = compute_growth(series, survey_years=[2023])
    assert result["n_observed_years"] == 1 and result["low_sample_warning"]
    assert len(result["extent_series"]) == 11 and result["growth_status"] == "computed"


def test_four_observations_clear_the_low_sample_warning():
    assert not compute_growth({2017: 1, 2019: 2, 2021: 3, 2023: 4})["low_sample_warning"]


def test_one_value_is_insufficient():
    result = compute_growth({2023: 50.0})
    assert result["growth_status"] == "insufficient_data"
    assert result["cagr_pct"] is None and result["abs_change_sq_km_yr"] is None
    assert result["end_extent_sq_km"] == 50.0 and result["low_sample_warning"]


@pytest.mark.parametrize("series", [{}, {2019: None, 2023: None}])
def test_no_value_is_not_reported(series):
    result = compute_growth(series)
    assert result["growth_status"] == "not_reported" and result["cagr_pct"] is None
    assert result["n_observed_years"] == 0


def test_zero_start_is_never_divided_by():
    result = compute_growth({2019: 0.0, 2023: 10.0})
    assert result["growth_status"] == "insufficient_data" and result["cagr_pct"] is None


@pytest.mark.parametrize("data_class,status", [("estimate", "estimate_no_trend"), ("zero", "verified_zero")])
def test_estimates_and_zeros_have_no_rate(data_class, status):
    result = compute_growth({year: 5.0 for year in range(2015, 2026)}, [], data_class)
    assert result["growth_status"] == status
    assert result["cagr_pct"] is None and result["abs_change_sq_km_yr"] is None and result["end_extent_sq_km"] == 5.0


@pytest.mark.parametrize("state,years", [
    ("Andhra Pradesh", [2019, 2021]), ("Gujarat", [2019, 2021]), ("Haryana", [2019, 2021, 2023]),
    ("Rajasthan", [2019, 2021, 2023]), ("Punjab", [2023]), ("Tamil Nadu", [2023]), ("Uttar Pradesh", [2023]),
])
def test_measured_states(store, state, years):
    result = store.growth(state)
    series = store.series(state, "prosopis_invaded_extent_sq_km")
    assert (result["survey_years"], result["growth_status"]) == (years, "computed")
    assert result["cagr_pct"] == pytest.approx(((series[2025] / series[2015]) ** 0.1 - 1) * 100)


def test_all_28_states_and_all_india(store):
    statuses = [store.growth(state)["growth_status"] for state in store.states]
    assert len(statuses) == 28
    assert (statuses.count("computed"), statuses.count("estimate_no_trend"), statuses.count("verified_zero")) == (7, 10, 11)
    rising = [s for s in store.measured_states if store.growth(s)["cagr_pct"] > 0]
    assert rising == ["Rajasthan"]
    national = store.growth("All-India")
    assert national["growth_status"] == "computed" and abs(national["cagr_pct"]) < 1  # no runaway growth
    assert national["survey_years"] == [2019, 2021, 2023]
