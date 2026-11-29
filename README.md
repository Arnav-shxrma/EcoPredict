# EcoPredict — Kikar (*Prosopis juliflora*) Impact Explorer

A local web app that shows where Kikar is recorded in India, what it gives (wood, carbon), what it costs (water, native
plant species), how it may spread to 2050, and when unchecked spread could outrun India's spare groundwater.

It covers **one species only**, *Prosopis juliflora* (synonym *Neltuma juliflora*), for **28 states and an All-India
roll-up**, years **2015–2025**, with forecasts to **2050**.

> **Read this first.** Very little Kikar data exists. Of the 1,914 modelled 2015–2025 values, **4 are directly
> observed**; the rest are calculated, filled in between surveys, study figures, or zeros from absent records. Back-tests
> show the models do **no better than assuming no change**. Treat forecasts and Day Zero years as screening warnings, not
> facts, and do not use them for decisions.

## Quick start

Needs Python 3.11 and internet access in the browser (the page loads Tailwind, Chart.js and jsPDF from public CDNs).

```powershell
pip install -r backend/requirements.txt
```

```powershell
cd backend
```

```powershell
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000/**. Interactive API documentation is at **http://localhost:8000/docs**.

## Tests

From the project root:

```powershell
python -m pytest
```

The check that re-reads the groundwater PDF is skipped unless `pypdf` is installed and `datasets/raw/GWRA_2025.pdf` is
present.

## What is in the dashboard

| Area | Contents |
|---|---|
| 1. Executive Impact Dashboard | Key figures, selected-state and All-India Day Zero, All-India water-demand chart, benefits and costs, growth by state, selected-state water chart, collapsible matrix, water-balance and source panels, parameter cards |
| 2. State Kikar Trend Explorer | One measure for one or two states, 2015–2050, with official survey dots and a likely range |
| 3. All-India 28-State Comparison | Ranking and regional averages |
| 4. Executive Report & PDF Preview | Printable summary and PDF export |
| 5. Insights Lab | Raw survey figures, sighting reports, share of spare water used, Day Zero under different assumptions |
| EcoPredict Assistant | Floating chat panel (see below) |

Every chart has a three-line "What this graph says" box and an **Enlarge** view. Light and dark themes are supported.

## Data sources

| Source | Used for | File in `datasets/verified/` |
|---|---|---|
| Forest Survey of India, *India State of Forest Report* [2019](http://fsi.nic.in/isfr-volume-ii), [2021](https://fsi.nic.in/isfr-2021/chapter-13.pdf), [2023](http://fsi.nic.in/uploads/isfr2023/isfr_book_eng-vol-2_2023.pdf) | Published Kikar area inside recorded forest; other invasive species for the edition adjustment | `prosopis_juliflora_data.csv`, `isfr_invasive_tables.csv` |
| CGWB, *Dynamic Ground Water Resources of India, 2025* ([`GWRA_2025.pdf`](https://cgwb.gov.in/GWRA/GWRA_2025.pdf), Annexure I, PDF page 169) | Extractable resource, extraction, spare water for future use, stage of extraction | `cgwb_groundwater_data.csv` |
| RBI Handbook of Statistics on Indian States 2024-25, Table 107 | Groundwater for 2017–2024 (history only) | `cgwb_groundwater_data.csv` |
| Jhala, Qureshi & Mungi, [Trends in invasive plants in India](https://doi.org/10.5281/zenodo.17287410) (Zenodo, CC BY 4.0), 2006–2022 | National share of survey cells with Kikar (no locations, so national only) | `prosopis_occupancy_wii.csv` |
| [GBIF](https://www.gbif.org/occurrence/search?country=IN&taxon_key=5358460) occurrence records | Sighting counts; presence evidence | `gbif_snapshot.json` |
| [Akil Prasath et al. 2024](https://doi.org/10.1038/s41598-024-55294-0) (Tamil Nadu) | Biomass, carbon and modelled soil loss per hectare | catalog |
| [Kaur et al. 2012](https://doi.org/10.1371/journal.pone.0044966) | Fewer native plant species under Kikar | catalog |
| [Shiferaw et al. 2021](https://doi.org/10.1038/s41598-021-81776-6) (**Ethiopia**) | Water use per area | catalog |
| [Tamil Nadu invasive-plant policy 2022](https://era-india.org/wp-content/uploads/2022/05/TN-PIPER_plants-invasive-species-list.pdf) | Two forest-department area estimates, recorded but not modelled | catalog |

`sources_catalog.json` lists every source consulted, how it was read, and its limits. The page and
`GET /api/sources` show the same list.

## How the 2015–2025 matrix is built

Every value carries a `measurement_type`:

| Tag | Meaning |
|---|---|
| `observed` | A published figure used unchanged |
| `derived_from_verified` | Calculated from a published figure (for example after the edition adjustment) |
| `interpolated_from_verified` | Filled in between or beyond surveys, or a stand-in value |
| `peer_reviewed_coefficient` | A study figure |
| `verified_ecological_zero` | Recorded as zero: no sightings and not in the survey tables (absence of records, not proof) |

Forecasts after 2025 are tagged `model_forecast`. Official survey figures are always kept beside the modelled value in
`reported_value`.

**Survey editions are not like-for-like.** Across other invasive species, 2021 figures run at about 0.50 times 2019 and
2023 figures at about 2.17 times (with a wide spread). Each Kikar figure is divided by its edition's typical ratio, so
all areas sit on the 2019 scale.

| State group | States | Area values |
|---|---|---|
| Published area (7) | Andhra Pradesh, Gujarat, Haryana, Punjab, Rajasthan, Tamil Nadu, Uttar Pradesh | Adjusted survey figures; gaps follow interpolation and the national survey trend |
| Area not mapped (10) | Bihar, Chhattisgarh, Jharkhand, Karnataka, Kerala, Madhya Pradesh, Maharashtra, Odisha, Telangana, West Bengal | Half the survey's reporting limit, held flat; excluded from All-India and Day Zero |
| No records (11) | Arunachal Pradesh, Assam, Goa, Himachal Pradesh, Manipur, Meghalaya, Mizoram, Nagaland, Sikkim, Tripura, Uttarakhand | Zero |

**All-India is the sum of the seven states with a published area.** It is not a full national total.

Nine measures are held; six are modelled and forecast (area, biomass, carbon, water use, native species loss, soil
loss). Sighting counts, tree counts and farm stems are context only and keep their gaps. Soil loss is background: the
source study found it lower on Kikar land than in forest.

## Forecasting

Holt damped smoothing, a regularised linear trend (Ridge), an autoregressive Random Forest and their ensemble are fitted
to each measured state's 2015–2025 area. Each later year's change is damped by 0.9 to keep long extrapolations bounded.
Unmapped and zero states are held flat. Derived measures follow the area.

`GET /api/backtest` reports two tests: against **later official surveys** (the meaningful one, only 8 points) and a
rolling test on the filled series (mostly measures agreement with filled values).

## Day Zero methodology

A screening calculation, not a hydrological model and not a date when taps run dry.

```
water use (BCM/yr)  = area (sq km) x water use (mm/yr) x 1000 / 1,000,000,000      headline 1,241 mm
area(t)             = min(area_2025 x (1 + r)^t, land area)                         r = 2015-2025 yearly growth, if r > 0
excess(t)           = max(0, water use(t) - spare groundwater)                      CGWB 2025 net availability
Day Zero            = first year the running sum of excess >= one year of extractable groundwater (200-year limit)
```

- **State Day Zero:** only states with a published area and growing Kikar get a date.
- **All-India, net trend:** total area is not growing, so there is no date.
- **All-India, uncontrolled spread:** growing states keep compounding (capped at their land area), all other measured
  states stay at their 2025 area, and the summed water use is compared with India's spare groundwater (186.49 BCM).

Current results: **Rajasthan 2065**; **All-India uncontrolled spread 2169** (144 years). The All-India date requires
Rajasthan's Kikar to cover about two-thirds of the state, and it ranges from 2085 to no date at all as assumptions
change. If the area follows the damped forecast instead, there is no date.

Known biases: all water use is treated as groundwater; the water figure comes from Ethiopia; existing Kikar use is
already inside the measured water balance; Kikar outside forests is not counted.

## EcoPredict Assistant

`POST /api/chat` with `{"message": "...", "state": "Rajasthan"}` (the state is optional context). It uses plain matching
rules over this project's data: **no language model, API key or outside service**. It returns
`{answer, matched_topic, referenced_entities, suggested_followups}`.

It handles state and All-India figures, forecasts, Day Zero, comparisons, rankings, units and method, sources and
limitations, and what-if arithmetic such as *"What if Rajasthan reduces Kikar by 30%?"* or *"What if Rajasthan slows
growth by 50%?"*. What-ifs assume removed Kikar does not regrow. When it cannot match a question it says so. It does not
understand free-form language beyond these topics.

The dashboard's older *Project Simulator* menu stays switched off: no verified study links those projects to Kikar.

## API

| Method and path | Returns |
|---|---|
| `GET /` | The dashboard |
| `GET /api/health` | Status, version, row count |
| `GET /api/states` | States, zones, years |
| `GET /api/parameters` | Parameter definitions, formulas, coefficients, state groups, adjustment factors |
| `GET /api/history/{state}` | 2015–2025 values with provenance |
| `GET /api/parameter-trend?state=&parameter=&end_year=&model_type=` | One series to 2050 |
| `GET /api/state-comparison?parameter=&year=&model_type=` | All states ranked |
| `POST /api/predict` | All parameters for a region and year (2015–2050) |
| `GET /api/kikar-growth` | Growth, linked benefits and costs, data confidence |
| `GET /api/day-zero` | Day Zero per state and All-India, including `all_india.uncontrolled_spread`, method and caveats |
| `GET /api/sources` | Sources and citations |
| `GET /api/backtest?state=` | Back-test results |
| `POST /api/chat` | Assistant answer |
| `GET /api/health-index` | `410 Gone` (retired) |

## Architecture

A FastAPI backend loads CSV and JSON files into memory at start-up; a single HTML page calls it. There is no database.

```
backend/app/main.py                FastAPI app and routes
backend/app/chat.py                Assistant: question matching and answers
backend/app/analytics.py           Growth, impact and Day Zero reports
backend/app/data/store.py          In-memory data access
backend/app/data/build_datasets.py Builds the processed matrix and metadata
backend/app/data/reconcile.py      Edition adjustment, gap filling, state groups
backend/app/forecasting/           model.py, growth.py, day_zero.py, backtest.py
backend/app/schemas/schemas.py     Request and response models
frontend/public/index.html         The whole dashboard
datasets/verified/                 Transcribed inputs and the scripts that build them
datasets/processed/                state_environmental_data.csv
datasets/metadata/                 metadata.json
datasets/archive/                  Retired synthetic 22-parameter data (not used)
datasets/raw/                      Local source PDFs (not stored in git)
tests/                             pytest suite
```

## Rebuilding the data

Only needed after changing an input. Run from the project root, in this order.

```powershell
python datasets/verified/build_catalog.py
```

```powershell
python backend/app/data/build_datasets.py
```

Optional input refreshes:

- Groundwater 2025: place the CGWB PDF at `datasets/raw/GWRA_2025.pdf`, run `pip install pypdf==5.1.0`, then
  `python datasets/verified/fetch_cgwb_gwra.py` (the script checks the file's SHA-256).
- National survey: download `occupancy_matrix.xlsx` from Zenodo, then
  `python datasets/verified/build_occupancy.py path/to/occupancy_matrix.xlsx`.
- GBIF snapshot and RBI table: `fetch_gbif_snapshot.py`, `fetch_cgwb_rbi.py`. The RBI script rewrites the groundwater
  file, so run the 2025 script again afterwards.

`isfr_invasive_tables.csv` was transcribed from the forest survey chapters; each row cites its page.
