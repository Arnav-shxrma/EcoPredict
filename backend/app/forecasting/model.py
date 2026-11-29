import warnings
from functools import lru_cache
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import PolynomialFeatures
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score

try:
    from statsmodels.tsa.holtwinters import Holt
    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False

warnings.filterwarnings("ignore")

FORECAST_MAX_YEAR = 2050
RF_SLOPE_WINDOW = 5
RF_MIN_HISTORY = 2  # a slope needs two earlier values
FIT_CACHE_SIZE = 4096  # 28 states x 22 parameters = 616 series, plus room for back-test fits

PROJECT_MODIFIERS = {
    "solar_park": {"renewable_energy_generation": 2.15, "carbon_emissions": -1.75, "pm25_concentration": -0.002, "land_degradation": 0.35},
    "afforestation": {"green_cover_increase": 1.0, "biomass_obtained": 12.5, "carbon_sequestration": 22.8, "tree_population": 0.0012, "soil_organic_carbon": 0.002, "land_degradation": -0.65, "biodiversity_pressure_index": -0.003},
    "watershed": {"groundwater_recharge": 0.85, "surface_water_availability": 1.10, "groundwater_depletion": -0.55, "water_quality_index": 0.004, "drought_vulnerability": -0.0002, "agricultural_productivity": 0.0005},
    "industrial": {"energy_consumption": 3.40, "carbon_emissions": 2.85, "water_consumption": 0.95, "groundwater_depletion": 0.45, "waste_generation": 0.65, "pm25_concentration": 0.006, "pm10_concentration": 0.011, "biodiversity_pressure_index": 0.005},
    "smart_agri": {"agricultural_productivity": 0.0012, "soil_fertility_index": 0.0008, "soil_organic_carbon": 0.0025, "water_consumption": -0.60, "groundwater_depletion": -0.45}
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

def predict_parameters(df: pd.DataFrame, state: str, year: int, metadata: dict, model_type: str = "ensemble", project_type: str = "none", project_scale: float = 0.0):
    state_df = df[df["state"].str.lower() == state.lower()].sort_values("year")
    if state_df.empty: raise ValueError(f"State '{state}' not found.")
    zone = str(state_df["zone"].iloc[0])
    hist_row = state_df[state_df["year"] == year]
    is_historical = not hist_row.empty
    years_arr = state_df["year"].values
    results = {}

    model_labels = {
        "ensemble": "Hybrid Ensemble (Holt Damped + Ridge + RF)",
        "holt": "Holt Damped Exponential Smoothing",
        "ridge": "Regularized Polynomial Ridge Regression",
        "random_forest": "Autoregressive Random Forest Regressor"
    }
    model_label = "Verified Historical Observation" if is_historical else model_labels.get(model_type, model_labels["ensemble"])
    if not HAS_STATSMODELS and model_type in ("ensemble", "holt") and not is_historical:
        model_label += " (Linear Fallback - statsmodels missing)"

    proj_mods = PROJECT_MODIFIERS.get(project_type or "none", {}) if (project_scale and project_scale > 0) else {}

    for param_id, meta in metadata["parameters"].items():
        vals = state_df[param_id].values.astype(float)
        base_2015, val_2025 = float(vals[0]), float(vals[-1])
        cagr = ((val_2025 / base_2015) ** (1.0 / max(1, len(vals) - 1)) - 1.0) * 100.0 if base_2015 > 0 else 0.0
        bounds = meta.get("bounds", [0, None])
        delta = float(proj_mods.get(param_id, 0.0) * project_scale) if proj_mods else 0.0

        if is_historical:
            # Observations are reported as recorded: project effects apply to forecast years only.
            final_val = float(hist_row[param_id].iloc[0])
            chg_vs_2025 = ((final_val - val_2025) / val_2025 * 100.0) if val_2025 != 0 else 0.0
            results[param_id] = {
                "name": meta["name"], "category": meta["category"], "domain": meta.get("domain", ""), "unit": meta["unit"],
                "value": round(final_val, 2), "baseline_2015": round(base_2015, 2), "latest_historical_2025": round(val_2025, 2),
                "cagr_2015_2025_pct": round(cagr, 2), "change_vs_2025_pct": round(chg_vs_2025, 2),
                "type": "Historical", "model_used": model_label, "r2_score": None,
                "methodology": meta.get("methodology", ""), "source": f"{meta['source']} (Observed Ref: {year})",
                "confidence_range": None, "project_delta": 0.0
            }
        else:
            fc = _forecast_series(years_arr, vals, [year], model_type, bounds)[year]
            final_val = _clip_bounds(fc[0] + delta, bounds)
            ci_adj = [round(_clip_bounds(fc[1][0] + delta, bounds), 2), round(_clip_bounds(fc[1][1] + delta, bounds), 2)]
            chg_vs_2025 = ((final_val - val_2025) / val_2025 * 100.0) if val_2025 != 0 else 0.0
            results[param_id] = {
                "name": meta["name"], "category": meta["category"], "domain": meta.get("domain", ""), "unit": meta["unit"],
                "value": round(final_val, 2), "baseline_2015": round(base_2015, 2), "latest_historical_2025": round(val_2025, 2),
                "cagr_2015_2025_pct": round(cagr, 2), "change_vs_2025_pct": round(chg_vs_2025, 2),
                "type": "Predicted", "model_used": model_label, "r2_score": fc[2],
                "methodology": f"{model_label} trained on 2015-2025 series.",
                "source": f"Forecast from {meta['source']}",
                "confidence_range": ci_adj, "project_delta": round(delta, 2)
            }
    return results, is_historical, zone

def get_parameter_full_trajectory(df: pd.DataFrame, state: str, parameter: str, end_year: int, metadata: dict, model_type: str = "ensemble"):
    if parameter not in metadata["parameters"]: raise ValueError(f"Unknown parameter: {parameter}")
    state_df = df[df["state"].str.lower() == state.lower()].sort_values("year")
    if state_df.empty: raise ValueError(f"State '{state}' not found.")
    meta = metadata["parameters"][parameter]
    bounds = meta.get("bounds", [0, None])
    years_arr = state_df["year"].values
    vals = state_df[parameter].values.astype(float)

    trajectory, prev_v = [], None
    for yr, v in zip(years_arr, vals):
        yoy = ((v - prev_v) / prev_v * 100.0) if (prev_v is not None and prev_v != 0) else 0.0
        trajectory.append({"year": int(yr), "type": "Historical", "value": round(float(v), 2), "ci_lower": None, "ci_upper": None, "yoy_pct": round(float(yoy), 2)})
        prev_v = float(v)

    last_hist_year = int(years_arr[-1])
    r2_val = None
    if end_year > last_hist_year:
        future_years = list(range(last_hist_year + 1, end_year + 1))
        fc = _forecast_series(years_arr, vals, future_years, model_type, bounds)
        for fy in future_years:
            pv, ci, r2_val = fc[fy]
            yoy = ((pv - prev_v) / prev_v * 100.0) if (prev_v is not None and prev_v != 0) else 0.0
            trajectory.append({"year": int(fy), "type": "Predicted", "value": pv, "ci_lower": ci[0], "ci_upper": ci[1], "yoy_pct": round(float(yoy), 2)})
            prev_v = pv

    base_2015, val_2025, end_val = float(vals[0]), float(vals[-1]), float(trajectory[-1]["value"])
    hist_cagr = ((val_2025 / base_2015) ** (1.0 / max(1, len(vals) - 1)) - 1.0) * 100.0 if base_2015 > 0 else 0.0
    proj_chg = ((end_val - val_2025) / val_2025 * 100.0) if val_2025 != 0 else 0.0
    return {
        "state": state_df["state"].iloc[0], "zone": state_df["zone"].iloc[0],
        "parameter_id": parameter, "parameter_name": meta["name"], "category": meta["category"],
        "domain": meta.get("domain", ""), "unit": meta["unit"], "source": meta["source"],
        "methodology": "", "model_type": model_type, "r2_score": r2_val,
        "summary": {
            "baseline_2015": round(base_2015, 2), "historical_2025": round(val_2025, 2),
            "historical_min": round(float(np.min(vals)), 2), "historical_max": round(float(np.max(vals)), 2),
            "cagr_2015_2025_pct": round(hist_cagr, 2), "target_year": end_year,
            "target_value": round(end_val, 2), "projected_change_from_2025_pct": round(proj_chg, 2),
        },
        "trajectory": trajectory,
    }
