"""Build the Prosopis juliflora-only dataset and metadata from datasets/verified/.

    python backend/app/data/build_datasets.py

Writes
    datasets/processed/state_environmental_data.csv   one row per region x year x parameter (long format)
    datasets/metadata/metadata.json                   parameter definitions, formulas, coefficients, citations

Every modelled ("active") parameter has a value for every region and year 2015-2025, and every value carries one of
observed | derived_from_verified | interpolated_from_verified | peer_reviewed_coefficient | verified_ecological_zero.
Official survey figures are kept unchanged in `reported_value`; see reconcile.py for how gaps are filled.
Context parameters (occurrence counts, tree counts, agroforestry stems) are not modelled and keep their gaps.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app.data import reconcile  # noqa: E402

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
    "state", "year", "parameter", "value", "value_low", "value_high", "reported_value", "unit", "polarity",
    "measurement_type", "status",
    "source_name", "source_url", "publication_year", "coefficient_source_name", "coefficient_source_url",
    "coefficient_publication_year", "data_period", "sampling_effort_bias_warning", "note",
]
EXTENT = "prosopis_invaded_extent_sq_km"
EROSION_CAVEAT = ("Modelled (RUSLE) soil loss on land under P. juliflora stands. It is NOT a harm caused by Kikar: the "
                  "source study found it lower than in the comparison forest. Shown as background only.")
RICHNESS = "native_species_richness_loss_pct"
EXTENT_TYPES = {"observed": ("observed", "reported"), "adjusted": ("derived_from_verified", "reconciled"),
                "interpolated": ("interpolated_from_verified", "interpolated"),
                "estimate": ("interpolated_from_verified", "proxy_estimate"),
                "zero": ("verified_ecological_zero", "ecological_zero")}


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


def load_survey_inputs():
    tables = read_csv(os.path.join(VERIFIED, "isfr_invasive_tables.csv"))
    occupancy = read_csv(os.path.join(VERIFIED, "prosopis_occupancy_wii.csv"))
    # The 2006 cycle detects Prosopis in about twice as many cells as every later one, so it is not used.
    survey = {int(r["survey_year"]): float(r["naive_occupancy"]) for r in occupancy if int(r["survey_year"]) >= 2010}
    return tables, occupancy, survey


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
        source=None, coef=None, period="", note="", reported=""):
    source, coef = source or {}, coef or {}
    return {
        "state": state, "year": year, "parameter": parameter, "value": value, "value_low": low, "value_high": high,
        "reported_value": reported, "unit": spec["unit"], "polarity": spec["polarity"], "measurement_type": mtype, "status": status,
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
                     plain_name="Area covered by Kikar",
                     formula="ISFR figures divided by the typical shift of their edition (2019 scale), interpolated "
                             "between surveys and shaped by national survey occupancy outside them; half the reporting "
                             "limit where Kikar is documented without an area; zero where there is no record. "
                             "All-India = sum of the states with a published figure.",
                     source=fsi, citations=["isfr2019_v2", "isfr2021", "isfr2023_v2", "mungi2025", "gbif"]),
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
            plain_name="Wood and plant matter in Kikar",
            measurement_type="derived_from_verified", forecast="derived_from_extent", coefficient="aboveground_biomass_t_per_ha",
            formula=f"extent_sq_km x {SQ_KM_TO_HA} ha x {biomass['value']} t/ha (SD 35; Tamil Nadu monodominant stands)",
            source="ISFR extent x Akil Prasath et al. 2024", citations=["akilprasath2024"]),
        "prosopis_carbon_stock_tonnes_c": dict(
            name="Kikar Vegetation Carbon Stock", polarity="positive", unit="tonnes C", domain="Biomass & Carbon",
            plain_name="Carbon stored in Kikar",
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
            plain_name="Fewer native plant kinds under Kikar",
            formula="Lower understory species richness under Kikar canopy than in open areas. A time-invariant study "
                    "coefficient (field sites sampled 2008-2010), not an annual observation. States without a study "
                    "site use the study's overall figure as a stand-in; zero where Kikar has no record.",
            source="Kaur et al. 2012", citations=["kaur2012"]),
        "prosopis_soil_erosion_tonnes_per_yr": dict(
            name="Soil Loss on Kikar Land (background, not a Kikar harm)", polarity="context", unit="tonnes/year",
            domain="Soil & Water", plain_name="Soil washed off land under Kikar (not caused by Kikar)", measurement_type="derived_from_verified", forecast="derived_from_extent",
            coefficient="soil_erosion_t_per_ha_yr",
            formula=f"extent_sq_km x {SQ_KM_TO_HA} ha x {erosion['value']} t/ha/yr", caveat=EROSION_CAVEAT,
            source="ISFR extent x Akil Prasath et al. 2024", citations=["akilprasath2024"]),
        "prosopis_water_consumption_bcm_yr": dict(
            name="Kikar Water Consumption", polarity="negative", unit="BCM/year", domain="Soil & Water",
            plain_name="Water used up by Kikar",
            measurement_type="derived_from_verified", forecast="derived_from_extent", coefficient="water_use_mm_per_year",
            formula=f"extent_sq_km x W_mm x 1000 / 1e9; W = {water['low']:.0f} (headline) to {water['high']:.0f} mm/yr",
            caveat=water["caveat"], source="ISFR extent x Shiferaw et al. 2021", citations=["shiferaw2021"]),
    }
    plain = {"prosopis_trees_outside_forest_millions": "Kikar trees on farms and towns",
             "prosopis_gbif_occurrences": "Public sighting records",
             "prosopis_agroforestry_stem_stock_millions": "Kikar stems on farmland"}
    for pid, spec in specs.items():
        spec["category"] = spec["polarity"]
        spec["active"] = spec["forecast"] != "none"  # active = modelled, gap-free and forecast to 2050
        spec.setdefault("plain_name", plain.get(pid, spec["name"]))
    return specs


def derived_values(extent, spec, coefficients):
    """(value, low, high) for a parameter scaled from an extent in sq km."""
    coef = coefficients[spec["coefficient"]]
    if spec["coefficient"] == "water_use_mm_per_year":
        low, high = (extent * coef[k] * 1000 / 1e9 for k in ("low", "high"))
        return low, low, high
    return extent * SQ_KM_TO_HA * coef["value"], None, None


def extent_cells(catalog, tables, survey):
    """({state: {year: cell}}, {state: classification}, factors, limits). A cell holds the extent and its provenance."""
    factors = reconcile.edition_factors(tables)
    limits = reconcile.reporting_limits(tables, factors)
    index = reconcile.occupancy_index(survey)
    listed = {r["state"] for r in tables if reconcile.species_key(r["species"]) == reconcile.species_key(reconcile.KIKAR)}
    cells, classes = {}, {}
    for state in STATES:
        published = {int(r["year"]): r for r in find(catalog, "invasive_extent_forest", state)}
        values = {year: float(r["value"]) for year, r in published.items()}
        sightings = sum(int(r["value"]) for r in find(catalog, "gbif_occurrence_records", state))
        kind, evidence = reconcile.classify(state, values, sightings, state in listed)
        limit = limits[state]
        classes[state] = {"data_class": kind, "evidence": evidence, "gbif_records_2015_2025": sightings,
                          "published_extent_sq_km": {str(y): v for y, v in sorted(values.items())},
                          "reporting_limit": limit}
        cells[state] = {}
        series = reconcile.measured_series(values, factors, index) if kind == "measured" else None
        for year in YEARS:
            if series:
                value, how = series[year]
                anchor = published[year] if year in published else published[min(values, key=lambda y: abs(y - year))]
                if how == "observed":
                    note = anchor["notes"]
                elif how == "adjusted":
                    note = (f"ISFR {year} published {anchor['value']} sq km; divided by the {year} edition shift "
                            f"({factors[year]['factor']:.3f}, from {factors[year]['n_pairs']} other-species figures).")
                else:
                    note = ("Filled in between or beyond survey figures (interpolation, or national survey-grid "
                            f"occupancy trend), anchored on ISFR {', '.join(str(y) for y in sorted(values))}.")
                cells[state][year] = {"value": value, "low": None, "high": None, "how": how, "source": cite(anchor),
                                      "note": note, "reported": published[year]["value"] if year in published else "",
                                      "period": published[year]["data_period"] if year in published else ""}
            else:
                source = {"source_name": f"ISFR {limit['edition']} state invasive table, {state}",
                          "source_url": limit["source_url"], "publication_year": limit["publication_year"]}
                bound = (f"The smallest reporting limit is {limit['published']:g} sq km (ISFR {limit['edition']}, rank "
                         f"{limit['rank']}), {limit['limit']:.2f} sq km on the 2019 scale.")
                lead = "Not measured: half the reporting limit." if kind == "estimate" else "Recorded as zero."
                cells[state][year] = {"value": limit["limit"] / 2 if kind == "estimate" else 0.0, "low": 0.0,
                                      "high": limit["limit"], "how": kind, "source": source,
                                      "note": f"{lead} {evidence} {bound}", "reported": "", "period": ""}
    return cells, classes, factors, limits


def national_cell(cells, classes, year):
    """All-India extent: the measured states only. Estimates are shown per state but never added in."""
    members = [s for s in STATES if classes[s]["data_class"] == "measured"]
    parts = [cells[s][year] for s in members]
    source = {k: " | ".join(dict.fromkeys(str(p["source"][k]) for p in parts))
              for k in ("source_name", "source_url", "publication_year")}
    how = "interpolated" if any(p["how"] == "interpolated" for p in parts) else "adjusted"
    return {"value": sum(p["value"] for p in parts), "low": None, "high": None, "how": how, "source": source,
            "reported": "", "period": "",
            "note": f"Sum of the {len(members)} states with a published figure ({', '.join(members)}). States without "
                    "a mapped area are not added in. Not a full national total."}


def build():
    catalog, sources, gbif = load_inputs()
    tables, occupancy, survey = load_survey_inputs()
    coefficients = build_coefficients(catalog)
    specs = parameter_specs(coefficients)
    study_mean = one(catalog, "understory_species_richness_change_vs_open", "All India", "kaur2012")
    cells, classes, factors, limits = extent_cells(catalog, tables, survey)

    records = []
    for region in STATES + [NATIONAL]:
        national = region == NATIONAL
        data_class = "measured" if national else classes[region]["data_class"]
        for year in YEARS:
            # driver: extent
            spec = specs[EXTENT]
            cell = national_cell(cells, classes, year) if national else cells[region][year]
            mtype, status = EXTENT_TYPES[cell["how"]]
            if national:
                status = "sum_of_measured_states"
            bounded = cell["low"] is not None
            records.append(row(region, year, EXTENT, spec, number(cell["value"]),
                               number(cell["low"]) if bounded else "", number(cell["high"]) if bounded else "",
                               mtype, status, cell["source"], period=cell["period"], note=cell["note"],
                               reported=cell["reported"]))

            # derived from extent
            derived_type = "derived_from_verified" if mtype == "observed" else mtype
            for pid, spec in specs.items():
                if spec["forecast"] != "derived_from_extent":
                    continue
                value, low, high = derived_values(cell["value"], spec, coefficients)
                if bounded:
                    low = derived_values(cell["low"], spec, coefficients)[0]
                    top = derived_values(cell["high"], spec, coefficients)
                    high = top[0] if top[2] is None else top[2]
                records.append(row(
                    region, year, pid, spec, number(value), "" if low is None else number(low),
                    "" if high is None else number(high), derived_type, status, cell["source"],
                    coefficients[spec["coefficient"]],
                    note=" ".join(filter(None, [cell["note"], spec.get("caveat")]))))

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
            pid = RICHNESS
            spec = specs[pid]
            study = coefficients[pid].get(region)
            mean_value = abs(float(study_mean["value"]))
            if study:
                records.append(row(region, year, pid, spec, number(study["value"]), mtype="peer_reviewed_coefficient",
                                   status="static_coefficient", source=study, period=f"study year {study['study_year']}",
                                   note=f"{study['site']}; not an observation for this year."))
            elif data_class == "zero":
                records.append(row(region, year, pid, spec, "0", mtype="verified_ecological_zero",
                                   status="ecological_zero", source=cells[region][year]["source"],
                                   note="No Kikar recorded, so no loss is attributed to it."))
            else:
                records.append(row(region, year, pid, spec, number(mean_value), mtype="interpolated_from_verified",
                                   status="proxy_estimate", source=cite(study_mean),
                                   note=f"The study's overall figure ({mean_value:g}%) used as a stand-in; there is no "
                                        "study site here."))

    order = list(specs)
    regions = STATES + [NATIONAL]
    records.sort(key=lambda r: (regions.index(r["state"]), order.index(r["parameter"]), r["year"]))

    areas = {("All-India" if r["state"] == "All India" else r["state"]):
             {"value": float(r["value"]), "record_id": r["record_id"], **cite(r)}
             for r in find(catalog, "reference_geographical_area")}
    with open(os.path.join(VERIFIED, "sources_catalog.json"), encoding="utf-8") as handle:
        catalog_meta = json.load(handle)
    metadata = {
        "system_version": "5.0.0",
        "species": catalog_meta["species"],
        "historical_start_year": 2015, "historical_end_year": 2025,
        "forecast_start_year": 2026, "forecast_max_year": 2050,
        "national_region": NATIONAL,
        "states": [{"state": s, "zone": STATE_ZONE[s]} for s in STATES],
        "comparability_warning": catalog_meta["edition_comparability"],
        "state_classes": classes,
        "reconciliation": {
            "reference_edition": reconcile.REFERENCE_EDITION,
            "edition_factors": {str(k): v for k, v in sorted(factors.items())},
            "survey_occupancy": [{"survey_year": int(r["survey_year"]), "occupancy": float(r["naive_occupancy"]),
                                  "grid_cells": int(r["grid_cells_surveyed"]), "used": int(r["survey_year"]) >= 2010}
                                 for r in occupancy],
            "occupancy_source_url": occupancy[0]["source_url"],
            "method": "Each ISFR figure is divided by the median ratio of that edition to ISFR 2019 over invasive "
                      "species other than Prosopis. Years between figures are interpolated linearly; years outside "
                      "them follow the national tiger-reserve survey occupancy of Prosopis (2014, 2018, 2022 cycles, "
                      "held flat after 2022).",
        },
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
