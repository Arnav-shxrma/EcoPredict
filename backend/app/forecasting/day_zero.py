"""Day Zero: when could uncontrolled Prosopis juliflora spread use up the groundwater buffer?

This is an auditable screening calculation, not a hydrological model.

Units
    1 sq km = 100 ha = 1,000,000 m2
    1 mm of evapotranspiration over 1 sq km = 1,000 m3
    1 BCM = 1e9 m3
    draw_bcm = extent_sq_km * water_mm_per_year * 1000 / 1e9

Simulation, t = 0..200 years from the last year of the area series, y0 (2025)
    E(t)       = min(E0 * (1 + r) ** t, state geographic area)          r = 2015-2025 CAGR / 100, only if r > 0
    draw(t)    = draw_bcm(E(t))
    excess(t)  = max(0, draw(t) - R)                                    R = remaining buffer, BCM/year
    C(t)       = excess(0) + ... + excess(t)

    years_until_kikar_exceeds_net_buffer : first t with draw(t) >= R   (only if R > 0)
    years_to_cumulative_day_zero         : first t with C(t) >= A      (A = one year of extractable resource)

A second, slower case replaces compound growth with the damped ensemble forecast to 2050, held flat afterwards.

Only measured states are simulated. A state with an area estimate shows its water draw but gets no date, and a
state with no recorded Kikar draws no water.
"""
import math

HORIZON_YEARS = 200
M3_PER_BCM = 1e9
M3_PER_MM_SQ_KM = 1000.0

PROJECTED = "projected"
INSUFFICIENT = "insufficient_data"
NOT_INCREASING = "not_projected_non_increasing_kikar"
BEYOND_HORIZON = "beyond_200_year_horizon"
ZERO_KIKAR = "no_depletion_zero_kikar"
ESTIMATE_ONLY = "not_assessed_estimate_only"

RISK = {PROJECTED: "active_depletion_risk", NOT_INCREASING: "no_projected_depletion",
        BEYOND_HORIZON: "no_projected_depletion", INSUFFICIENT: "insufficient_data",
        ZERO_KIKAR: "zero_kikar_water_draw", ESTIMATE_ONLY: "not_assessed_estimate_only"}


def kikar_water_draw_bcm(extent_sq_km: float, water_mm: float) -> float:
    return extent_sq_km * water_mm * M3_PER_MM_SQ_KM / M3_PER_BCM


def remaining_buffer(cgwb: dict):
    """(R in BCM/year, which CGWB figure it came from). Prefers the published future-use availability."""
    published = cgwb.get("net_gw_availability_future_bcm")
    if published is not None:
        return published, "net_gw_availability_future_bcm"
    extractable = cgwb.get("annual_extractable_gw_bcm")
    extraction = cgwb.get("current_annual_extraction_bcm")
    if extractable is None or extraction is None:
        return None, None
    return (max(0.0, extractable - extraction),
            "max(0, annual_extractable_gw_bcm - current_annual_extraction_bcm)")


def simulate(extent_sq_km, cagr_pct, buffer_bcm, annual_extractable_bcm, water_mm,
             area_limit_sq_km=None, horizon=HORIZON_YEARS, path=None) -> dict:
    """Run the spread simulation. Inputs must already be validated (rate > 0, no missing values).

    path: optional areas for t = 0, 1, ... used instead of compound growth, held at its last value afterwards.
    """
    rate = 0.0 if path else cagr_pct / 100.0
    exceeds_at = day_zero_at = capped_at = None
    cumulative = 0.0
    trajectory = []
    log_limit = math.log(area_limit_sq_km / extent_sq_km) if area_limit_sq_km and not path else None
    for t in range(horizon + 1):
        if path:
            extent = path[min(t, len(path) - 1)]
        elif log_limit is not None and t * math.log1p(rate) >= log_limit:
            extent = max(area_limit_sq_km, extent_sq_km)
            capped_at = t if capped_at is None else capped_at
        else:
            extent = extent_sq_km * (1.0 + rate) ** t
        draw = kikar_water_draw_bcm(extent, water_mm)
        cumulative += max(0.0, draw - buffer_bcm)
        if exceeds_at is None and buffer_bcm > 0 and draw >= buffer_bcm:
            exceeds_at = t
        trajectory.append({"t": t, "extent_sq_km": extent, "kikar_draw_bcm": draw, "cumulative_excess_bcm": cumulative})
        if cumulative >= annual_extractable_bcm and cumulative > 0:
            day_zero_at = t
            break
    return {"years_until_kikar_exceeds_net_buffer": exceeds_at, "years_to_cumulative_day_zero": day_zero_at,
            "extent_capped_from_year": capped_at, "trajectory": trajectory}


