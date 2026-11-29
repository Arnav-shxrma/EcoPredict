"""How well do the models predict Prosopis juliflora area? Two different tests, which must not be confused.

survey_holdout    The meaningful one. The series is rebuilt using only survey figures and survey-grid occupancy up to
                  an origin year, forecast forward, and compared with LATER official survey figures (on the 2019 scale).
                  Very few points exist. The edition adjustment itself is computed from all editions, so a little
                  information from the future still reaches it through other species.
series_rolling    Rolling-origin test on the filled 2015-2025 series: train up to each origin, predict the rest. Most
                  of those values are estimates, so this shows how well a model follows the filled series, NOT how
                  accurate it is about the real world.
"""
from functools import lru_cache

from app.data import reconcile
from app.forecasting.model import EXTENT, MODELS, forecast_values

METHODS = ("naive", *MODELS)
SERIES_ORIGINS = (2019, 2020, 2021, 2022, 2023, 2024)
SURVEY_ORIGINS = (2019, 2021)
LAST_YEAR = 2025
WARNING = ("Very few independent survey figures exist. The rolling test on the filled series mostly measures "
           "agreement with gap-filled values and must not be read as forecast accuracy.")


def _predictions(training: dict, end_year: int) -> dict:
    """{method: {year: value}} after the training series ends."""
    last = training[max(training)]
    paths = {"naive": {year: last for year in range(max(training) + 1, end_year + 1)}}
    for model in MODELS:
        paths[model] = {year: item[0] for year, item in forecast_values(training, model, end_year).items()}
    return paths


def _mape(errors: dict) -> dict:
    return {m: (round(sum(v) / len(v), 2) if v else None) for m, v in errors.items()}


def _series_errors(series: dict):
    errors = {m: [] for m in METHODS}
    for origin in SERIES_ORIGINS:
        paths = _predictions({y: v for y, v in series.items() if y <= origin}, LAST_YEAR)
        for year in range(origin + 1, LAST_YEAR + 1):
            if series[year] > 0:
                for method in METHODS:
                    errors[method].append(abs(paths[method][year] - series[year]) / series[year] * 100.0)
    return errors


def _survey_points(store, state: str):
    """Hold-out predictions for one measured state: [{origin, year, actual, predicted: {method: value}}]."""
    meta = store.metadata["reconciliation"]
    factors = {int(k): v for k, v in meta["edition_factors"].items()}
    published = {int(k): v for k, v in store.classes[state]["published_extent_sq_km"].items()}
    survey = {p["survey_year"]: p["occupancy"] for p in meta["survey_occupancy"] if p["used"]}
    points = []
    for origin in SURVEY_ORIGINS:
        known = {y: v for y, v in published.items() if y <= origin}
        later = sorted(y for y in published if y > origin)
        if not known or not later:
            continue
        index = reconcile.occupancy_index({y: v for y, v in survey.items() if y <= origin})
        training = {y: value for y, (value, _) in
                    reconcile.measured_series(known, factors, index, range(2015, origin + 1)).items()}
        paths = _predictions(training, later[-1])
        for year in later:
            points.append({"state": state, "origin": origin, "year": year,
                           "actual": published[year] / factors[year]["factor"],
                           "predicted": {method: paths[method][year] for method in METHODS}})
    return points


@lru_cache(maxsize=64)
def backtest(store, region: str) -> dict:
    """Report for one region. All-India pools the measured states."""
    data_class = store.data_class(region)
    members = store.measured_states if region == store.national else ([region] if data_class == "measured" else [])
    points = [point for state in members for point in _survey_points(store, state)]
    survey = {m: [abs(p["predicted"][m] - p["actual"]) / p["actual"] * 100.0 for p in points] for m in METHODS}
    series = store.series(region, EXTENT)
    rolling = _series_errors(series) if members else {m: [] for m in METHODS}
    if not members:
        status = "not_testable_constant_series"
        reason = ("No Kikar recorded: the series is zero throughout." if data_class == "zero"
                  else "The area is not mapped (a flat stand-in value), so there is nothing independent to test against.")
    elif not points:
        status, reason = "series_only", "No later survey figure exists to hold out."
    else:
        status, reason = "tested", None
    return {
        "state": region, "data_class": data_class, "status": status, "reason": reason, "warning": WARNING,
        "survey_holdout": {"n_points": len(points), "mape_pct": _mape(survey), "points": points},
        "series_rolling": {"n_points": len(rolling["naive"]), "origins": list(SERIES_ORIGINS),
                           "mape_pct": _mape(rolling)},
        "mape_pct": _mape(survey),
    }
