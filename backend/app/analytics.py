"""Assembles the growth/impact linkage and Day Zero responses from the verified store."""
from functools import lru_cache

from app.data import reconcile
from app.data.build_datasets import derived_values
from app.forecasting import day_zero
from app.forecasting.growth import COMPUTED, compute_growth
from app.forecasting.model import extent_forecast

EXTENT = "prosopis_invaded_extent_sq_km"
FORECAST_CASE = "area follows the damped 2050 forecast, then stays flat"


def _linked(store, region, growth, parameter):
    spec = store.metadata["parameters"][parameter]
    year = growth["end_year"]
    cell = store.cell(region, parameter, year)
    annual = None
    if spec["forecast"] == "derived_from_extent" and growth["growth_status"] == COMPUTED:
        annual = derived_values(growth["abs_change_sq_km_yr"], spec, store.metadata["coefficients"])[0]
    return {"name": spec["name"], "plain_name": spec["plain_name"], "value": cell["value"], "unit": spec["unit"],
            "year": year, "annual_change": annual, "measurement_type": cell["measurement_type"]}


def growth_record(store, region):
    growth = store.growth(region)
    series = []
    for point in growth["extent_series"]:
        cell = store.cell(region, EXTENT, point["year"])
        series.append({**point, "measurement_type": cell["measurement_type"], "source_url": cell["source_url"],
                       "reported_value": cell["reported_value"]})
    impacts = {"positive": {}, "negative": {}, "context": {}}
    for pid, spec in store.metadata["parameters"].items():
        if spec["active"] and spec["polarity"] in impacts:
            impacts[spec["polarity"]][pid] = _linked(store, region, growth, pid)
    record = {
        **growth, "state": region, "zone": store.zone(region), "extent_series": series,
        "comparability_warning": store.metadata["comparability_warning"] if growth["survey_years"] else None,
        "evidence": _coverage(store) if region == store.national else store.classes[region]["evidence"],
        "provenance": store.provenance(region), "extent_provenance": store.provenance(region, EXTENT),
        "positive_impacts": impacts["positive"], "negative_impacts": impacts["negative"],
        "context_impacts": impacts["context"],
    }
    if region == store.national:
        record["comparable_states"] = store.measured_states
        record["coverage_note"] = _coverage(store)
    return record


def _coverage(store):
    members = store.measured_states
    return (f"'All-India' here is the sum of the {len(members)} states with a published Kikar area "
            f"({', '.join(members)}). States without a mapped area are not added in, so it is not a full national "
            "total.")


def overall_provenance(store):
    """Counts of every modelled 2015-2025 value (28 states and All-India) by measurement type."""
    totals = {}
    for region in store.regions:
        for kind, count in store.provenance(region)["counts"].items():
            totals[kind] = totals.get(kind, 0) + count
    values = sum(totals.values())
    return {"counts": totals, "total_values": values,
            "percent": {kind: round(100.0 * count / values, 2) for kind, count in totals.items()},
            "data_classes": {c: [s for s in store.states if store.data_class(s) == c]
                             for c in ("measured", "estimate", "zero")}}


@lru_cache(maxsize=1)
def kikar_growth(store):
    return {"all_india": growth_record(store, store.national),
            "states": [growth_record(store, s) for s in store.states], "provenance": overall_provenance(store)}


def _edition_cases(store, region):
    """The same state with the 2023 edition adjustment moved to the quartiles of the other-species ratios."""
    published = {int(k): v for k, v in store.classes.get(region, {}).get("published_extent_sq_km", {}).items()}
    if 2023 not in published:
        return []
    meta = store.metadata["reconciliation"]
    survey = {p["survey_year"]: p["occupancy"] for p in meta["survey_occupancy"] if p["used"]}
    index = reconcile.occupancy_index(survey)
    base = {int(k): v for k, v in meta["edition_factors"].items()}
    cases = []
    for label, key in (("2023 edition shift: lower quartile", "lower_quartile"),
                       ("2023 edition shift: upper quartile", "upper_quartile")):
        factors = {**base, 2023: {**base[2023], "factor": base[2023][key]}}
        series = {y: v for y, (v, _) in reconcile.measured_series(published, factors, index).items()}
        cases.append((label, compute_growth(series, published, "measured")))
    return cases


def _components(store, growth_by_state):
    return [{"state": state, "extent_sq_km": growth["end_extent_sq_km"], "cagr_pct": growth["cagr_pct"],
             "area_limit_sq_km": store.area_limit(state)} for state, growth in growth_by_state.items()]