def spread_extent(extent_sq_km: float, cagr_pct: float, t: int, area_limit_sq_km=None) -> float:
    """Area after t years: compound growth capped at the land area. A region that is not growing is held flat."""
    if not extent_sq_km or cagr_pct is None or cagr_pct <= 0:
        return extent_sq_km
    if area_limit_sq_km:
        if t * math.log1p(cagr_pct / 100.0) >= math.log(area_limit_sq_km / extent_sq_km):
            return max(area_limit_sq_km, extent_sq_km)
    return extent_sq_km * (1.0 + cagr_pct / 100.0) ** t


def uncontrolled_spread(components: list, buffer_bcm: float, annual_extractable_bcm: float, water_mm: float,
                        horizon=HORIZON_YEARS) -> dict:
    """National scenario: every growing state keeps compounding; every other state is held at its current area.

    components: [{"extent_sq_km", "cagr_pct", "area_limit_sq_km"}], one per state. Declining states are not allowed
    to shrink, because the question is what happens if nothing controls the spread. Their total water draw is
    compared with the national buffer using the same excess and Day Zero rules as a single region.
    """
    growing = [c for c in components if (c["cagr_pct"] or 0) > 0]
    path = [sum(spread_extent(c["extent_sq_km"], c["cagr_pct"], t, c["area_limit_sq_km"]) for c in components)
            for t in range(horizon + 1)]
    run = simulate(path[0], 0.0, buffer_bcm, annual_extractable_bcm, water_mm, horizon=horizon, path=path)
    years = run["years_to_cumulative_day_zero"]
    if not growing:
        status = NOT_INCREASING
        run = {"years_until_kikar_exceeds_net_buffer": None, "years_to_cumulative_day_zero": None, "trajectory": []}
        years = None
    else:
        status = BEYOND_HORIZON if years is None else PROJECTED
    return {"day_zero_status": status, "years_to_day_zero": years,
            "years_until_kikar_exceeds_net_buffer": run["years_until_kikar_exceeds_net_buffer"],
            "extent_now_sq_km": path[0], "kikar_draw_bcm": kikar_water_draw_bcm(path[0], water_mm),
            "trajectory": run["trajectory"]}


def assess(growth: dict, cgwb: dict, water_mm: float, area_limit_sq_km=None, path=None) -> dict:
    """Day Zero result for one region from its growth record and CGWB figures."""
    result = _assess(growth, cgwb, water_mm, area_limit_sq_km, path)
    return {**result, "risk_class": RISK[result["day_zero_status"]]}


def _assess(growth: dict, cgwb: dict, water_mm: float, area_limit_sq_km=None, path=None) -> dict:
    extent = growth.get("end_extent_sq_km")
    base_year = growth.get("end_year")
    buffer_bcm, basis = remaining_buffer(cgwb) if cgwb else (None, None)
    extractable = cgwb.get("annual_extractable_gw_bcm") if cgwb else None
    draw = None if extent is None else kikar_water_draw_bcm(extent, water_mm)
    result = {
        "day_zero_status": INSUFFICIENT, "years_to_day_zero": None, "day_zero_year": None,
        "base_year": base_year, "extent_base_sq_km": extent, "cagr_pct": growth.get("cagr_pct"),
        "growth_status": growth.get("growth_status"), "water_coefficient_mm": water_mm,
        "kikar_draw_bcm": draw, "r_avail_bcm": buffer_bcm, "r_avail_basis": basis,
        "kikar_share_of_buffer_pct": (draw / buffer_bcm * 100.0) if draw is not None and buffer_bcm else None,
        "no_remaining_buffer": buffer_bcm is not None and buffer_bcm <= 0,
        "years_until_kikar_exceeds_net_buffer": None, "years_to_cumulative_day_zero": None,
        "extent_capped_from_year": None, "trajectory": [],
    }
    data_class = growth.get("data_class", "measured")
    if data_class == "zero":
        result["day_zero_status"] = ZERO_KIKAR
        return result
    if data_class == "estimate":
        result["day_zero_status"] = ESTIMATE_ONLY
        return result
    if growth.get("growth_status") != "computed" or extent is None or buffer_bcm is None or not extractable:
        return result
    if not path and growth["cagr_pct"] <= 0:
        result["day_zero_status"] = NOT_INCREASING
        return result
    run = simulate(extent, growth["cagr_pct"], buffer_bcm, extractable, water_mm, area_limit_sq_km, path=path)
    years = run["years_to_cumulative_day_zero"]
    result.update(run)
    result["trajectory"] = [{**point, "year": base_year + point["t"]} for point in run["trajectory"]]
    if years is None:
        result["day_zero_status"] = BEYOND_HORIZON
    else:
        result.update(day_zero_status=PROJECTED, years_to_day_zero=years, day_zero_year=base_year + years)
    return result
