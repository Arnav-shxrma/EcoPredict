"""Forecasting for Prosopis juliflora parameters.

The statistical models (Holt, Ridge, Random Forest and their ensemble) need at least MIN_MODEL_YEARS consecutive
annual observations. No Prosopis juliflora series currently meets that, so forecasts of invaded extent use the
survey-to-survey compound annual growth rate, and everything else is returned as null with a reason.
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
from app.forecasting.growth import COMPUTED, LOW_SAMPLE_YEARS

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
RF_SLOPE_WINDOW = 5
RF_MIN_HISTORY = 2  # a slope needs two earlier values
FIT_CACHE_SIZE = 4096
EXTENT = "prosopis_invaded_extent_sq_km"
MODEL_LABELS = {
    "ensemble": "Hybrid Ensemble (Holt Damped + Ridge + RF)",
    "holt": "Holt Damped Exponential Smoothing",
    "ridge": "Regularized Polynomial Ridge Regression",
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

    ridge_pipe = make_pipeline(PolynomialFeatures(degree=2, include_bias=False), Ridge(alpha=18.0))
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

    return {
        "scores": scores,
        "ridge": tuple(float(v) for v in ridge_future),
        "holt": tuple(float(v) for v in holt_future),
        "random_forest": tuple(float(v) for v in rf_future),
    }

def _forecast_series(years: np.ndarray, values: np.ndarray, target_years: list, model_type: str, bounds: list):
    n = len(values)
    last_hist_year = int(years[-1])
    horizon = max(1, FORECAST_MAX_YEAR - last_hist_year, max(target_years) - last_hist_year)
    fit = _fit_series(tuple(int(v) for v in years), tuple(float(v) for v in values), horizon)
    r2, resid_std = fit["scores"].get(model_type, fit["scores"]["ensemble"])

    preds = {}
    for ty in target_years:
        h = ty - last_hist_year
        p_ridge, p_holt, p_rf = fit["ridge"][h - 1], fit["holt"][h - 1], fit["random_forest"][h - 1]
        pred = p_ridge if model_type == "ridge" else (p_holt if model_type == "holt" else (p_rf if model_type == "random_forest" else 0.45 * p_holt + 0.40 * p_ridge + 0.15 * p_rf))
        pred = _clip_bounds(pred, bounds)
        ci_half = 1.96 * resid_std * np.sqrt(1.0 + (h / float(n)) + 0.08 * h)
        preds[ty] = (round(pred, 2), [round(_clip_bounds(pred - ci_half, bounds), 2), round(_clip_bounds(pred + ci_half, bounds), 2)], round(r2, 3))
    return preds

def models_applicable(series: dict) -> bool:
    years = sorted(series)
    return len(years) >= MIN_MODEL_YEARS and years == list(range(years[0], years[-1] + 1))


def project_extent(store, region: str, year: int, model_type: str):
    """(extent_sq_km or None, status, method) for a year after the observed window."""
    growth = store.growth(region)
    if growth["growth_status"] != COMPUTED:
        return None, growth["growth_status"], "No projection: fewer than two comparable survey points."
    series = {p["year"]: p["extent_sq_km"] for p in growth["extent_series"]}
    if models_applicable(series):
        years = sorted(series)
        values = np.array([series[y] for y in years])
        value = _forecast_series(np.array(years), values, [year], model_type, [0, None])[year][0]
        method = MODEL_LABELS[model_type]
    else:
        value = growth["end_extent_sq_km"] * (1.0 + growth["cagr_pct"] / 100.0) ** (year - growth["end_year"])
        method = (f"Compound growth {growth['cagr_pct']:.2f}%/yr from the {growth['start_year']} and "
                  f"{growth['end_year']} surveys; '{model_type}' not fitted (needs {MIN_MODEL_YEARS}+ consecutive years)")
    limit = store.area_limit(region)
    if limit is not None and value > limit:
        return None, "extrapolation_exceeds_state_area", method + "; result is larger than the land area"
    return value, "projected", method


def parameter_result(store, region: str, parameter: str, year: int, model_type: str = "ensemble") -> dict:
    """One parameter for one region and year: the recorded value up to 2025, a labelled projection after."""
    spec = store.metadata["parameters"][parameter]
    series = store.series(region, parameter)
    uses_extent = spec["forecast"] in ("extent", "derived_from_extent")
    growth = store.growth(region) if uses_extent else None
    n_observed = len(store.series(region, EXTENT)) if uses_extent else len(series)
    if spec["forecast"] == "static":
        n_observed = 1 if series else 0
    latest_year = max(series) if series else None
    latest = series.get(latest_year)
    historical = year <= LAST_HISTORICAL_YEAR
    result = {
        "name": spec["name"], "category": spec["category"], "polarity": spec["polarity"], "domain": spec["domain"],
        "unit": spec["unit"], "value": None, "value_low": None, "value_high": None,
        "baseline_2015": series.get(FIRST_HISTORICAL_YEAR), "latest_historical_2025": series.get(LAST_HISTORICAL_YEAR),
        "latest_observed_value": latest, "latest_observed_year": latest_year,
        "cagr_2015_2025_pct": growth["cagr_pct"] if growth else None,
        "change_vs_2025_pct": None, "change_vs_latest_pct": None,
        "type": "Historical" if historical else "Predicted", "status": "not_reported",
        "measurement_type": "not_reported", "model_used": "Recorded value" if historical else "No projection",
        "r2_score": None, "methodology": spec["formula"], "source": spec["source"], "source_url": None,
        "publication_year": None, "confidence_range": None, "project_delta": 0.0,
        "n_observed_years": n_observed, "low_sample_warning": n_observed < LOW_SAMPLE_YEARS,
        "comparability_warning": store.metadata["comparability_warning"] if uses_extent and n_observed else None,
        "sampling_effort_bias_warning": bool(spec.get("sampling_effort_bias_warning")), "note": spec.get("caveat"),
    }
    if historical:
        cell = store.cell(region, parameter, year)
        if cell is not None:
            result.update(
                value=cell["value"], value_low=cell["value_low"], value_high=cell["value_high"], status=cell["status"],
                measurement_type=cell["measurement_type"], source=cell["source_name"] or spec["source"],
                source_url=cell["source_url"] or None, publication_year=cell["publication_year"],
                note=cell["note"] or spec.get("caveat"))
    elif spec["forecast"] == "static":
        if series:
            cell = store.cell(region, parameter, latest_year)
            result.update(value=latest, status="static_coefficient", measurement_type="peer_reviewed_coefficient",
                          model_used="Time-invariant study coefficient (not a forecast)", source=cell["source_name"],
                          source_url=cell["source_url"], publication_year=cell["publication_year"], note=cell["note"])
    elif uses_extent:
        extent, status, method = project_extent(store, region, year, model_type)
        result.update(status=status, model_used=method)
        if extent is not None:
            if spec["forecast"] == "extent":
                value, low, high = extent, None, None
            else:
                value, low, high = derived_values(extent, spec, store.metadata["coefficients"])
            source_cell = store.cell(region, EXTENT, growth["end_year"])
            result.update(value=value, value_low=low, value_high=high, measurement_type="derived_from_verified",
                          source_url=source_cell["source_url"], publication_year=source_cell["publication_year"])
    elif parameter == "prosopis_gbif_occurrences":
        result.update(status="not_forecast_effort_biased",
                      note="Occurrence counts reflect observer effort and are not projected.")
    else:
        result.update(status="insufficient_data" if series else "not_reported")
    if result["value"] is not None and latest:
        result["change_vs_latest_pct"] = (result["value"] - latest) / latest * 100.0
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
        trajectory.append({"year": year, "type": item["type"], "value": value, "value_low": item["value_low"],
                           "value_high": item["value_high"], "status": item["status"],
                           "measurement_type": item["measurement_type"], "ci_lower": None, "ci_upper": None,
                           "yoy_pct": yoy})
        previous = value
    final = parameter_result(store, region, parameter, end_year, model_type)
    series = store.series(region, parameter)
    change = final["change_vs_latest_pct"] if end_year > LAST_HISTORICAL_YEAR else None
    return {
        "state": region, "zone": store.zone(region), "parameter_id": parameter, "parameter_name": spec["name"],
        "category": spec["category"], "domain": spec["domain"], "unit": spec["unit"], "source": spec["source"],
        "methodology": spec["formula"], "model_type": model_type, "model_used": final["model_used"], "r2_score": None,
        "n_observed_years": final["n_observed_years"], "low_sample_warning": final["low_sample_warning"],
        "comparability_warning": final["comparability_warning"],
        "sampling_effort_bias_warning": final["sampling_effort_bias_warning"],
        "summary": {
            "baseline_2015": series.get(FIRST_HISTORICAL_YEAR), "historical_2025": series.get(LAST_HISTORICAL_YEAR),
            "latest_observed_value": final["latest_observed_value"],
            "latest_observed_year": final["latest_observed_year"],
            "historical_min": min(series.values(), default=None), "historical_max": max(series.values(), default=None),
            "cagr_2015_2025_pct": final["cagr_2015_2025_pct"], "target_year": end_year,
            "target_value": final["value"], "target_status": final["status"],
            "projected_change_from_latest_pct": change,
        },
        "trajectory": trajectory,
    }