def _edition_growth(store, label):
    """Growth of every measured state under one of the alternative 2023 survey adjustments."""
    return {state: dict(_edition_cases(store, state)).get(label, store.growth(state)) for state in store.measured_states}


def national_spread(store, baselines=()):
    """What happens to India's spare groundwater if the states whose Kikar is growing keep compounding."""
    cgwb = store.cgwb[store.national]
    coefficients = store.metadata["coefficients"]
    water = coefficients["water_use_mm_per_year"]
    buffer_bcm, extractable = cgwb["net_gw_availability_future_bcm"], cgwb["annual_extractable_gw_bcm"]
    current = {state: store.growth(state) for state in store.measured_states}
    components = _components(store, current)
    base_year = store.growth(store.national)["end_year"]

    def run(parts, millimetres):
        return day_zero.uncontrolled_spread(parts, buffer_bcm, extractable, millimetres)

    def dated(result):
        years, exceeds = result["years_to_day_zero"], result["years_until_kikar_exceeds_net_buffer"]
        return {"day_zero_status": result["day_zero_status"], "years_to_day_zero": years,
                "day_zero_year": None if years is None else base_year + years,
                "year_draw_exceeds_buffer": None if exceeds is None else base_year + exceeds}

    main = run(components, water["low"])
    at = main["years_to_day_zero"]
    growing, held = [], []
    for part in components:
        if (part["cagr_pct"] or 0) <= 0:
            held.append(part)
            continue
        then = None if at is None else day_zero.spread_extent(part["extent_sq_km"], part["cagr_pct"], at,
                                                              part["area_limit_sq_km"])
        growing.append({"state": part["state"], "cagr_pct": part["cagr_pct"],
                        "extent_now_sq_km": part["extent_sq_km"], "extent_at_day_zero_sq_km": then,
                        "state_area_sq_km": part["area_limit_sq_km"],
                        "share_of_state_area_at_day_zero_pct":
                            None if then is None else then / part["area_limit_sq_km"] * 100.0})
    cases = [("water use: full cover, high", components, water["high"]),
             ("water use: average over invaded area", components,
              coefficients["water_use_invaded_average_mm_per_year"]["value"])]
    for label in ("2023 edition shift: lower quartile", "2023 edition shift: upper quartile"):
        cases.append((label, _components(store, _edition_growth(store, label)), water["low"]))
    return {
        **dated(main), "base_year": base_year,
        "extent_now_sq_km": main["extent_now_sq_km"], "kikar_draw_bcm": main["kikar_draw_bcm"],
        "r_avail_bcm": buffer_bcm, "annual_extractable_gw_bcm": extractable,
        "share_of_spare_used_pct": main["kikar_draw_bcm"] / buffer_bcm * 100.0,
        "water_coefficient_mm": water["low"], "expanding_states": growing,
        "held_flat_states": [part["state"] for part in held],
        "assumption": (f"{', '.join(g['state'] for g in growing) or 'No state'} keeps growing at its 2015-2025 rate, "
                       "limited only by its land area; the other measured states stay at their 2025 area. States "
                       "without a mapped area are not included."),
        "trajectory": [{**point, "year": base_year + point["t"]} for point in main["trajectory"]],
        "sensitivity": [{"case": case, "water_coefficient_mm": millimetres, **dated(run(parts, millimetres))}
                        for case, parts, millimetres in cases],
        "baselines": list(baselines),
    }


