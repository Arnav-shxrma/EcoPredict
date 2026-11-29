"""Prosopis juliflora growth rates from observed invaded-extent survey points.

A series is {year: extent_sq_km}. Only observed values are passed in; nothing is filled between surveys.
"""
from collections import defaultdict

LOW_SAMPLE_YEARS = 4  # fewer observed years than this always carries a low-sample warning

COMPUTED = "computed"
INSUFFICIENT = "insufficient_data"
NOT_REPORTED = "not_reported"


def compute_growth(series: dict) -> dict:
    """Absolute change and compound annual growth between the earliest and latest observation."""
    points = sorted((int(year), float(value)) for year, value in series.items() if value is not None)
    result = {
        "survey_years": [year for year, _ in points],
        "extent_series": [{"year": year, "extent_sq_km": value} for year, value in points],
        "n_observed_years": len(points),
        "low_sample_warning": len(points) < LOW_SAMPLE_YEARS,
        "start_year": None, "start_extent_sq_km": None, "end_year": None, "end_extent_sq_km": None,
        "abs_change_sq_km_yr": None, "cagr_pct": None,
        "growth_status": NOT_REPORTED if not points else INSUFFICIENT,
    }
    if not points:
        return result
    (start_year, start), (end_year, end) = points[0], points[-1]
    result.update(end_year=end_year, end_extent_sq_km=end)
    if len(points) < 2 or start <= 0:
        return result
    span = end_year - start_year
    result.update(
        start_year=start_year, start_extent_sq_km=start, growth_status=COMPUTED,
        abs_change_sq_km_yr=(end - start) / span,
        cagr_pct=((end / start) ** (1.0 / span) - 1.0) * 100.0,
    )
    return result


def national_rollup(state_series: dict) -> dict:
    """All-India growth from states that share the same first and last survey year.

    Summing every state's value year by year would show "growth" whenever the set of reporting
    states changes, so only one like-for-like group is summed: the (start, end) pair covering the
    most states (ties: the longer span, then the later end year).
    """
    groups = defaultdict(list)
    with_data = []
    for state, series in state_series.items():
        growth = compute_growth(series)
        if growth["n_observed_years"]:
            with_data.append(state)
        if growth["growth_status"] == COMPUTED:
            groups[(growth["start_year"], growth["end_year"])].append(state)
    if not groups:
        return {**compute_growth({}), "comparable_states": [], "excluded_states_with_data": sorted(with_data),
                "growth_status": INSUFFICIENT if with_data else NOT_REPORTED}
    start, end = max(groups, key=lambda pair: (len(groups[pair]), pair[1] - pair[0], pair[1]))
    members = sorted(groups[(start, end)])
    shared_years = set.intersection(*(
        {year for year, value in state_series[s].items() if value is not None and start <= year <= end}
        for s in members
    ))
    totals = {year: round(sum(state_series[s][year] for s in members), 4) for year in shared_years}
    return {**compute_growth(totals), "comparable_states": members,
            "excluded_states_with_data": sorted(set(with_data) - set(members))}
