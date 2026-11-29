# EcoPredict AI v3.1 — Environmental Impact Prediction, Trend Explorer & Insights Lab

Assesses **22 environmental parameters** (11 positive, 11 negative) for **28 Indian states** over **2015–2025** and forecasts them to **2050** with four pipelines (Hybrid Ensemble, Holt damped, polynomial Ridge, Random Forest lag), with an optional what-if **project simulator** (solar park, afforestation, watershed, smart agriculture, industrial).

## What's new in 3.1
- Refreshed theme plus a **light/dark mode** toggle (remembered in the browser).
- New tab **5. Insights Lab** (11 charts): Environmental Health Index trajectory and 28-state league table, carbon balance, groundwater extraction stage (CGWB bands), renewable-vs-PM2.5 bubble chart, regional emissions stack, top movers, forecast-model disagreement fan, honest **back-test** (train 2015–2022, test 2023–2025, vs a naive baseline), project-impact chart, and a 22×22 correlation heatmap.
- New API endpoints: `/api/health`, `/api/health-index`, `/api/backtest`.
- Fixes: `build_datasets.py` paths/file names; `statsmodels` added to requirements (real Holt model); the legacy district script no longer overwrites the main CSV.

## Structure
```
backend/app/main.py            FastAPI app (serves the dashboard at /)
backend/app/forecasting/model.py   Forecast models + project modifiers
backend/app/data/build_datasets.py Merge the 4 raw files -> processed CSV (308 rows x 25 cols)
datasets/raw/raw_*.csv         4 domain datasets (forest, water, energy, air/soil/climate)
datasets/processed/state_environmental_data.csv
datasets/metadata/metadata.json  Parameter definitions, units, bounds, sources
datasets/raw/data.csv + build_processed_dataset.py   LEGACY district data from an earlier project (unused by the app)
frontend/public/index.html     Single-file dashboard (embedded dataset, offline engine)
```

## Run
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000     # open http://localhost:8000/
```
Or just open `frontend/public/index.html` (standalone mode, needs internet for the CDN libraries).
Rebuild the processed CSV: `python backend/app/data/build_datasets.py`

## API
`GET /api/states` · `/api/parameters` · `/api/history/{state}` · `/api/parameter-trend` · `/api/state-comparison` · `POST /api/predict` · `GET /api/health` · `/api/health-index?year=` · `/api/backtest?state=`

## Limitations (please read)
- **Data provenance:** the datasets are labelled as FSI/CGWB/MNRE/CPCB/IMD-derived, but the files do not carry per-value citations. Describe them as a *compiled dataset* unless you can cite exact sources.
- Standalone mode's "Ridge" is a linear trend and "Random Forest" is a drift model; the Python backend uses the real models.
- R² and confidence bands are in-sample. Use the back-test for fair accuracy.
- Project effects are fixed per-unit coefficients, not measured outcomes. The Health Index is an unweighted screening score.
