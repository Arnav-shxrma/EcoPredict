"""Forecasting for Prosopis juliflora parameters.

Holt damped smoothing, a regularised linear trend (Ridge), an autoregressive Random Forest and their ensemble are
fitted to each measured state's 2015-2025 modelled area series and run to 2050. Those series are largely estimates,
so the forecasts show where the estimated trend would lead, not a measured future.

To stop a short series being extrapolated without limit, each model's change after the last year is damped (see
TREND_DAMPING). States with only an estimate, or no recorded Kikar, have no trend information and are held flat.
Derived parameters follow the forecast area; All-India is the sum of the measured states.
"""
import warnings
from functools import lru_cache

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures

from app.data.build_datasets import derived_values
from app.forecasting.growth import LOW_SAMPLE_YEARS

try:
    from statsmodels.tsa.holtwinters import Holt
    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False

warnings.filterwarnings("ignore")

FORECAST_MAX_YEAR = 2050
LAST_HISTORICAL_YEAR = 2025
FIRST_HISTORICAL_YEAR = 2015
MIN_MODEL_YEARS = LOW_SAMPLE_YEARS
# Share of each later year's modelled change that is kept: 0.9 per year, so 25 years of a straight trend add up to
# about 8 years' worth of change. A modelling choice that keeps long extrapolations bounded.
TREND_DAMPING = 0.9
MODELS = ("ensemble", "holt", "ridge", "random_forest")
RF_SLOPE_WINDOW = 5
RF_MIN_HISTORY = 2  # a slope needs two earlier values
FIT_CACHE_SIZE = 4096
EXTENT = "prosopis_invaded_extent_sq_km"
MODEL_LABELS = {
    "ensemble": "Hybrid Ensemble (Holt Damped + Ridge + RF)",
    "holt": "Holt Damped Exponential Smoothing",
    "ridge": "Regularised Linear Trend (Ridge)",
    "random_forest": "Autoregressive Random Forest Regressor",
}

def _clip_bounds(val: float, bounds: list) -> float:
    lo, hi = bounds[0], bounds[1]
    if lo is not None: val = max(float(lo), val)
    if hi is not None: val = min(float(hi), val)
    return val

def _recent_slope(past: np.ndarray) -> float:
    """Mean first difference over the last RF_SLOPE_WINDOW values of `past` (fewer if history is shorter)."""
    return float(np.mean(np.diff(past[-RF_SLOPE_WINDOW:])))

def _rf_features(past: np.ndarray) -> list:
    """Random Forest features for predicting the value at index len(past), built only from earlier values.

    Training and forecasting both call this function, so the two can never use different definitions.
    """
    return [len(past), float(past[-1]), _recent_slope(past)]

def _rf_training_data(y: np.ndarray):
    """One row per index t >= RF_MIN_HISTORY: features from y[:t], target y[t]."""
    X = np.array([_rf_features(y[:t]) for t in range(RF_MIN_HISTORY, len(y))], dtype=float)
    return X, y[RF_MIN_HISTORY:]

def _forest_predict_one(rf: RandomForestRegressor, features: list) -> float:
    """Same result as rf.predict([features]) without sklearn's per-call overhead (matters for recursive forecasts)."""
    x = np.asarray([features], dtype=np.float32)
    return float(sum(est.tree_.predict(x)[0, 0] for est in rf.estimators_) / len(rf.estimators_))

