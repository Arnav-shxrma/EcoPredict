"""In-memory view of the verified dataset, loaded once at startup."""
import csv
import json
import os

from app.forecasting.growth import compute_growth

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
EXTENT = "prosopis_invaded_extent_sq_km"
NUMERIC = ("value", "value_low", "value_high", "reported_value")
CGWB_NUMERIC = ("annual_extractable_gw_bcm", "current_annual_extraction_bcm", "net_gw_availability_future_bcm",
                "stage_of_extraction_pct")
# Provenance share names, keyed by measurement type.
SHARES = {"observed": "observed_pct", "derived_from_verified": "derived_pct",
          "peer_reviewed_coefficient": "coefficient_pct", "interpolated_from_verified": "interpolated_pct",
          "verified_ecological_zero": "zero_pct"}


def _csv(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _number(text):
    return None if text in (None, "") else float(text)


class Store:
    def __init__(self, root=ROOT):
        data = os.path.join(root, "datasets")
        self.metadata = _json(os.path.join(data, "metadata", "metadata.json"))
        catalog = _json(os.path.join(data, "verified", "sources_catalog.json"))
        self.sources = catalog["sources"]
        self.national = self.metadata["national_region"]
        self.zones = {s["state"]: s["zone"] for s in self.metadata["states"]}
        self.states = sorted(self.zones)
        self.regions = self.states + [self.national]
        self.classes = self.metadata["state_classes"]
        self.measured_states = [s for s in self.states if self.classes[s]["data_class"] == "measured"]
        self._region_lookup = {r.lower(): r for r in self.regions}

        self.rows = _csv(os.path.join(data, "processed", "state_environmental_data.csv"))
        self.cells = {}
        self._series = {}
        for row in self.rows:
            row["year"] = int(row["year"])
            for key in NUMERIC:
                row[key] = _number(row[key])
            row["publication_year"] = row["publication_year"] or None
            row["sampling_effort_bias_warning"] = row["sampling_effort_bias_warning"] == "true"
            self.cells[(row["state"], row["parameter"], row["year"])] = row
            if row["value"] is not None:
                self._series.setdefault((row["state"], row["parameter"]), {})[row["year"]] = row["value"]

        self.cgwb = {}
        for row in _csv(os.path.join(data, "verified", "cgwb_groundwater_data.csv")):
            row["assessment_year"] = int(row["assessment_year"])
            for key in CGWB_NUMERIC:
                row[key] = _number(row[key])
            current = self.cgwb.get(row["state"])
            if current is None or row["assessment_year"] > current["assessment_year"]:
                self.cgwb[row["state"]] = row

        catalog_rows = _csv(os.path.join(data, "verified", "prosopis_juliflora_data.csv"))
        self.source_measurement_types = {}
        for row in catalog_rows:
            if row["source_id"] and row["measurement_type"] != "not_reported":
                self.source_measurement_types.setdefault(row["source_id"], set()).add(row["measurement_type"])
        for source_id, kind in (("rbi_hsis_t107", "observed"), ("gwra2025", "observed"),
                                ("mungi2025", "derived_from_verified")):
            self.source_measurement_types.setdefault(source_id, set()).add(kind)

        self._growth = {region: compute_growth(self.series(region, EXTENT), self.survey_years(region),
                                               self.data_class(region)) for region in self.regions}

    # ------------------------------------------------------------------ lookups
    def region(self, name: str):
        """Canonical region name for a case-insensitive input, or None."""
        return self._region_lookup.get((name or "").strip().lower())

    def zone(self, region: str) -> str:
        return self.zones.get(region, "National")

    def data_class(self, region: str) -> str:
        """measured | estimate | zero. All-India is the sum of the measured states."""
        return "measured" if region == self.national else self.classes[region]["data_class"]

    def cell(self, region, parameter, year):
        return self.cells.get((region, parameter, year))

    def series(self, region, parameter) -> dict:
        """{year: value} for years that hold a value."""
        return dict(self._series.get((region, parameter), {}))

    def survey_years(self, region) -> list:
        """Years with an official invaded-extent figure (for All-India: in any of its member states)."""
        members = self.measured_states if region == self.national else [region]
        return sorted({year for state in members for year in range(2015, 2026)
                       if self.cells[(state, EXTENT, year)]["reported_value"] is not None})

    def growth(self, region: str) -> dict:
        return self._growth[region]

    def provenance(self, region: str, parameter: str = None) -> dict:
        """Share of the region's 2015-2025 values by measurement type (all modelled parameters by default)."""
        active = [parameter] if parameter else [p for p, s in self.metadata["parameters"].items() if s["active"]]
        kinds = [self.cells[(region, p, year)]["measurement_type"] for p in active for year in range(2015, 2026)]
        result = {name: round(100.0 * kinds.count(kind) / len(kinds), 2) for kind, name in SHARES.items()}
        result["null_pct"] = round(100.0 * kinds.count("not_reported") / len(kinds), 2)
        result["counts"] = {kind: kinds.count(kind) for kind in SHARES}
        result["total_values"] = len(kinds)
        return result

    def area_limit(self, region: str):
        """Geographic area bounding a projected extent (for All-India: the measured states)."""
        areas = self.metadata["reference_area_sq_km"]
        if region == self.national:
            return sum(areas[s]["value"] for s in self.measured_states)
        return areas.get(region, {}).get("value")
