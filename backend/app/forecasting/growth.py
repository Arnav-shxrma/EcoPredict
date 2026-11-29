"""Prosopis juliflora growth rates from the modelled 2015-2025 area series.

A series is {year: extent_sq_km}. The series mixes survey figures and estimates, so every result also says how
many years have an official survey figure behind them, and no rate is given where there is no trend information.
"""
LOW_SAMPLE_YEARS = 4  # fewer survey years than this always carries a low-sample warning

COMPUTED = "computed"
ESTIMATE = "estimate_no_trend"
ZERO = "verified_zero"
INSUFFICIENT = "insufficient_data"
NOT_REPORTED = "not_reported"


def compute_growth(series: dict, survey_years=None, data_class: str = "measured") -> dict:
    """Absolute change and compound annual growth between the first and last year of a series.

    survey_years: years with an official survey figure (defaults to every year in the series).
    data_class:   measured | estimate | zero. Only a measured series has a trend to report.
    """
    points = sorted((int(year), float(value)) for year, value in series.items() if value is not None)
    surveys = [year for year, _ in points] if survey_years is None else sorted(survey_years)
    result = {
        "survey_years": surveys,
        "extent_series": [{"year": year, "extent_sq_km": value} for year, value in points],
        "n_observed_years": len(surveys),
        "low_sample_warning": len(surveys) < LOW_SAMPLE_YEARS,
        "data_class": data_class,
        "start_year": None, "start_extent_sq_km": None, "end_year": None, "end_extent_sq_km": None,
        "abs_change_sq_km_yr": None, "cagr_pct": None,
        "growth_status": NOT_REPORTED if not points else INSUFFICIENT,
    }
    if not points:
        return result
    (start_year, start), (end_year, end) = points[0], points[-1]
    result.update(end_year=end_year, end_extent_sq_km=end)
    if data_class != "measured":
        result["growth_status"] = ESTIMATE if data_class == "estimate" else ZERO
        return result
    if len(points) < 2 or start <= 0:
        return result
    span = end_year - start_year
    result.update(
        start_year=start_year, start_extent_sq_km=start, growth_status=COMPUTED,
        abs_change_sq_km_yr=(end - start) / span,
        cagr_pct=((end / start) ** (1.0 / span) - 1.0) * 100.0,
    )
    return result
