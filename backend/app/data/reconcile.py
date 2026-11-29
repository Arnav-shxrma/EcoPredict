"""Turn sparse, non-comparable Prosopis juliflora survey figures into one 2015-2025 area series per state.

Every state falls into one of three classes:

measured   The state has at least one published invaded-extent figure. Each figure is divided by the typical shift of
           its report edition (measured on OTHER invasive species), which puts it on the ISFR 2019 scale. Years between
           figures are interpolated; years outside them follow the national survey-grid occupancy of Prosopis.
estimate   Prosopis is documented in the state but no area is published. The value is half the smallest "reporting
           limit" (the extent of the last species listed in the state's invasive table), range 0 to that limit.
zero       No occurrence record and never listed in the state's invasive tables. Recorded as zero, with the reporting
           limit kept as the upper bound. This is absence of records, not a survey showing absence.
"""
from statistics import median, quantiles

REFERENCE_EDITION = 2019
YEARS = range(2015, 2026)
KIKAR = "prosopis juliflora"
# Documented presence for states without a published area or any occurrence record.
LITERATURE_PRESENCE = {
    "Bihar": "reported in the state (FAO technical manual cited in a search summary); no area published",
    "Jharkhand": "listed among forest invaders in Jharkhand inventory studies; no area published",
}


def species_key(name: str) -> str:
    words = name.split("/")[0].replace("Par t", "Part").lower().split()
    return (words[0][:5] + (words[1][:4] if len(words) > 1 else ""))


def edition_factors(table_rows: list) -> dict:
    """{edition: {factor, n_pairs, quartiles}}: median ratio to the reference edition, excluding Prosopis."""
    values = {(r["state"], int(r["edition"]), species_key(r["species"])): float(r["extent_sq_km"]) for r in table_rows}
    kikar = species_key(KIKAR)
    factors = {REFERENCE_EDITION: {"factor": 1.0, "n_pairs": 0, "lower_quartile": 1.0, "upper_quartile": 1.0}}
    for edition in sorted({key[1] for key in values} - {REFERENCE_EDITION}):
        ratios = [value / values[(state, REFERENCE_EDITION, species)]
                  for (state, year, species), value in values.items()
                  if year == edition and species != kikar and (state, REFERENCE_EDITION, species) in values]
        low, _, high = quantiles(ratios, n=4)
        factors[edition] = {"factor": median(ratios), "n_pairs": len(ratios), "lower_quartile": low,
                            "upper_quartile": high}
    return factors


def reporting_limits(table_rows: list, factors: dict) -> dict:
    """{state: {limit, edition, published, rank}} - the smallest limit across editions, on the reference scale."""
    last = {}
    for row in table_rows:
        key = (row["state"], int(row["edition"]))
        if key not in last or int(row["rank"]) > int(last[key]["rank"]):
            last[key] = row
    limits = {}
    for (state, edition), row in last.items():
        scaled = float(row["extent_sq_km"]) / factors[edition]["factor"]
        if state not in limits or scaled < limits[state]["limit"]:
            limits[state] = {"limit": scaled, "edition": edition, "published": float(row["extent_sq_km"]),
                             "rank": int(row["rank"]), "source_url": row["source_url"],
                             "source_locator": row["source_locator"], "publication_year": int(row["publication_year"])}
    return limits


def occupancy_index(survey: dict, years=YEARS) -> dict:
    """{year: national occupancy}, linear between survey cycles and held flat outside them."""
    points = sorted(survey.items())
    index = {}
    for year in years:
        if year <= points[0][0]:
            index[year] = points[0][1]
        elif year >= points[-1][0]:
            index[year] = points[-1][1]
        else:
            for (y0, v0), (y1, v1) in zip(points, points[1:]):
                if y0 <= year <= y1:
                    index[year] = v0 + (v1 - v0) * (year - y0) / (y1 - y0)
                    break
    return index


def measured_series(published: dict, factors: dict, index: dict, years=YEARS) -> dict:
    """{year: (value, kind)} from {edition: published_sq_km}. kind: observed | adjusted | interpolated."""
    anchors = {year: value / factors[year]["factor"] for year, value in published.items()}
    first, last = min(anchors), max(anchors)
    series = {}
    for year in years:
        if year in anchors:
            series[year] = (anchors[year], "observed" if year == REFERENCE_EDITION else "adjusted")
        elif first < year < last:
            y0 = max(y for y in anchors if y < year)
            y1 = min(y for y in anchors if y > year)
            value = anchors[y0] + (anchors[y1] - anchors[y0]) * (year - y0) / (y1 - y0)
            series[year] = (value, "interpolated")
        else:
            nearest = first if year < first else last
            series[year] = (anchors[nearest] * index[year] / index[nearest], "interpolated")
    return series


def classify(state: str, published: dict, gbif_records: int, listed_in_tables: bool):
    """(class, evidence sentence)."""
    if published:
        years = ", ".join(str(y) for y in sorted(published))
        return "measured", f"Published invaded extent in ISFR {years}."
    if gbif_records > 0:
        return "estimate", f"{gbif_records} GBIF occurrence records 2015-2025, but no published area."
    if state in LITERATURE_PRESENCE:
        return "estimate", f"Prosopis juliflora is {LITERATURE_PRESENCE[state]}."
    if listed_in_tables:
        return "estimate", "Listed in a state invasive table without an area."
    return "zero", ("No GBIF occurrence record 2015-2025 and not listed in the state's ISFR invasive tables. "
                    "Absence of records, not a survey showing absence.")