@lru_cache(maxsize=FIT_CACHE_SIZE)
def _fit_series(years: tuple, values: tuple, horizon: int) -> dict:
    """Fit all models for one series and forecast `horizon` years ahead.

    Cached on the data itself, so changed data refits automatically. The result is shared between
    requests: treat it as read-only.
    """
    X = (np.array(years) - years[0]).reshape(-1, 1).astype(float)
    y = np.array(values, dtype=float)
    n = len(y)

    # Degree 1: a curved (quadratic) term extrapolated 25 years from 11 points runs away.
    ridge_pipe = make_pipeline(PolynomialFeatures(degree=1, include_bias=False), Ridge(alpha=18.0))
    ridge_pipe.fit(X, y)
    y_fit_ridge = ridge_pipe.predict(X)

    if HAS_STATSMODELS:
        try:
            holt_model = Holt(y, damped_trend=True, initialization_method="estimated").fit(
                smoothing_level=0.65, smoothing_trend=0.25, damping_trend=0.96, optimized=False
            )
            y_fit_holt = holt_model.fittedvalues
        except Exception:
            holt_model = None
            y_fit_holt = y_fit_ridge
    else:
        holt_model = None
        y_fit_holt = y_fit_ridge

    X_rf, y_rf = _rf_training_data(y)
    rf = RandomForestRegressor(n_estimators=80, max_depth=4, random_state=42)
    rf.fit(X_rf, y_rf)
    y_fit_rf = rf.predict(X_rf)
    recent_slope = _recent_slope(y)

    # The forest has no fitted value for the first RF_MIN_HISTORY years, so models that use it are scored without them.
    s = RF_MIN_HISTORY
    in_sample = {
        "ridge": (y, y_fit_ridge),
        "holt": (y, y_fit_holt),
        "random_forest": (y[s:], 0.5 * y_fit_rf + 0.5 * y_fit_ridge[s:]),
        "ensemble": (y[s:], 0.45 * y_fit_holt[s:] + 0.40 * y_fit_ridge[s:] + 0.15 * y_fit_rf),
    }
    scores = {}
    for name, (actual, fitted) in in_sample.items():
        r2 = float(np.clip(r2_score(actual, fitted), 0.0, 0.999)) if np.std(actual) > 1e-9 else 0.95
        resid_std = max(float(np.std(actual - fitted, ddof=1)) if len(actual) > 2 else float(abs(y[-1]) * 0.04), abs(y[-1]) * 0.015)
        scores[name] = (r2, resid_std)

    future_x = np.array([[float(years[-1] + h - years[0])] for h in range(1, horizon + 1)])
    ridge_future = ridge_pipe.predict(future_x)
    holt_future = holt_model.forecast(horizon) if holt_model is not None else np.array([y[-1] + recent_slope * h for h in range(1, horizon + 1)])

    rf_future, history = [], y.copy()
    for _ in range(horizon):
        rf_base = _forest_predict_one(rf, _rf_features(history))
        rf_step = 0.35 * rf_base + 0.65 * (history[-1] + recent_slope)
        rf_future.append(rf_step)
        history = np.append(history, rf_step)

    fitted_last = {
        "ridge": float(y_fit_ridge[-1]), "holt": float(y_fit_holt[-1]),
        "random_forest": float(y[-1]),  # the forest recursion already starts from the last value
    }

    return {
        "scores": scores,
        "fitted_last": fitted_last,
        "ridge": tuple(float(v) for v in ridge_future),
        "holt": tuple(float(v) for v in holt_future),
        "random_forest": tuple(float(v) for v in rf_future),
    }

def _damped(path: np.ndarray, start: float, last_value: float) -> np.ndarray:
    """Re-anchor a model path at the last series value and damp its year-on-year changes."""
    changes = np.diff(np.concatenate([[start], path]))
    return last_value + np.cumsum(changes * TREND_DAMPING ** np.arange(1, len(path) + 1))


def _forecast_series(years: np.ndarray, values: np.ndarray, target_years: list, model_type: str, bounds: list):
    """{year: (value, [low, high], r2)} for years after the series ends."""
    n = len(values)
    last_hist_year = int(years[-1])
    horizon = max(1, FORECAST_MAX_YEAR - last_hist_year, max(target_years) - last_hist_year)
    fit = _fit_series(tuple(int(v) for v in years), tuple(float(v) for v in values), horizon)
    r2, resid_std = fit["scores"].get(model_type, fit["scores"]["ensemble"])
    paths = {name: _damped(np.array(fit[name]), fit["fitted_last"][name], float(values[-1]))
             for name in ("ridge", "holt", "random_forest")}
    paths["ensemble"] = 0.45 * paths["holt"] + 0.40 * paths["ridge"] + 0.15 * paths["random_forest"]

    preds = {}
    for ty in target_years:
        h = ty - last_hist_year
        pred = _clip_bounds(float(paths[model_type][h - 1]), bounds)
        ci_half = 1.96 * resid_std * np.sqrt(1.0 + (h / float(n)) + 0.08 * h)
        preds[ty] = (round(pred, 4), [round(_clip_bounds(pred - ci_half, bounds), 4),
                                      round(_clip_bounds(pred + ci_half, bounds), 4)], round(r2, 3))
    return preds


def forecast_values(values_by_year: dict, model_type: str, end_year: int = FORECAST_MAX_YEAR, limit=None) -> dict:
    """{year: (value, [low, high], r2, fitted)} for a complete annual series, to end_year.

    A series that never changes has no trend to learn, so it is held flat and no model is fitted.
    """
    years = sorted(values_by_year)
    if len(years) < MIN_MODEL_YEARS or years != list(range(years[0], years[-1] + 1)):
        raise ValueError(f"need {MIN_MODEL_YEARS}+ consecutive years to forecast, got {years}")
    values = np.array([values_by_year[y] for y in years], dtype=float)
    targets = list(range(years[-1] + 1, end_year + 1))
    if np.ptp(values) < 1e-9:
        flat = float(values[-1])
        return {y: (flat, [flat, flat], None, False) for y in targets}
    out = _forecast_series(np.array(years), values, targets, model_type, [0, limit])
    return {y: (*out[y], True) for y in targets}


