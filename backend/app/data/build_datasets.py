"""Build the Prosopis juliflora-only dataset and metadata from datasets/verified/.

    python backend/app/data/build_datasets.py

Writes
    datasets/processed/state_environmental_data.csv   one row per region x year x parameter (long format)
    datasets/metadata/metadata.json                   parameter definitions, formulas, coefficients, citations

Nothing is interpolated. A cell without a verified value is empty and says why.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app.forecasting.growth import national_rollup  # noqa: E402

VERIFIED = os.path.join(ROOT, "datasets", "verified")
OUT_DATA = os.path.join(ROOT, "datasets", "processed", "state_environmental_data.csv")
OUT_META = os.path.join(ROOT, "datasets", "metadata", "metadata.json")

NATIONAL = "All-India"
YEARS = range(2015, 2026)
SQ_KM_TO_HA = 100
ZONES = {
    "North-East": ["Arunachal Pradesh", "Assam", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim", "Tripura"],
    "South": ["Andhra Pradesh", "Karnataka", "Kerala", "Tamil Nadu", "Telangana"],
    "North": ["Haryana", "Himachal Pradesh", "Punjab", "Uttar Pradesh", "Uttarakhand"],
    "East": ["Bihar", "Jharkhand", "Odisha", "West Bengal"],
    "West": ["Goa", "Gujarat", "Maharashtra", "Rajasthan"],
    "Central": ["Chhattisgarh", "Madhya Pradesh"],
}
STATE_ZONE = {state: zone for zone, states in ZONES.items() for state in states}
STATES = sorted(STATE_ZONE)
COLUMNS = [
    "state", "year", "parameter", "value", "value_low", "value_high", "unit", "polarity", "measurement_type", "status",
    "source_name", "source_url", "publication_year", "coefficient_source_name", "coefficient_source_url",
    "coefficient_publication_year", "data_period", "sampling_effort_bias_warning", "note",
]
EXTENT = "prosopis_invaded_extent_sq_km"
EROSION_CAVEAT = ("Gross modelled (RUSLE) erosion on land under P. juliflora stands, not erosion caused by the plant: "
                  "the source found it LOWER than in the comparison forest.")


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_inputs():
    catalog = read_csv(os.path.join(VERIFIED, "prosopis_juliflora_data.csv"))
    with open(os.path.join(VERIFIED, "sources_catalog.json"), encoding="utf-8") as handle:
        sources = {s["source_id"]: s for s in json.load(handle)["sources"]}
    with open(os.path.join(VERIFIED, "gbif_snapshot.json"), encoding="utf-8") as handle:
        gbif = json.load(handle)
    return catalog, sources, gbif


def find(catalog, metric, state=None, source_id=None, measured=True):
    return [r for r in catalog if r["metric"] == metric
            and (state is None or r["state"] == state)
            and (source_id is None or r["source_id"] == source_id)
            and (not measured or r["measurement_type"] != "not_reported")]


def one(catalog, metric, state=None, source_id=None):
    rows = find(catalog, metric, state, source_id)
    if len(rows) != 1:
        raise ValueError(f"expected one verified row for {metric} {state} {source_id}, found {len(rows)}")
    return rows[0]


def cite(row):
    return {"source_name": row["source_name"], "source_url": row["source_url"],
            "publication_year": int(row["publication_year"])}


def coefficient(catalog, metric, state, source_id, uncertainty_note=""):
    row = one(catalog, metric, state, source_id)
    number = {"value": float(row["value"])} if row["value"] else \
        {"low": float(row["value_min"]), "high": float(row["value_max"])}
    return {**number, "unit": row["unit"], "uncertainty": row["uncertainty"] or uncertainty_note,
            "geography": row["spatial_scope"], "record_id": row["record_id"], **cite(row)}


def build_coefficients(catalog):
    water = coefficient(catalog, "full_cover_stand_water_use", "", "shiferaw2021")
    water["caveat"] = "Measured in the arid Afar Region of Ethiopia on full-cover stands; not validated for India."
    average = coefficient(catalog, "water_use_averaged_over_invaded_area", "", "shiferaw2021")
    average["caveat"] = "Average over mixed-density invaded area in Ethiopia; used only as a sensitivity case."
    return {
        "aboveground_biomass_t_per_ha": coefficient(catalog, "aboveground_biomass_stock", "Tamil Nadu",
                                                    "akilprasath2024"),
        "carbon_stock_t_c_per_ha": coefficient(catalog, "vegetation_carbon_stock", "Tamil Nadu", "akilprasath2024"),
        "soil_erosion_t_per_ha_yr": {**coefficient(catalog, "soil_erosion_rate_modelled", "Tamil Nadu",
                                                   "akilprasath2024"), "caveat": EROSION_CAVEAT},
        "water_use_mm_per_year": water,
        "water_use_invaded_average_mm_per_year": average,
        "native_species_richness_loss_pct": {
            r["state"]: {"value": abs(float(r["value"])), "study_year": int(r["year"]), "site": r["spatial_scope"],
                         "record_id": r["record_id"], **cite(r)}
            for r in find(catalog, "understory_species_richness_change_vs_open", source_id="kaur2012")
            if r["state"] in STATE_ZONE
        },
    }


def row(state, year, parameter, spec, value="", low="", high="", mtype="not_reported", status="not_reported",
        source=None, coef=None, period="", note=""):
    source, coef = source or {}, coef or {}
    return {
        "state": state, "year": year, "parameter": parameter, "value": value, "value_low": low, "value_high": high,
        "unit": spec["unit"], "polarity": spec["polarity"], "measurement_type": mtype, "status": status,
        "source_name": source.get("source_name", ""), "source_url": source.get("source_url", ""),
        "publication_year": source.get("publication_year", ""),
        "coefficient_source_name": coef.get("source_name", ""), "coefficient_source_url": coef.get("source_url", ""),
        "coefficient_publication_year": coef.get("publication_year", ""), "data_period": period,
        "sampling_effort_bias_warning": "true" if spec.get("sampling_effort_bias_warning") else "false", "note": note,
    }


def number(value):
    """Compact text for a computed number, without inventing precision."""
    return f"{round(value, 6):.6f}".rstrip("0").rstrip(".")


def parameter_specs(coefficients):
    c = coefficients
    biomass, carbon = c["aboveground_biomass_t_per_ha"], c["carbon_stock_t_c_per_ha"]
    erosion, water = c["soil_erosion_t_per_ha_yr"], c["water_use_mm_per_year"]
    fsi = "Forest Survey of India, India State of Forest Report"
    specs = {
        EXTENT: dict(name="Kikar Invaded Extent (inside forest area)", polarity="driver", unit="sq km",
                     domain="Spread", measurement_type="observed", forecast="extent",
                     formula="Published ISFR estimate inside Recorded Forest Area / Green Wash. All-India = sum of the "
                             "states with comparable first and last surveys (derived_from_verified).",
                     source=fsi, citations=["isfr2019_v2", "isfr2021", "isfr2023_v2"]),
        "prosopis_trees_outside_forest_millions": dict(
            name="Kikar Trees Outside Forests", polarity="driver", unit="million stems", domain="Spread",
            measurement_type="observed", forecast="none",
            formula="States: (rural + urban trees, ISFR 2023) / 1000, only when both are published. All-India: ISFR "
                    "annexure totals; 2021 counts diameter 10 cm+, 2023 counts 5 cm+, so they are not comparable.",
            source=fsi, citations=["isfr2021", "isfr2023_v1", "isfr2023_v2"]),
        "prosopis_gbif_occurrences": dict(
            name="Kikar GBIF Occurrence Records", polarity="driver", unit="count", domain="Spread",
            measurement_type="observed", forecast="none", sampling_effort_bias_warning=True,
            formula="Records per year. Reflects observer effort, not extent or abundance.",
            source="GBIF.org", citations=["gbif"]),
        "prosopis_aboveground_biomass_tonnes": dict(
            name="Kikar Above-ground Biomass", polarity="positive", unit="tonnes", domain="Biomass & Carbon",
            measurement_type="derived_from_verified", forecast="derived_from_extent", coefficient="aboveground_biomass_t_per_ha",
            formula=f"extent_sq_km x {SQ_KM_TO_HA} ha x {biomass['value']} t/ha (SD 35; Tamil Nadu monodominant stands)",
            source="ISFR extent x Akil Prasath et al. 2024", citations=["akilprasath2024"]),
        "prosopis_carbon_stock_tonnes_c": dict(
            name="Kikar Vegetation Carbon Stock", polarity="positive", unit="tonnes C", domain="Biomass & Carbon",
            measurement_type="derived_from_verified", forecast="derived_from_extent", coefficient="carbon_stock_t_c_per_ha",
            formula=f"extent_sq_km x {SQ_KM_TO_HA} ha x {carbon['value']} t C/ha (SD 20.6; Tamil Nadu)",
            source="ISFR extent x Akil Prasath et al. 2024", citations=["akilprasath2024"]),
        "prosopis_agroforestry_stem_stock_millions": dict(
            name="Kikar Agroforestry Stem Stock", polarity="positive", unit="million stems", domain="Biomass & Carbon",
            measurement_type="observed", forecast="none",
            formula="Published ISFR agroforestry stem count. Only a national figure exists; states publish ranks only.",
            source=fsi, citations=["isfr2023_v1"]),
        "native_species_richness_loss_pct": dict(
            name="Native Understory Species Richness Loss", polarity="negative", unit="%", domain="Biodiversity",
            measurement_type="peer_reviewed_coefficient", forecast="static",
            formula="Lower understory species richness under Kikar canopy than in open areas. A time-invariant study "
                    "coefficient (field sites sampled 2008-2010), not an annual observation.",
            source="Kaur et al. 2012", citations=["kaur2012"]),
        "prosopis_soil_erosion_tonnes_per_yr": dict(
            name="Soil Erosion on Kikar Land (modelled, gross)", polarity="negative", unit="tonnes/year",
            domain="Soil & Water", measurement_type="derived_from_verified", forecast="derived_from_extent",
            coefficient="soil_erosion_t_per_ha_yr",
            formula=f"extent_sq_km x {SQ_KM_TO_HA} ha x {erosion['value']} t/ha/yr", caveat=EROSION_CAVEAT,
            source="ISFR extent x Akil Prasath et al. 2024", citations=["akilprasath2024"]),
        "prosopis_water_consumption_bcm_yr": dict(
            name="Kikar Water Consumption", polarity="negative", unit="BCM/year", domain="Soil & Water",
            measurement_type="derived_from_verified", forecast="derived_from_extent", coefficient="water_use_mm_per_year",
            formula=f"extent_sq_km x W_mm x 1000 / 1e9; W = {water['low']:.0f} (headline) to {water['high']:.0f} mm/yr",
            caveat=water["caveat"], source="ISFR extent x Shiferaw et al. 2021", citations=["shiferaw2021"]),
    }
    for spec in specs.values():
        spec["category"] = spec["polarity"]
    return specs


def derived_values(extent, spec, coefficients):
    """(value, low, high) for a parameter scaled from an extent in sq km."""
    coef = coefficients[spec["coefficient"]]
    if spec["coefficient"] == "water_use_mm_per_year":
        low, high = (extent * coef[k] * 1000 / 1e9 for k in ("low", "high"))
        return low, low, high
    return extent * SQ_KM_TO_HA * coef["value"], None, None


def build():
    catalog, sources, gbif = load_inputs()
    coefficients = build_coefficients(catalog)
    specs = parameter_specs(coefficients)

    extents = {state: {int(r["year"]): r for r in find(catalog, "invasive_extent_forest", state)} for state in STATES}
    series = {state: {year: float(r["value"]) for year, r in rows.items()} for state, rows in extents.items()}
    rollup = national_rollup(series)
    members = rollup["comparable_states"]
    national_extent = {p["year"]: p["extent_sq_km"] for p in rollup["extent_series"]}

    records = []
    for region in STATES + [NATIONAL]:
        national = region == NATIONAL
        for year in YEARS:
            # driver: extent
            spec = specs[EXTENT]
            extent = extent_source = extent_note = None
            if national and year in national_extent:
                extent = national_extent[year]
                parts = [extents[s][year] for s in members]
                extent_source = {k: " | ".join(dict.fromkeys(str(p[k]) for p in parts))
                                 for k in ("source_name", "source_url", "publication_year")}
                extent_note = (f"Sum of {', '.join(members)} only: not a national total. "
                               "Editions are not like-for-like.")
                records.append(row(region, year, EXTENT, spec, number(extent), mtype="derived_from_verified",
                                   status="derived", source=extent_source, note=extent_note))
            elif not national and year in extents[region]:
                item = extents[region][year]
                extent, extent_source = float(item["value"]), cite(item)
                records.append(row(region, year, EXTENT, spec, item["value"], mtype="observed", status="reported",
                                   source=extent_source, period=item["data_period"], note=item["notes"]))
            else:
                records.append(row(region, year, EXTENT, spec))

            # derived from extent
            for pid, spec in specs.items():
                if spec["forecast"] != "derived_from_extent":
                    continue
                if extent is None:
                    records.append(row(region, year, pid, spec, note="No extent survey value."))
                    continue
                value, low, high = derived_values(extent, spec, coefficients)
                records.append(row(
                    region, year, pid, spec, number(value), "" if low is None else number(low),
                    "" if high is None else number(high), "derived_from_verified", "derived", extent_source,
                    coefficients[spec["coefficient"]],
                    note=" ".join(filter(None, [extent_note, spec.get("caveat")]))))

            # trees outside forests
            pid, spec = "prosopis_trees_outside_forest_millions", None
            spec = specs[pid]
            if national:
                found = [r for r in find(catalog, "tof_stems_total", "All India") if int(r["year"]) == year]
                if found:
                    item = found[0]
                    records.append(row(region, year, pid, spec, number(float(item["value"]) / 1000), mtype="observed",
                                       status="reported", source=cite(item), period=item["data_period"],
                                       note=item["notes"]))
                else:
                    records.append(row(region, year, pid, spec))
            else:
                parts = [r for area in ("rural", "urban")
                         for r in find(catalog, f"trees_{area}_number", region) if int(r["year"]) == year]
                if len(parts) == 2:
                    total = sum(float(p["value"]) for p in parts) / 1000
                    records.append(row(region, year, pid, spec, number(total), mtype="derived_from_verified",
                                       status="derived", source=cite(parts[0]), period=parts[0]["data_period"],
                                       note="Rural plus urban area tree counts."))
                elif parts:
                    records.append(row(region, year, pid, spec, status="partial_not_reported",
                                       note="Only one of rural or urban is published, so no total is given."))
                else:
                    records.append(row(region, year, pid, spec))

            # GBIF
            pid = "prosopis_gbif_occurrences"
            spec = specs[pid]
            if national:
                entry = gbif["years"][str(year)]
                source = {"source_name": sources["gbif"]["title"], "source_url": entry["query_url"],
                          "publication_year": sources["gbif"]["publication_year"]}
                records.append(row(region, year, pid, spec, str(entry["total"]), mtype="observed", status="reported",
                                   source=source, note="All records for India, including union territories."))
            else:
                found = [r for r in find(catalog, "gbif_occurrence_records", region) if int(r["year"]) == year]
                if found:
                    records.append(row(region, year, pid, spec, found[0]["value"], mtype="observed", status="reported",
                                       source=cite(found[0]), note="Not extent or abundance."))
                else:
                    records.append(row(region, year, pid, spec, note="No records; this is not evidence of absence."))

            # agroforestry
            pid = "prosopis_agroforestry_stem_stock_millions"
            spec = specs[pid]
            found = [r for r in find(catalog, "agroforestry_stems_total", "All India") if int(r["year"]) == year]
            if national and found:
                records.append(row(region, year, pid, spec, number(float(found[0]["value"]) / 1000), mtype="observed",
                                   status="reported", source=cite(found[0]), period=found[0]["data_period"]))
            else:
                records.append(row(region, year, pid, spec))

            # species richness coefficient
            pid = "native_species_richness_loss_pct"
            spec = specs[pid]
            study = coefficients[pid].get(region)
            if study:
                records.append(row(region, year, pid, spec, number(study["value"]), mtype="peer_reviewed_coefficient",
                                   status="static_coefficient", source=study, period=f"study year {study['study_year']}",
                                   note=f"{study['site']}; not an observation for this year."))
            else:
                note = "The study's 56% is a mean of three sites, not a national value." if national else ""
                records.append(row(region, year, pid, spec, note=note))

    order = list(specs)
    regions = STATES + [NATIONAL]
    records.sort(key=lambda r: (regions.index(r["state"]), order.index(r["parameter"]), r["year"]))

    areas = {("All-India" if r["state"] == "All India" else r["state"]):
             {"value": float(r["value"]), "record_id": r["record_id"], **cite(r)}
             for r in find(catalog, "reference_geographical_area")}
    with open(os.path.join(VERIFIED, "sources_catalog.json"), encoding="utf-8") as handle:
        catalog_meta = json.load(handle)
    metadata = {
        "system_version": "4.0.0",
        "species": catalog_meta["species"],
        "historical_start_year": 2015, "historical_end_year": 2025,
        "forecast_start_year": 2026, "forecast_max_year": 2050,
        "national_region": NATIONAL,
        "states": [{"state": s, "zone": STATE_ZONE[s]} for s in STATES],
        "comparability_warning": catalog_meta["edition_comparability"],
        "parameters": specs,
        "coefficients": coefficients,
        "reference_area_sq_km": areas,
    }
    return records, metadata


def main(out_data=OUT_DATA, out_meta=OUT_META):
    records, metadata = build()
    with open(out_data, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    with open(out_meta, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(metadata, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    print(f"Built {len(records)} rows: {len(metadata['states'])} states + {NATIONAL}, "
          f"{len(metadata['parameters'])} parameters")


if __name__ == "__main__":
    main()
