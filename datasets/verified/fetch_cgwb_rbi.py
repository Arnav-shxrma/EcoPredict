"""Build cgwb_groundwater_data.csv from RBI Handbook of Statistics on Indian States, Table 107.

    python datasets/verified/fetch_cgwb_rbi.py

The table republishes CGWB's National Compilation on Dynamic Ground Water Resources of India.
It does not carry "net ground water availability for future use", so that column stays empty.
CGWB's own site, PIB and the Jal Shakti site refused automated requests, so they were not used.
Values are copied as printed; nothing is recomputed or filled.
"""
import csv
import os
import re
import urllib.request
from html.parser import HTMLParser

URL = "https://www.rbi.org.in/scripts/PublicationsView.aspx?id=23556"
SOURCE_NAME = ("RBI Handbook of Statistics on Indian States 2024-25, Table 107: State-wise Status of Ground Water "
               "Extraction in India (source: CGWB National Compilation on Dynamic Ground Water Resources of India)")
PUBLICATION_YEAR = 2025  # Handbook released 11 December 2025
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "cgwb_groundwater_data.csv")
STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
COLUMNS = [
    "state", "assessment_year", "annual_extractable_gw_bcm", "current_annual_extraction_bcm",
    "net_gw_availability_future_bcm", "stage_of_extraction_pct", "measurement_type", "source_name", "source_url",
    "publication_year",
]


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def parse(page: str) -> list:
    """Rows for the 28 states and All-India, one per assessment year, from the table's header rows."""
    parser = Tables()
    parser.feed(page)
    wanted = {name.lower(): name for name in STATES}
    wanted["all india"] = "All-India"
    years, records = [], {}
    for row in parser.rows:
        if row and re.fullmatch(r"State/\s*UT", row[0]):
            years = [int(re.search(r"\((20\d\d)\)", cell).group(1)) for cell in row[1::3]]
            continue
        state = wanted.get(row[0].lower()) if row else None
        if not state or len(row) != 1 + 3 * len(years):
            continue
        for index, year in enumerate(years):
            extractable, extraction, stage = (cell.rstrip("*") for cell in row[1 + 3 * index:4 + 3 * index])
            records[(state, year)] = {
                "state": state, "assessment_year": year, "annual_extractable_gw_bcm": extractable,
                "current_annual_extraction_bcm": extraction, "net_gw_availability_future_bcm": "",
                "stage_of_extraction_pct": stage, "measurement_type": "observed", "source_name": SOURCE_NAME,
                "source_url": URL, "publication_year": PUBLICATION_YEAR,
            }
    order = STATES + ["All-India"]
    return sorted(records.values(), key=lambda r: (order.index(r["state"]), r["assessment_year"]))


def main():
    request = urllib.request.Request(URL, headers={"User-Agent": "research-client/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        records = parse(response.read().decode("utf-8", "replace"))
    years = sorted({r["assessment_year"] for r in records})
    expected = (len(STATES) + 1) * len(years)
    if not years or len(records) != expected:
        raise SystemExit(f"Table layout changed: {len(records)} rows, expected {expected}. File not written.")
    with open(OUT, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print(f"{len(records)} rows, assessment years {years}")


if __name__ == "__main__":
    main()
