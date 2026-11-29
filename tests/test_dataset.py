"""Parameter audit and provenance rules for the processed dataset, metadata and groundwater table."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

from app.data import build_datasets as build

DATA = Path(__file__).resolve().parents[1] / "datasets"
PARAMETERS = {
    "prosopis_invaded_extent_sq_km": ("driver", "sq km", "observed"),
    "prosopis_trees_outside_forest_millions": ("driver", "million stems", "observed"),
    "prosopis_gbif_occurrences": ("driver", "count", "observed"),
    "prosopis_aboveground_biomass_tonnes": ("positive", "tonnes", "derived_from_verified"),
    "prosopis_carbon_stock_tonnes_c": ("positive", "tonnes C", "derived_from_verified"),
    "prosopis_agroforestry_stem_stock_millions": ("positive", "million stems", "observed"),
    "native_species_richness_loss_pct": ("negative", "%", "peer_reviewed_coefficient"),
    "prosopis_soil_erosion_tonnes_per_yr": ("negative", "tonnes/year", "derived_from_verified"),
    "prosopis_water_consumption_bcm_yr": ("negative", "BCM/year", "derived_from_verified"),
}
RETIRED = ("pm25", "pm10", "waste_generation", "renewable", "carbon_emissions", "ghg", "energy_consumption",
           "temperature", "drought", "agricultural_productivity", "water_quality", "soil_fertility",
           "groundwater_recharge", "biodiversity_pressure")
MEASURED = {"observed", "peer_reviewed_coefficient", "derived_from_verified"}


def read(path):
    with open(DATA / path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def processed():
    return read("processed/state_environmental_data.csv")


def test_only_kikar_parameters_exist(client, processed):
    metadata = json.loads((DATA / "metadata" / "metadata.json").read_text(encoding="utf-8"))
    served = client.get("/api/parameters").json()
    for parameters in (metadata["parameters"], served["parameters"]):
        assert set(parameters) == set(PARAMETERS)
        for pid, (polarity, unit, measurement) in PARAMETERS.items():
            spec = parameters[pid]
            assert (spec["polarity"], spec["unit"], spec["measurement_type"]) == (polarity, unit, measurement)
            assert spec["citations"] and spec["formula"]
        text = json.dumps(parameters).lower()
        assert not [word for word in RETIRED if word in text]
    assert {r["parameter"] for r in processed} == set(PARAMETERS)
    assert served["parameters"]["prosopis_gbif_occurrences"]["sampling_effort_bias_warning"] is True


def test_every_region_year_parameter_cell_exists_once(processed):
    keys = [(r["state"], r["year"], r["parameter"]) for r in processed]
    assert len(keys) == len(set(keys)) == 29 * 11 * 9
    assert len({r["state"] for r in processed}) == 29 and "All-India" in {r["state"] for r in processed}


def test_every_number_has_provenance_and_every_gap_is_empty(processed):
    for r in processed:
        if r["value"]:
            assert r["measurement_type"] in MEASURED, r
            assert r["source_name"] and r["source_url"].startswith("http") and r["publication_year"], r
            if r["parameter"] in ("prosopis_aboveground_biomass_tonnes", "prosopis_carbon_stock_tonnes_c",
                                  "prosopis_soil_erosion_tonnes_per_yr", "prosopis_water_consumption_bcm_yr"):
                assert r["coefficient_source_url"].startswith("http") and r["coefficient_publication_year"], r
        else:
            assert r["measurement_type"] == "not_reported" and "not_reported" in r["status"], r
            assert not r["value_low"] and not r["value_high"]


def test_derived_values_follow_the_formulas(processed):
    cells = {(r["state"], r["year"], r["parameter"]): r for r in processed}
    extents = [r for r in processed if r["parameter"] == "prosopis_invaded_extent_sq_km" and r["value"]]
    assert extents
    for r in extents:
        extent, key = float(r["value"]), (r["state"], r["year"])
        value = lambda pid, column="value": float(cells[(*key, pid)][column])
        assert value("prosopis_aboveground_biomass_tonnes") == pytest.approx(extent * 100 * 56)
        assert value("prosopis_carbon_stock_tonnes_c") == pytest.approx(extent * 100 * 32)
        assert value("prosopis_soil_erosion_tonnes_per_yr") == pytest.approx(extent * 100 * 7.52)
        assert value("prosopis_water_consumption_bcm_yr") == pytest.approx(extent * 1241 * 1000 / 1e9, abs=1e-6)
        assert value("prosopis_water_consumption_bcm_yr", "value_high") == pytest.approx(extent * 1350 / 1e6, abs=1e-6)


def test_extent_values_are_only_in_survey_years(processed):
    years = {r["year"] for r in processed if r["parameter"] == "prosopis_invaded_extent_sq_km" and r["value"]}
    assert years == {"2019", "2021", "2023"}


def test_richness_coefficient_only_for_studied_states(processed):
    found = {(r["state"], float(r["value"])) for r in processed
             if r["parameter"] == "native_species_richness_loss_pct" and r["value"]}
    assert found == {("Gujarat", 54.0), ("Punjab", 63.0), ("Rajasthan", 78.0)}


def test_groundwater_table(processed):
    rows = read("verified/cgwb_groundwater_data.csv")
    latest = [r for r in rows if r["assessment_year"] == "2024"]
    assert len(latest) == 29 and {r["state"] for r in latest} == {r["state"] for r in processed}
    for r in rows:
        assert r["source_name"] and r["source_url"].startswith("http") and r["publication_year"]
        assert r["measurement_type"] == "observed" and r["net_gw_availability_future_bcm"] == ""
        extractable, extraction, stage = (float(r[c]) for c in (
            "annual_extractable_gw_bcm", "current_annual_extraction_bcm", "stage_of_extraction_pct"))
        # Stage is published from unrounded volumes; small states round heavily at two decimals.
        if (r["state"], r["assessment_year"]) == ("Punjab", "2022"):
            continue  # printed inconsistently in the source (documented in the sources catalog)
        if extractable >= 5:
            assert stage == pytest.approx(extraction / extractable * 100, abs=0.6), r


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