@lru_cache(maxsize=256)
def extent_forecast(store, region: str, model_type: str) -> dict:
    """{year: {value, range, r2, method, status}} for 2026-2050. Cached; treat as read-only."""
    if region == store.national:
        parts = [extent_forecast(store, s, model_type) for s in store.measured_states]
        return {year: {
            "value": sum(p[year]["value"] for p in parts),
            "range": [sum(p[year]["range"][i] for p in parts) for i in (0, 1)],
            "r2": None, "status": "forecast",
            "method": f"Sum of the {len(parts)} measured states' forecasts ({MODEL_LABELS[model_type]})",
        } for year in parts[0]}
    data_class = store.data_class(region)
    path = forecast_values(store.series(region, EXTENT), model_type, limit=store.area_limit(region))
    result = {}
    for year, (value, band, r2, fitted) in path.items():
        if fitted:
            status, method = "forecast", f"{MODEL_LABELS[model_type]}, trend damped"
        elif data_class == "estimate":
            status, method = "estimate_held_flat", "Held flat: only an estimate exists, so there is no trend"
        elif data_class == "zero":
            status, method = "ecological_zero", "Held at zero: no Kikar recorded"
        else:
            status, method = "forecast", "Held flat: the series does not change"
        if data_class != "measured":
            cell = store.cell(region, EXTENT, LAST_HISTORICAL_YEAR)
            band = [cell["value_low"], cell["value_high"]]
        result[year] = {"value": value, "range": band, "r2": r2, "status": status, "method": method}
    return result


def parameter_result(store, region: str, parameter: str, year: int, model_type: str = "ensemble") -> dict:
    """One parameter for one region and year: the dataset value up to 2025, a model forecast after."""
    spec = store.metadata["parameters"][parameter]
    series = store.series(region, parameter)
    uses_extent = spec["forecast"] in ("extent", "derived_from_extent")
    surveys = store.survey_years(region)
    if uses_extent:
        n_observed = len(surveys)
    elif spec["forecast"] == "static":
        n_observed = int(any(store.cell(region, parameter, y)["measurement_type"] == "peer_reviewed_coefficient"
                             for y in series))
    else:
        n_observed = len(series)
    # "Latest observed" only ever holds a published figure: the raw survey figure for area, never an adjusted one.
    published = {}
    for y in series:
        cell = store.cell(region, parameter, y)
        if parameter == EXTENT:
            if cell["reported_value"] is not None:
                published[y] = cell["reported_value"]
        elif cell["measurement_type"] in ("observed", "peer_reviewed_coefficient"):
            published[y] = cell["value"]
    latest_year = max(published) if published else None
    latest = published.get(latest_year)
    historical = year <= LAST_HISTORICAL_YEAR
    result = {
        "name": spec["name"], "plain_name": spec["plain_name"], "category": spec["category"],
        "polarity": spec["polarity"], "domain": spec["domain"], "unit": spec["unit"],
        "value": None, "value_low": None, "value_high": None, "reported_value": None,
        "data_class": store.data_class(region),
        "baseline_2015": series.get(FIRST_HISTORICAL_YEAR), "latest_historical_2025": series.get(LAST_HISTORICAL_YEAR),
        "latest_observed_value": latest, "latest_observed_year": latest_year,
        "cagr_2015_2025_pct": store.growth(region)["cagr_pct"] if uses_extent else None,
        "change_vs_2025_pct": None, "change_vs_latest_pct": None,
        "type": "Historical" if historical else "Predicted", "status": "not_reported",
        "measurement_type": "not_reported", "model_used": "Dataset value" if historical else "No projection",
        "r2_score": None, "methodology": spec["formula"], "source": spec["source"], "source_url": None,
        "publication_year": None, "confidence_range": None, "project_delta": 0.0,
        "n_observed_years": n_observed, "low_sample_warning": n_observed < LOW_SAMPLE_YEARS,
        "comparability_warning": store.metadata["comparability_warning"] if uses_extent and surveys else None,
        "sampling_effort_bias_warning": bool(spec.get("sampling_effort_bias_warning")), "note": spec.get("caveat"),
    }
    if historical:
        cell = store.cell(region, parameter, year)
        if cell is not None:
            result.update(
                value=cell["value"], value_low=cell["value_low"], value_high=cell["value_high"],
                reported_value=cell["reported_value"], status=cell["status"],
                measurement_type=cell["measurement_type"], source=cell["source_name"] or spec["source"],
                source_url=cell["source_url"] or None, publication_year=cell["publication_year"],
                note=cell["note"] or spec.get("caveat"))
    elif spec["forecast"] == "static":
        cell = store.cell(region, parameter, LAST_HISTORICAL_YEAR)
        result.update(value=cell["value"], status="held_constant", measurement_type="model_forecast",
                      model_used="Held at the 2025 value (a fixed study figure, not forecast)",
                      source=cell["source_name"], source_url=cell["source_url"] or None,
                      publication_year=cell["publication_year"], note=cell["note"])
    elif uses_extent:
        ahead = extent_forecast(store, region, model_type)[year]
        low, high = ahead["range"]
        if spec["forecast"] == "extent":
            value, value_low, value_high = ahead["value"], low, high
        else:
            value = derived_values(ahead["value"], spec, store.metadata["coefficients"])[0]
            value_low = derived_values(low, spec, store.metadata["coefficients"])[0]
            top = derived_values(high, spec, store.metadata["coefficients"])
            value_high = top[0] if top[2] is None else top[2]
        source_cell = store.cell(region, EXTENT, LAST_HISTORICAL_YEAR)
        result.update(value=value, value_low=value_low, value_high=value_high, status=ahead["status"],
                      measurement_type="model_forecast", model_used=ahead["method"], r2_score=ahead["r2"],
                      confidence_range=[value_low, value_high], source_url=source_cell["source_url"] or None,
                      publication_year=source_cell["publication_year"])
    elif parameter == "prosopis_gbif_occurrences":
        result.update(status="not_forecast_effort_biased",
                      note="Sighting counts reflect how often people record, so they are not projected.")
    else:
        result.update(status="not_forecast_context_only")
    base = series.get(LAST_HISTORICAL_YEAR)
    if result["value"] is not None and base:
        result["change_vs_2025_pct"] = (result["value"] - base) / base * 100.0
        result["change_vs_latest_pct"] = result["change_vs_2025_pct"]
    return result


