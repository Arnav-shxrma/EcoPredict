import os
from functools import lru_cache
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from app import analytics
from app.chat import ChatEngine
from app.data.store import ROOT, Store
from app.schemas.schemas import (ChatRequest, ChatResponse, DayZeroResponse, KikarGrowthResponse, ModelType,
                                 PredictionRequest, PredictionResponse, SourcesResponse)
from app.forecasting.backtest import backtest as run_backtest
from app.forecasting.model import parameter_result, predict_parameters, get_parameter_full_trajectory

VERSION = "6.0.0"
app = FastAPI(title="EcoPredict AI — Verified Prosopis juliflora (Kikar) Impact API", version=VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

FRONTEND_HTML = os.path.join(ROOT, "frontend/public/index.html")
EXTENT = "prosopis_invaded_extent_sq_km"

try:
    store = Store()
except Exception:
    print(f"ERROR: could not load the verified datasets under {ROOT}. "
          "Run: python backend/app/data/build_datasets.py")
    raise
assistant = ChatEngine(store)


@app.get("/")
def serve_dashboard():
    if os.path.exists(FRONTEND_HTML):
        return FileResponse(FRONTEND_HTML)
    return {"message": "EcoPredict AI API is live", "historical_years": "2015-2025"}


@app.get("/api/health")
def health():
    return {"status": "ok", "version": VERSION, "states": len(store.states), "rows": len(store.rows)}


@app.get("/api/states")
def get_states():
    return {"states": store.states,
            "state_zones": [{"state": s, "zone": store.zone(s)} for s in store.states],
            "historical_years": [2015, 2025], "national_region": store.national}


@app.get("/api/parameters")
def get_parameters():
    return store.metadata


def _region_or_404(name):
    region = store.region(name)
    if region is None:
        raise HTTPException(status_code=404, detail=f"State '{name}' not found")
    return region


@app.get("/api/history/{state}")
def get_history(state: str):
    region = _region_or_404(state)
    history = []
    for year in range(2015, 2026):
        entry = {"state": region, "year": year, "zone": store.zone(region),
                 "data_class": store.data_class(region), "details": {}}
        for pid in store.metadata["parameters"]:
            cell = store.cell(region, pid, year)
            entry[pid] = cell["value"]
            entry["details"][pid] = {k: cell[k] for k in (
                "status", "measurement_type", "value_low", "value_high", "reported_value", "source_name", "source_url",
                "publication_year", "note")}
        history.append(entry)
    return history


def _check_parameter(parameter):
    if parameter not in store.metadata["parameters"]:
        raise HTTPException(status_code=400, detail=f"Unknown parameter '{parameter}'")


@app.get("/api/parameter-trend")
def parameter_trend(state: str = Query(...), parameter: str = Query(...), end_year: int = Query(2035, ge=2025, le=2050), model_type: ModelType = Query("ensemble")):
    try:
        return get_parameter_full_trajectory(store, state, parameter, end_year, model_type)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@lru_cache(maxsize=512)
def _comparison(parameter: str, year: int, model_type: str) -> dict:
    def entry(region):
        item = parameter_result(store, region, parameter, year, model_type)
        return {"state": region, "zone": store.zone(region), "year": year,
                **{k: item[k] for k in ("value", "unit", "type", "status", "measurement_type", "cagr_2015_2025_pct",
                                        "n_observed_years", "low_sample_warning", "latest_observed_value",
                                        "latest_observed_year", "data_class")}}

    rows = [entry(s) for s in store.states]
    rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0.0), r["state"]))
    return {"parameter": parameter, "meta": store.metadata["parameters"][parameter], "year": year,
            "model_type": model_type, "rankings": rows, "all_india": entry(store.national),
            "reported_states": sum(r["value"] is not None for r in rows)}


@app.get("/api/state-comparison")
def state_comparison(parameter: str = Query(EXTENT), year: int = Query(2025, ge=2015, le=2050), model_type: ModelType = Query("ensemble")):
    _check_parameter(parameter)
    return _comparison(parameter, year, model_type)


@app.post("/api/predict", response_model=PredictionResponse)
def predict(request: PredictionRequest):
    try:
        results, is_historical, region = predict_parameters(store, request.state, request.year, request.model_type)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    project = request.project_type or "none"
    return {
        "state": region, "zone": store.zone(region), "year": request.year,
        "is_historical": is_historical, "historical_range": "2015-2025",
        "model_type": request.model_type, "project_type": project,
        "project_scale": request.project_scale_mw_or_ha or 0.0,
        "project_effect_status": "no_project" if project == "none" else "not_supported_no_verified_coefficients",
        "results": results,
    }


@app.get("/api/kikar-growth", response_model=KikarGrowthResponse)
def kikar_growth():
    return analytics.kikar_growth(store)


@app.get("/api/day-zero", response_model=DayZeroResponse)
def day_zero():
    return analytics.day_zero_report(store)


@app.get("/api/sources", response_model=SourcesResponse)
def sources():
    keys = ("source_id", "title", "publication_year", "url", "accessed", "access_level", "supports", "limitations")
    return {
        "edition_comparability": store.metadata["comparability_warning"],
        "sources": [{**{k: s[k] for k in keys},
                     "measurement_types": sorted(store.source_measurement_types.get(s["source_id"], []))}
                    for s in store.sources],
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Data-grounded answers from local rules; no language model or outside service is involved."""
    return assistant.answer(request.message, request.state)


@app.get("/api/health-index")
def health_index():
    raise HTTPException(status_code=410, detail="The composite health index was retired: it was built from "
                        "parameters that do not measure Prosopis juliflora.")


@app.get("/api/backtest")
def backtest(state: str = Query(...)):
    """Hold-out accuracy of the area forecasts. See forecasting/backtest.py for what each test means."""
    return run_backtest(store, _region_or_404(state))
