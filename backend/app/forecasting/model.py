import warnings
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

def _forecast_series(years: np.ndarray, values: np.ndarray, target_years: list, model_type: str, bounds: list):
    X = (years - years[0]).reshape(-1, 1).astype(float)
    y = values.astype(float)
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

    slopes = np.gradient(y)
    X_rf = np.column_stack([np.arange(n), np.roll(y, 1), np.roll(slopes, 1)])
    X_rf[0, 1] = y[0]; X_rf[0, 2] = slopes[0]
    rf = RandomForestRegressor(n_estimators=80, max_depth=4, random_state=42)
    rf.fit(X_rf, y)
    recent_slope = float(np.mean(np.diff(y[-5:])))

    if model_type == "ridge":
        y_hat_in = y_fit_ridge
    elif model_type == "holt":
        y_hat_in = y_fit_holt
    elif model_type == "random_forest":
        y_hat_in = 0.5 * rf.predict(X_rf) + 0.5 * y_fit_ridge
    else:
        y_hat_in = 0.45 * y_fit_holt + 0.40 * y_fit_ridge + 0.15 * rf.predict(X_rf)

    r2 = float(np.clip(r2_score(y, y_hat_in), 0.0, 0.999)) if np.std(y) > 1e-9 else 0.95
    resid_std = max(float(np.std(y - y_hat_in, ddof=1)) if n > 2 else float(abs(y[-1]) * 0.04), abs(y[-1]) * 0.015)

    last_hist_year = int(years[-1])
    max_h = max(1, max(target_years) - last_hist_year)
    holt_future = holt_model.forecast(max_h) if holt_model is not None else np.array([y[-1] + recent_slope * h for h in range(1, max_h + 1)])

    rf_future, prev_val = [], y[-1]
    for h in range(1, max_h + 1):
        rf_base = float(rf.predict([[n - 1 + h, prev_val, recent_slope]])[0])
        rf_step = 0.35 * rf_base + 0.65 * (prev_val + recent_slope)
        rf_future.append(rf_step)
        prev_val = rf_step

    preds = {}
    for ty in target_years:
        h = ty - last_hist_year
        p_ridge = float(ridge_pipe.predict([[float(ty - years[0])]])[0])
        p_holt = float(holt_future[h - 1])
        p_rf = float(rf_future[h - 1])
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
            raw_val = float(hist_row[param_id].iloc[0])
            final_val = _clip_bounds(raw_val + delta, bounds)
            chg_vs_2025 = ((final_val - val_2025) / val_2025 * 100.0) if val_2025 != 0 else 0.0
            results[param_id] = {
                "name": meta["name"], "category": meta["category"], "domain": meta.get("domain", ""), "unit": meta["unit"],
                "value": round(final_val, 2), "baseline_2015": round(base_2015, 2), "latest_historical_2025": round(val_2025, 2),
                "cagr_2015_2025_pct": round(cagr, 2), "change_vs_2025_pct": round(chg_vs_2025, 2),
                "type": "Historical", "model_used": model_label, "r2_score": None,
                "methodology": meta.get("methodology", ""), "source": f"{meta['source']} (Observed Ref: {year})",
                "confidence_range": None, "project_delta": round(delta, 2)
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