def _day_zero_record(store, region):
    growth = store.growth(region)
    cgwb = store.cgwb.get(region)
    coefficients = store.metadata["coefficients"]
    water = coefficients["water_use_mm_per_year"]
    limit = store.area_limit(region)
    main = day_zero.assess(growth, cgwb, water["low"], limit)
    cases = [("water use: full cover, high", growth, water["high"]),
             ("water use: average over invaded area", growth,
              coefficients["water_use_invaded_average_mm_per_year"]["value"])]
    cases += [(label, alternative, water["low"]) for label, alternative in _edition_cases(store, region)]
    if growth["data_class"] == "measured":
        ahead = extent_forecast(store, region, "ensemble")
        path = [growth["end_extent_sq_km"]] + [ahead[year]["value"] for year in sorted(ahead)]
        cases.append((FORECAST_CASE, growth, water["low"], path))
    sensitivity = []
    for case, series_growth, millimetres, *path in cases:
        alternative = day_zero.assess(series_growth, cgwb, millimetres, limit, path[0] if path else None)
        sensitivity.append({"case": case, **{k: alternative[k] for k in (
            "water_coefficient_mm", "cagr_pct", "day_zero_status", "years_to_day_zero", "day_zero_year",
            "years_until_kikar_exceeds_net_buffer", "kikar_draw_bcm")}})
    cgwb = cgwb or {}
    record = {
        **main, "state": region, "data_class": growth["data_class"], "sensitivity": sensitivity,
        "cgwb_assessment_year": cgwb.get("assessment_year"), "cgwb_source_url": cgwb.get("source_url"),
        **{k: cgwb.get(k) for k in ("annual_extractable_gw_bcm", "current_annual_extraction_bcm",
                                    "net_gw_availability_future_bcm", "stage_of_extraction_pct")},
        "low_sample_warning": growth["low_sample_warning"],
        "comparability_warning": store.metadata["comparability_warning"] if growth["survey_years"] else None,
    }
    if region == store.national:
        record["comparable_states"] = store.measured_states
        record["coverage_note"] = (_coverage(store) + " Its water draw is compared with the whole country's "
                                   "groundwater buffer.")
        trend = {"case": "net national trend (all measured states together)", **{k: main[k] for k in (
            "day_zero_status", "years_to_day_zero", "day_zero_year", "cagr_pct")}}
        slow = next(s for s in sensitivity if s["case"] == FORECAST_CASE)
        damped = {"case": "damped 2050 forecast, then flat", **{k: slow[k] for k in (
            "day_zero_status", "years_to_day_zero", "day_zero_year", "cagr_pct")}}
        record["uncontrolled_spread"] = national_spread(store, (trend, damped))
    return record


def methodology(store):
    water = store.metadata["coefficients"]["water_use_mm_per_year"]
    cgwb = store.cgwb.get(store.national, {})
    return {
        "headline_warning": ("Screening calculation only. Most yearly areas are filled in between a few survey "
                             "figures that are not like-for-like, so growth rates and Day Zero years are unreliable "
                             "and must not be used for decisions."),
        "formulas": [
            "kikar_draw_bcm = extent_sq_km x W_mm x 1000 / 1e9",
            "E(t) = min(E0 x (1 + cagr/100)^t, geographic area), t = 0..200 from 2025, only when cagr > 0; cagr is "
            "taken from the 2015-2025 modelled area series",
            "R_avail = published net availability for future use, otherwise max(0, extractable - extraction)",
            "years_until_kikar_exceeds_net_buffer = first t with draw(t) >= R_avail (only when R_avail > 0)",
            "excess(t) = max(0, draw(t) - R_avail); Day Zero = first t where the running sum of excess >= one year "
            "of extractable groundwater",
        ],
        "water_coefficient": {**water, "headline_value_mm": water["low"]},
        "buffer_column_used": ("net_gw_availability_future_bcm, as published in the CGWB 2025 compilation"),
        "groundwater_source": {"source_name": cgwb.get("source_name"), "source_url": cgwb.get("source_url"),
                               "assessment_year": cgwb.get("assessment_year")},
        "comparability_warning": store.metadata["comparability_warning"],
        "reconciliation": store.metadata["reconciliation"],
        "caveats": [
            water["caveat"],
            "Evapotranspiration is treated as if it were all drawn from groundwater; in reality much of it is rainfall "
            "and soil moisture, so the draw is an upper-bound style assumption.",
            "Existing Kikar water use is already reflected in the observed water balance, so comparing the whole draw "
            "(not only its increase) with the remaining buffer overstates the effect.",
            "Where the published net availability is small, almost any growth in draw counts against it.",
            "Extent covers Recorded Forest Area only and excludes Kikar outside forests.",
            "Day Zero is a modelling convention, not a date on which water physically runs out.",
            "Compound growth is held constant for up to 200 years, capped only by land area. This differs from the "
            "damped model forecasts shown to 2050; a sensitivity case shows the result if the area follows the "
            "forecast instead.",
            "Only states with a published area are dated; states without a mapped area are not assessed.",
            "All-India uncontrolled spread: growing states keep compounding (capped by land area), all other measured "
            "states stay at their 2025 area, and the summed draw is compared with the national net availability. "
            "Day Zero = first year the running excess reaches one year of national extractable groundwater.",
        ],
        "simulation_horizon_years": day_zero.HORIZON_YEARS,
    }


@lru_cache(maxsize=1)
def day_zero_report(store):
    return {"methodology_and_caveats": methodology(store),
            "all_india": _day_zero_record(store, store.national),
            "states": [_day_zero_record(store, s) for s in store.states]}
