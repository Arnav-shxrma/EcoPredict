"""Parameter audit, gap-free modelling matrix and provenance rules for the processed dataset."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

from app.data import build_datasets as build
from app.data import reconcile

DATA = Path(__file__).resolve().parents[1] / "datasets"
EXTENT = "prosopis_invaded_extent_sq_km"
RICHNESS = "native_species_richness_loss_pct"
ACTIVE = {
    EXTENT: ("driver", "sq km"),
    "prosopis_aboveground_biomass_tonnes": ("positive", "tonnes"),
    "prosopis_carbon_stock_tonnes_c": ("positive", "tonnes C"),
    RICHNESS: ("negative", "%"),
    "prosopis_soil_erosion_tonnes_per_yr": ("context", "tonnes/year"),
    "prosopis_water_consumption_bcm_yr": ("negative", "BCM/year"),
}
CONTEXT_ONLY = {
    "prosopis_trees_outside_forest_millions": ("driver", "million stems"),
    "prosopis_gbif_occurrences": ("driver", "count"),
    "prosopis_agroforestry_stem_stock_millions": ("positive", "million stems"),
}
RETIRED = ("pm25", "pm10", "waste_generation", "renewable", "carbon_emissions", "ghg", "energy_consumption",
           "temperature", "drought", "agricultural_productivity", "water_quality", "soil_fertility",
           "groundwater_recharge", "biodiversity_pressure")
TYPES = {"observed", "derived_from_verified", "interpolated_from_verified", "peer_reviewed_coefficient",
         "verified_ecological_zero"}
MEASURED = {"Andhra Pradesh", "Gujarat", "Haryana", "Punjab", "Rajasthan", "Tamil Nadu", "Uttar Pradesh"}
ESTIMATE = {"Bihar", "Chhattisgarh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Odisha",
            "Telangana", "West Bengal"}
ZERO = {"Arunachal Pradesh", "Assam", "Goa", "Himachal Pradesh", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
        "Sikkim", "Tripura", "Uttarakhand"}


def read(path):
    with open(DATA / path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_metadata():
    return json.loads((DATA / "metadata" / "metadata.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def processed():
    return read("processed/state_environmental_data.csv")


@pytest.fixture(scope="module")
def metadata():
    return load_metadata()


@pytest.fixture(scope="module")
def cells(processed):
    return {(r["state"], int(r["year"]), r["parameter"]): r for r in processed}


def test_only_kikar_parameters_exist(client, processed, metadata):
    served = client.get("/api/parameters").json()
    for parameters in (metadata["parameters"], served["parameters"]):
        assert set(parameters) == set(ACTIVE) | set(CONTEXT_ONLY)
        for pid, (polarity, unit) in {**ACTIVE, **CONTEXT_ONLY}.items():
            spec = parameters[pid]
            assert (spec["polarity"], spec["unit"], spec["active"]) == (polarity, unit, pid in ACTIVE)
            assert spec["citations"] and spec["formula"] and spec["plain_name"]
        text = json.dumps(parameters).lower()
        assert not [word for word in RETIRED if word in text]
    assert {r["parameter"] for r in processed} == set(ACTIVE) | set(CONTEXT_ONLY)
    assert served["parameters"]["prosopis_gbif_occurrences"]["sampling_effort_bias_warning"] is True


def test_soil_loss_is_not_presented_as_a_kikar_harm(metadata):
    spec = metadata["parameters"]["prosopis_soil_erosion_tonnes_per_yr"]
    assert spec["polarity"] == "context" and "not a kikar harm" in spec["name"].lower()
    assert "lower than in the comparison forest" in spec["caveat"]
    negative = {p for p, s in metadata["parameters"].items() if s["polarity"] == "negative"}
    assert negative == {RICHNESS, "prosopis_water_consumption_bcm_yr"}


def test_every_region_year_parameter_cell_exists_once(processed):
    keys = [(r["state"], r["year"], r["parameter"]) for r in processed]
    assert len(keys) == len(set(keys)) == 29 * 11 * 9
    assert len({r["state"] for r in processed}) == 29 and "All-India" in {r["state"] for r in processed}


def test_active_matrix_has_no_gaps_and_every_value_is_tagged(processed):
    active = [r for r in processed if r["parameter"] in ACTIVE]
    assert len(active) == 29 * 11 * len(ACTIVE)
    for r in active:
        assert r["value"] != "", r
        assert r["measurement_type"] in TYPES, r


def test_every_number_has_provenance_and_context_gaps_stay_empty(processed):
    for r in processed:
        if r["value"]:
            assert r["measurement_type"] in TYPES, r
            assert r["source_name"] and r["source_url"].startswith("http") and r["publication_year"], r
            if r["parameter"] in ("prosopis_aboveground_biomass_tonnes", "prosopis_carbon_stock_tonnes_c",
                                  "prosopis_soil_erosion_tonnes_per_yr", "prosopis_water_consumption_bcm_yr"):
                assert r["coefficient_source_url"].startswith("http") and r["coefficient_publication_year"], r
        else:
            assert r["parameter"] in CONTEXT_ONLY
            assert r["measurement_type"] == "not_reported" and "not_reported" in r["status"], r


def test_nothing_estimated_or_adjusted_is_labelled_observed(processed):
    catalog = read("verified/prosopis_juliflora_data.csv")
    published = {(r["state"], r["year"]): float(r["value"]) for r in catalog
                 if r["metric"] == "invasive_extent_forest" and r["value"]}
    observed = [r for r in processed if r["parameter"] == EXTENT and r["measurement_type"] == "observed"]
    assert {(r["state"], r["year"]) for r in observed} == {
        (s, "2019") for s in ("Andhra Pradesh", "Gujarat", "Haryana", "Rajasthan")}
    for r in observed:
        assert float(r["value"]) == float(r["reported_value"]) == published[(r["state"], r["year"])]
    # Every official figure is kept unchanged beside the modelled value, and only where one was published.
    kept = {(r["state"], r["year"]): float(r["reported_value"]) for r in processed
            if r["parameter"] == EXTENT and r["reported_value"]}
    assert kept == {key: value for key, value in published.items() if key[0] != "Delhi"}


def test_state_classes_and_their_tags(metadata, cells):
    classes = {s: c["data_class"] for s, c in metadata["state_classes"].items()}
    assert {s for s, c in classes.items() if c == "measured"} == MEASURED
    assert {s for s, c in classes.items() if c == "estimate"} == ESTIMATE
    assert {s for s, c in classes.items() if c == "zero"} == ZERO
    for state in ZERO:
        assert metadata["state_classes"][state]["gbif_records_2015_2025"] == 0
        for year in range(2015, 2026):
            for pid in ACTIVE:
                cell = cells[(state, year, pid)]
                assert float(cell["value"]) == 0 and cell["measurement_type"] == "verified_ecological_zero", cell
    for state in ESTIMATE:
        limit = metadata["state_classes"][state]["reporting_limit"]["limit"]
        for year in range(2015, 2026):
            cell = cells[(state, year, EXTENT)]
            assert cell["measurement_type"] == "interpolated_from_verified" and cell["status"] == "proxy_estimate"
            assert float(cell["value"]) == pytest.approx(limit / 2, abs=1e-5)
            assert float(cell["value_low"]) == 0 and float(cell["value_high"]) == pytest.approx(limit, abs=1e-5)


def test_edition_factors_come_from_other_species(metadata):
    tables = read("verified/isfr_invasive_tables.csv")
    factors = reconcile.edition_factors(tables)
    assert factors[2021]["n_pairs"] == 16 and 0.49 < factors[2021]["factor"] < 0.52
    assert factors[2023]["n_pairs"] == 89 and factors[2023]["factor"] == pytest.approx(2.173, abs=0.001)
    without_kikar = [r for r in tables if "Prosopis" not in r["species"]]
    assert reconcile.edition_factors(without_kikar) == factors
    for edition, stored in metadata["reconciliation"]["edition_factors"].items():
        assert stored["factor"] == pytest.approx(factors[int(edition)]["factor"])
    for state in MEASURED | ESTIMATE | ZERO:
        assert {int(r["edition"]) for r in tables if r["state"] == state} >= {2019, 2023}
    for r in tables:
        assert r["measurement_type"] == "observed" and r["source_url"].startswith("http") and r["publication_year"]


def test_reconciled_series_for_rajasthan(metadata, cells):
    factors = {int(k): v["factor"] for k, v in metadata["reconciliation"]["edition_factors"].items()}
    value = {year: float(cells[("Rajasthan", year, EXTENT)]["value"]) for year in range(2015, 2026)}
    assert value[2019] == 162
    assert value[2021] == pytest.approx(83 / factors[2021], abs=1e-5)
    assert value[2023] == pytest.approx(642.73 / factors[2023], abs=1e-5) == value[2025]
    assert value[2020] == pytest.approx((value[2019] + value[2021]) / 2, abs=1e-5)
    assert cells[("Rajasthan", 2023, EXTENT)]["measurement_type"] == "derived_from_verified"
    assert cells[("Rajasthan", 2022, EXTENT)]["measurement_type"] == "interpolated_from_verified"


def test_all_india_adds_only_measured_states(cells):
    for year in range(2015, 2026):
        total = sum(float(cells[(s, year, EXTENT)]["value"]) for s in MEASURED)
        assert float(cells[("All-India", year, EXTENT)]["value"]) == pytest.approx(total, abs=1e-4)


def test_derived_values_follow_the_formulas(processed, cells):
    for r in (r for r in processed if r["parameter"] == EXTENT):
        extent, key = float(r["value"]), (r["state"], int(r["year"]))
        value = lambda pid, column="value": float(cells[(*key, pid)][column])
        assert value("prosopis_aboveground_biomass_tonnes") == pytest.approx(extent * 100 * 56, abs=0.01)
        assert value("prosopis_carbon_stock_tonnes_c") == pytest.approx(extent * 100 * 32, abs=0.01)
        assert value("prosopis_soil_erosion_tonnes_per_yr") == pytest.approx(extent * 100 * 7.52, abs=0.01)
        assert value("prosopis_water_consumption_bcm_yr") == pytest.approx(extent * 1241 / 1e6, abs=1e-5)
        upper = float(r["value_high"] or r["value"])
        assert value("prosopis_water_consumption_bcm_yr", "value_high") == pytest.approx(upper * 1350 / 1e6, abs=1e-5)


def test_survey_occupancy_file():
    rows = read("verified/prosopis_occupancy_wii.csv")
    assert [int(r["survey_year"]) for r in rows] == [2006, 2010, 2014, 2018, 2022]
    for r in rows:
        ratio = int(r["grid_cells_with_prosopis"]) / int(r["grid_cells_surveyed"])
        assert float(r["naive_occupancy"]) == pytest.approx(ratio, abs=1e-6)
        assert r["measurement_type"] == "derived_from_verified" and r["source_url"].startswith("https://doi.org/")


def test_richness_coefficient_tags(cells):
    for state, value in (("Gujarat", 54), ("Punjab", 63), ("Rajasthan", 78)):
        cell = cells[(state, 2020, RICHNESS)]
        assert float(cell["value"]) == value and cell["measurement_type"] == "peer_reviewed_coefficient"
    stand_in = cells[("Tamil Nadu", 2020, RICHNESS)]
    assert stand_in["measurement_type"] == "interpolated_from_verified" and "stand-in" in stand_in["note"]


# Net availability for future use, annual extractable, extraction, stage: CGWB 2025 Annexure I, as printed.
GWRA_2025 = {
    "Andhra Pradesh": (17.37, 25.02, 7.88, 31.51), "Gujarat": (11.97, 25.61, 14.33, 55.95),
    "Haryana": (1.11, 9.30, 12.72, 136.75), "Punjab": (1.86, 16.80, 26.27, 156.36),
    "Rajasthan": (0.93, 11.62, 17.10, 147.11), "Tamil Nadu": (7.32, 20.46, 15.04, 73.50),
    "Uttar Pradesh": (20.53, 66.97, 46.89, 70.00), "All-India": (186.49, 407.75, 247.22, 60.63),
}
CGWB_COLUMNS = ("net_gw_availability_future_bcm", "annual_extractable_gw_bcm", "current_annual_extraction_bcm",
                "stage_of_extraction_pct")


def test_gwra_2025_values_are_loaded(store, processed):
    rows = read("verified/cgwb_groundwater_data.csv")
    latest = {r["state"]: r for r in rows if r["assessment_year"] == "2025"}
    assert set(latest) == {r["state"] for r in processed}
    for state, r in latest.items():
        assert r["source_url"] == "https://cgwb.gov.in/GWRA/GWRA_2025.pdf" and r["measurement_type"] == "observed"
        assert all(r[column] != "" for column in CGWB_COLUMNS)
        assert store.cgwb[state]["assessment_year"] == 2025
    for state, expected in GWRA_2025.items():
        assert tuple(float(latest[state][c]) for c in CGWB_COLUMNS) == expected
    # State rows plus union territories make the grand total, so states alone must not exceed it.
    assert sum(float(r["annual_extractable_gw_bcm"]) for s, r in latest.items() if s != "All-India") <= 407.75


def test_gwra_2025_rows_match_the_pdf_when_it_is_present():
    pytest.importorskip("pypdf")
    spec = importlib.util.spec_from_file_location("fetch_gwra", DATA / "verified" / "fetch_cgwb_gwra.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not Path(module.DEFAULT_PDF).exists():
        pytest.skip("GWRA_2025.pdf is kept locally and is not in this checkout")
    table = module.parse(module.read_page(module.DEFAULT_PDF))
    latest = {r["state"]: r for r in read("verified/cgwb_groundwater_data.csv") if r["assessment_year"] == "2025"}
    assert len(table) == 29
    for state, values in table.items():
        assert {k: latest[state][k] for k in values} == values


def test_earlier_groundwater_years_are_untouched():
    rows = read("verified/cgwb_groundwater_data.csv")
    assert sorted({r["assessment_year"] for r in rows}) == ["2017", "2020", "2022", "2023", "2024", "2025"]
    assert all(r["net_gw_availability_future_bcm"] == "" for r in rows if r["assessment_year"] != "2025")


def test_gbif_snapshot_carries_provenance():
    snapshot = json.loads((DATA / "verified" / "gbif_snapshot.json").read_text(encoding="utf-8"))
    assert snapshot["source_url"].startswith("http") and snapshot["publication_year"]
    assert snapshot["measurement_type"] == "observed" and snapshot["source_name"]


def test_committed_dataset_is_exactly_what_the_builder_produces(tmp_path):
    build.main(str(tmp_path / "data.csv"), str(tmp_path / "meta.json"))
    for built, committed in (("data.csv", "processed/state_environmental_data.csv"), ("meta.json", "metadata/metadata.json")):
        assert (tmp_path / built).read_bytes() == (DATA / committed).read_bytes().replace(b"\r\n", b"\n"), committed


def test_old_data_is_archived_not_loaded():
    assert not list((DATA / "raw").glob("*.csv"))
    for module in ("app.data.store", "app.data.build_datasets", "app.main"):
        source = Path(importlib.util.find_spec(module).origin).read_text(encoding="utf-8")
        assert "archive" not in source and "raw_" not in source and "data.csv\"), \"raw\"" not in source