def predict_parameters(store, state: str, year: int, model_type: str = "ensemble"):
    region = store.region(state)
    if region is None:
        raise ValueError(f"State '{state}' not found.")
    results = {pid: parameter_result(store, region, pid, year, model_type) for pid in store.metadata["parameters"]}
    return results, year <= LAST_HISTORICAL_YEAR, region


def get_parameter_full_trajectory(store, state: str, parameter: str, end_year: int, model_type: str = "ensemble"):
    if parameter not in store.metadata["parameters"]:
        raise ValueError(f"Unknown parameter: {parameter}")
    region = store.region(state)
    if region is None:
        raise ValueError(f"State '{state}' not found.")
    spec = store.metadata["parameters"][parameter]
    trajectory, previous = [], None
    for year in range(FIRST_HISTORICAL_YEAR, max(end_year, LAST_HISTORICAL_YEAR) + 1):
        item = parameter_result(store, region, parameter, year, model_type)
        value = item["value"]
        # Year-on-year change only between two adjacent years that both have values.
        yoy = (value - previous) / previous * 100.0 if value is not None and previous else None
        band = item["confidence_range"] or [None, None]
        trajectory.append({"year": year, "type": item["type"], "value": value, "value_low": item["value_low"],
                           "value_high": item["value_high"], "reported_value": item["reported_value"],
                           "status": item["status"], "measurement_type": item["measurement_type"],
                           "ci_lower": band[0], "ci_upper": band[1], "yoy_pct": yoy})
        previous = value
    final = parameter_result(store, region, parameter, end_year, model_type)
    series = store.series(region, parameter)
    return {
        "state": region, "zone": store.zone(region), "parameter_id": parameter, "parameter_name": spec["name"],
        "plain_name": spec["plain_name"], "polarity": spec["polarity"], "data_class": store.data_class(region),
        "category": spec["category"], "domain": spec["domain"], "unit": spec["unit"], "source": spec["source"],
        "methodology": spec["formula"], "model_type": model_type, "model_used": final["model_used"],
        "r2_score": final["r2_score"],
        "n_observed_years": final["n_observed_years"], "low_sample_warning": final["low_sample_warning"],
        "comparability_warning": final["comparability_warning"],
        "sampling_effort_bias_warning": final["sampling_effort_bias_warning"],
        "provenance": store.provenance(region, parameter) if spec["active"] else None,
        "summary": {
            "baseline_2015": series.get(FIRST_HISTORICAL_YEAR), "historical_2025": series.get(LAST_HISTORICAL_YEAR),
            "latest_observed_value": final["latest_observed_value"],
            "latest_observed_year": final["latest_observed_year"],
            "historical_min": min(series.values(), default=None), "historical_max": max(series.values(), default=None),
            "cagr_2015_2025_pct": final["cagr_2015_2025_pct"], "target_year": end_year,
            "target_value": final["value"], "target_status": final["status"],
            "projected_change_from_latest_pct": final["change_vs_2025_pct"] if end_year > LAST_HISTORICAL_YEAR else None,
        },
        "trajectory": trajectory,
    }
