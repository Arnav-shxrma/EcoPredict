"""Integrity rules for the verified Prosopis juliflora catalog: no value without a source, no value on a gap."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

VERIFIED = Path(__file__).resolve().parents[1] / "datasets" / "verified"
TYPES = {"observed", "peer_reviewed_coefficient", "not_reported"}


def load_builder():
    spec = importlib.util.spec_from_file_location("build_catalog", VERIFIED / "build_catalog.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rows():
    with open(VERIFIED / "prosopis_juliflora_data.csv", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def catalog():
    return json.loads((VERIFIED / "sources_catalog.json").read_text(encoding="utf-8"))


def has_value(row):
    return bool(row["value"]) or bool(row["value_min"] and row["value_max"])


def test_measurement_types(rows):
    assert {r["measurement_type"] for r in rows} == TYPES


def test_gaps_are_empty_and_explained(rows):
    for row in (r for r in rows if r["measurement_type"] == "not_reported"):
        assert not (row["value"] or row["value_min"] or row["value_max"]), row["record_id"]
        assert row["not_reported_reason"], row["record_id"]
        assert not row["evidence_level"], row["record_id"]


def test_every_value_traces_to_a_catalogued_source(rows, catalog):
    sources = {s["source_id"]: s for s in catalog["sources"]}
    for row in (r for r in rows if r["measurement_type"] != "not_reported"):
        assert has_value(row), row["record_id"]
        for number in (row["value"], row["value_min"], row["value_max"]):
            if number:
                float(number)
        for column in ("source_name", "source_url", "publication_year", "source_locator", "unit", "evidence_level"):
            assert row[column], (row["record_id"], column)
        assert row["source_url"].startswith("http"), row["record_id"]
        source = sources[row["source_id"]]
        assert source["supports"], f"{row['source_id']} is listed as contributing no values"
        assert not source["access_level"].startswith("not accessed"), row["record_id"]
        assert int(row["publication_year"]) == source["publication_year"]


@pytest.mark.parametrize("metric", ["invasive_extent_forest", "gbif_occurrence_records"])
def test_every_state_and_year_is_recorded_once(rows, metric):
    builder = load_builder()
    keys = [(r["state"], int(r["year"])) for r in rows if r["metric"] == metric and r["state"] in builder.STATES]
    assert sorted(keys) == sorted((s, y) for s in builder.STATES for y in builder.YEARS)


def test_no_duplicate_records(rows):
    keys = [(r["metric"], r["country"], r["state"], r["year"], r["source_id"], r["spatial_scope"]) for r in rows]
    assert len(keys) == len(set(keys))
    assert len({r["record_id"] for r in rows}) == len(rows)


def test_no_species_breakdown(rows):
    text = " ".join(f"{r['metric']} {r['state']} {r['spatial_scope']}" for r in rows).lower()
    for other in ("cineraria", "nilotica", "acacia", "vachellia", "pallida"):
        assert other not in text


def test_values_outside_india_are_never_assigned_to_a_state(rows):
    for row in rows:
        if row["country"] and row["country"] != "India":
            assert row["state"] == "" and row["region_type"] == "outside_india", row["record_id"]


def test_gbif_counts_match_the_snapshot(rows):
    snapshot = json.loads((VERIFIED / "gbif_snapshot.json").read_text(encoding="utf-8"))
    observed = [r for r in rows if r["metric"] == "gbif_occurrence_records" and r["measurement_type"] == "observed"]
    expected = sum(s["records"] for y in snapshot["years"].values() for s in y["states"].values())
    assert sum(int(r["value"]) for r in observed) == expected


def test_committed_files_are_exactly_what_the_builder_produces(tmp_path):
    builder = load_builder()
    (tmp_path / "gbif_snapshot.json").write_bytes((VERIFIED / "gbif_snapshot.json").read_bytes())
    builder.HERE = str(tmp_path)
    builder.main()
    for name in ("prosopis_juliflora_data.csv", "sources_catalog.json"):
        built = (tmp_path / name).read_bytes().replace(b"\r\n", b"\n")
        assert built == (VERIFIED / name).read_bytes().replace(b"\r\n", b"\n"), name
