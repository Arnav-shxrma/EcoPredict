"""Assembles the growth/impact linkage and Day Zero responses from the verified store."""
from functools import lru_cache

from app.forecasting import day_zero
from app.forecasting.growth import COMPUTED

EXTENT = "prosopis_invaded_extent_sq_km"


def _linked(store, region, growth, parameter):
    spec = store.metadata["parameters"][parameter]
    series = store.series(region, parameter)
    scaled = spec["forecast"] == "derived_from_extent"
    year = max(series) if series else None
    if scaled:
        # Scale the same survey year that anchors the growth record.
        year = growth["end_year"] if growth["end_year"] in series else year
    cell = store.cell(region, parameter, year) if year else None
    annual = None
    if scaled and growth["growth_status"] == COMPUTED:
        from app.data.build_datasets import derived_values
        annual = derived_values(growth["abs_change_sq_km_yr"], spec, store.metadata["coefficients"])[0]
    basis = "not_reported" if cell is None else ("observed" if cell["measurement_type"] == "observed"
                                                  else "coefficient_scaled")
    return {"name": spec["name"], "value": cell["value"] if cell else None, "unit": spec["unit"], "year": year,
            "basis": basis, "annual_change": annual,
            "measurement_type": cell["measurement_type"] if cell else "not_reported"}


def growth_record(store, region):
    growth = store.growth(region)
    series = []
    for point in growth["extent_series"]:
        cell = store.cell(region, EXTENT, point["year"])
        series.append({**point, "measurement_type": cell["measurement_type"], "source_url": cell["source_url"]})
    impacts = {"positive": {}, "negative": {}}
    for pid, spec in store.metadata["parameters"].items():
        if spec["polarity"] in impacts:
            impacts[spec["polarity"]][pid] = _linked(store, region, growth, pid)
    record = {
        **growth, "state": region, "zone": store.zone(region), "extent_series": series,
        "comparability_warning": store.metadata["comparability_warning"] if growth["n_observed_years"] else None,
        "positive_impacts": impacts["positive"], "negative_impacts": impacts["negative"],
    }
    if region == store.national:
        record["coverage_note"] = _coverage(store)
    return record


def _coverage(store):
    members = store.national_growth["comparable_states"]
    if not members:
        return "No state has two comparable survey points."
    return (f"'All-India' here is only {', '.join(members)} ({len(members)} of {len(store.states)} states), the "
            "like-for-like set with the same first and last survey. It is not a national total.")


@lru_cache(maxsize=1)
def kikar_growth(store):
    return {"all_india": growth_record(store, store.national),
            "states": [growth_record(store, s) for s in store.states]}


def _day_zero_record(store, region):
    growth = store.growth(region)
    cgwb = store.cgwb.get(region)
    coefficients = store.metadata["coefficients"]
    water = coefficients["water_use_mm_per_year"]
    limit = store.area_limit(region)
    main = day_zero.assess(growth, cgwb, water["low"], limit)
    cases = (("full cover, high", water["high"]),
             ("average over invaded area", coefficients["water_use_invaded_average_mm_per_year"]["value"]))
    sensitivity = []
    for case, millimetres in cases:
        alternative = day_zero.assess(growth, cgwb, millimetres, limit)
        sensitivity.append({"case": case, **{k: alternative[k] for k in (
            "water_coefficient_mm", "day_zero_status", "years_to_day_zero", "day_zero_year",
            "years_until_kikar_exceeds_net_buffer", "kikar_draw_bcm")}})
    cgwb = cgwb or {}
    record = {
        **main, "state": region, "sensitivity": sensitivity,
        "cgwb_assessment_year": cgwb.get("assessment_year"), "cgwb_source_url": cgwb.get("source_url"),
        **{k: cgwb.get(k) for k in ("annual_extractable_gw_bcm", "current_annual_extraction_bcm",
                                    "net_gw_availability_future_bcm", "stage_of_extraction_pct")},
        "low_sample_warning": growth["low_sample_warning"],
        "comparability_warning": store.metadata["comparability_warning"] if growth["n_observed_years"] else None,
    }
    if region == store.national:
        record["comparable_states"] = growth["comparable_states"]
        record["coverage_note"] = (_coverage(store) + " Its water draw is compared with the whole country's "
                                   "groundwater buffer.")
    return record


def methodology(store):
    water = store.metadata["coefficients"]["water_use_mm_per_year"]
    cgwb = store.cgwb.get(store.national, {})
    return {
        "headline_warning": ("Screening calculation only. Survey editions are not like-for-like, so growth rates and "
                             "Day Zero years are unreliable and must not be used for decisions."),
        "formulas": [
            "kikar_draw_bcm = extent_sq_km x W_mm x 1000 / 1e9",
            "E(t) = min(E0 x (1 + cagr/100)^t, geographic area), t = 0..200, only when cagr > 0",
            "R_avail = published net availability for future use, otherwise max(0, extractable - extraction)",
            "years_until_kikar_exceeds_net_buffer = first t with draw(t) >= R_avail (only when R_avail > 0)",
            "excess(t) = max(0, draw(t) - R_avail); Day Zero = first t where the running sum of excess >= one year "
            "of extractable groundwater",
        ],
        "water_coefficient": {**water, "headline_value_mm": water["low"]},
        "buffer_column_used": ("max(0, annual_extractable_gw_bcm - current_annual_extraction_bcm); the RBI table "
                               "does not publish net availability for future use"),
        "groundwater_source": {"source_name": cgwb.get("source_name"), "source_url": cgwb.get("source_url"),
                               "assessment_year": cgwb.get("assessment_year")},
        "comparability_warning": store.metadata["comparability_warning"],
        "caveats": [
            water["caveat"],
            "Evapotranspiration is treated as if it were all drawn from groundwater; in reality much of it is rainfall "
            "and soil moisture, so the draw is an upper-bound style assumption.",
            "Existing Kikar water use is already reflected in the observed water balance, so comparing the whole draw "
            "(not only its increase) with the remaining buffer overstates the effect.",
            "Where extraction already exceeds the extractable resource, the buffer is zero and every unit of draw counts "
            "as excess.",
            "Extent covers Recorded Forest Area only and excludes Kikar outside forests.",
            "Day Zero is a modelling convention, not a date on which water physically runs out.",
            "Compound growth is held constant for up to 200 years, capped only by land area.",
        ],
        "simulation_horizon_years": day_zero.HORIZON_YEARS,
    }


@lru_cache(maxsize=1)
def day_zero_report(store):
    return {"methodology_and_caveats": methodology(store),
            "all_india": _day_zero_record(store, store.national),
            "states": [_day_zero_record(store, s) for s in store.states]}
