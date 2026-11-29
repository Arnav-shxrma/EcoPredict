import os
import json
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from app.schemas.schemas import ModelType, PredictionRequest, PredictionResponse
from app.forecasting.model import predict_parameters, get_parameter_full_trajectory, _forecast_series

app = FastAPI(title="EcoPredict AI v3.0 — Environmental Impact Prediction, Trend & Report API", version="3.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

# Corrected base path resolution (dirname of app/main.py is app, so up 2 levels reaches environmental-impact-predictor)
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DATA_PATH = os.path.join(BASE_DIR, "datasets/processed/state_environmental_data.csv")
METADATA_PATH = os.path.join(BASE_DIR, "datasets/metadata/metadata.json")
FRONTEND_HTML = os.path.join(BASE_DIR, "frontend/public/index.html")

try:
    df_data = pd.read_csv(DATA_PATH)
    with open(METADATA_PATH, "r") as f:
        metadata = json.load(f)
except Exception as e:
    # Diagnostic helper to find correct directory path in terminal
    print(f"ERROR: Could not load data from {DATA_PATH} or {METADATA_PATH}.")
    print(f"Current main.py location: {os.path.abspath(__file__)}")
    print(f"Calculated BASE_DIR: {BASE_DIR}")
    raise e

@app.get("/")
def serve_dashboard():
    if os.path.exists(FRONTEND_HTML):
        return FileResponse(FRONTEND_HTML)
    return {"message": "EcoPredict AI v3.0 API is live", "historical_years": "2015-2025"}

@app.get("/api/states")
def get_states():
    state_zones = df_data[["state", "zone"]].drop_duplicates().sort_values("state").to_dict(orient="records")
    return {"states": [r["state"] for r in state_zones], "state_zones": state_zones, "historical_years": [2015, 2025]}

@app.get("/api/parameters")
def get_parameters():
    return metadata

@app.get("/api/history/{state}")
def get_history(state: str):
    state_df = df_data[df_data["state"].str.lower() == state.lower()].sort_values("year")
    if state_df.empty:
        raise HTTPException(status_code=404, detail=f"State '{state}' not found")
    return state_df.to_dict(orient="records")

@app.get("/api/parameter-trend")
def parameter_trend(state: str = Query(...), parameter: str = Query(...), end_year: int = Query(2035, ge=2025, le=2050), model_type: ModelType = Query("ensemble")):
    try:
        return get_parameter_full_trajectory(df_data, state, parameter, end_year, metadata, model_type)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/state-comparison")
def state_comparison(parameter: str = Query("carbon_sequestration"), year: int = Query(2025, ge=2015, le=2050), model_type: ModelType = Query("ensemble")):
    if parameter not in metadata["parameters"]:
        raise HTTPException(status_code=400, detail=f"Unknown parameter '{parameter}'")
    rows = []
    for st in sorted(df_data["state"].unique()):
        res, _, zone = predict_parameters(df_data, st, year, metadata, model_type=model_type)
        p = res[parameter]
        rows.append({"state": st, "zone": zone, "year": year, "value": p["value"], "unit": p["unit"], "type": p["type"], "cagr_2015_2025_pct": p["cagr_2015_2025_pct"]})
    rows.sort(key=lambda r: r["value"], reverse=True)
    return {"parameter": parameter, "meta": metadata["parameters"][parameter], "year": year, "rankings": rows}

@app.post("/api/predict", response_model=PredictionResponse)
def predict(request: PredictionRequest):
    try:
        results, is_historical, zone = predict_parameters(
            df_data, request.state.strip(), request.year, metadata,
            model_type=request.model_type, project_type=request.project_type or "none",
            project_scale=request.project_scale_mw_or_ha or 0.0,
        )
        return {
            "state": request.state.strip(), "zone": zone, "year": request.year,
            "is_historical": is_historical, "historical_range": "2015-2025",
            "model_type": request.model_type, "project_type": request.project_type or "none",
            "project_scale": request.project_scale_mw_or_ha or 0.0, "results": results,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "3.1.0", "states": int(df_data["state"].nunique()), "rows": int(len(df_data))}

def _ehi(r):
    gw = r["groundwater_depletion"]["value"] / max(1.0, r["groundwater_recharge"]["value"]) * 100
    re = r["renewable_energy_generation"]["value"] / max(1.0, r["energy_consumption"]["value"]) * 100
    s = [min(100, r["soil_fertility_index"]["value"] * 10), r["water_quality_index"]["value"], min(100, re * 1.4),
         max(10, 100 - r["pm25_concentration"]["value"]), max(10, 100 - gw * 0.55), max(10, 100 - r["biodiversity_pressure_index"]["value"])]
    return round(float(np.mean(s)), 1)

@app.get("/api/health-index")
def health_index(year: int = Query(2025, ge=2015, le=2050), model_type: ModelType = Query("ensemble")):
    """Environmental Health Index (0-100 composite) for all states, ranked."""
    rows = []
    for st in sorted(df_data["state"].unique()):
        res, _, zone = predict_parameters(df_data, st, year, metadata, model_type=model_type)
        rows.append({"state": st, "zone": zone, "year": year, "health_index": _ehi(res)})
    rows.sort(key=lambda r: r["health_index"], reverse=True)
    return {"year": year, "model_type": model_type, "rankings": rows}

@app.get("/api/backtest")
def backtest(state: str = Query(...)):
    """Train on 2015-2022, score on 2023-2025 (mean absolute % error across the 22 parameters)."""
    sdf = df_data[df_data["state"].str.lower() == state.lower()].sort_values("year")
    if sdf.empty:
        raise HTTPException(status_code=404, detail=f"State '{state}' not found")
    yrs = sdf["year"].values[:8]
    out = {m: [] for m in ["naive", "ensemble", "holt", "ridge", "random_forest"]}
    for pid, meta in metadata["parameters"].items():
        v = sdf[pid].values.astype(float)
        act = v[8:]
        for m in out:
            if m == "naive":
                pr = [v[7]] * 3
            else:
                fc = _forecast_series(yrs, v[:8], [2023, 2024, 2025], m, meta.get("bounds", [0, None]))
                pr = [fc[y][0] for y in (2023, 2024, 2025)]
            ape = [abs(p - a) / abs(a) for p, a in zip(pr, act) if abs(a) > 1e-9]
            if ape:
                out[m].append(100 * float(np.mean(ape)))
    return {"state": sdf["state"].iloc[0], "train": "2015-2022", "test": "2023-2025",
            "mape_pct": {m: round(float(np.mean(x)), 2) for m, x in out.items()}}
