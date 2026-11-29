"""Add the CGWB 2025 assessment to cgwb_groundwater_data.csv from the official compilation PDF.

    python datasets/verified/fetch_cgwb_gwra.py [datasets/raw/GWRA_2025.pdf]

Source: Central Ground Water Board, National Compilation on Dynamic Ground Water Resources of India, 2025,
Annexure I, state-wise table (PDF page 169, printed page 143). The PDF is kept locally, not in the repository.
Rows for assessment year 2025 are replaced; earlier years (from the RBI table) are left untouched.
Values are copied as printed; nothing is recomputed. Needs pypdf.
"""
import csv
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEFAULT_PDF = os.path.join(ROOT, "datasets", "raw", "GWRA_2025.pdf")
OUT = os.path.join(HERE, "cgwb_groundwater_data.csv")
EXPECTED_SHA256 = "f2453ccf635761707926610e5d96300ae0ab1abf748a860bc3b3a998a32f7b8a"
PDF_PAGE = 169
ASSESSMENT_YEAR = 2025
SOURCE_URL = "https://cgwb.gov.in/GWRA/GWRA_2025.pdf"
SOURCE_NAME = ("CGWB National Compilation on Dynamic Ground Water Resources of India, 2025, Annexure I state-wise "
               f"table (PDF page {PDF_PAGE}, printed page 143)")
STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
# Position (0-based) among the 14 numbers of a row, matching the table's columns 3 to 16.
FIELDS = {"annual_extractable_gw_bcm": 6, "current_annual_extraction_bcm": 10, "net_gw_availability_future_bcm": 12,
          "stage_of_extraction_pct": 13}


def parse(text: str) -> dict:
    """{region: {field: printed text}} for the 28 states and the Grand Total row (reported as All-India)."""
    found = {}
    lines = [line.strip() for line in text.splitlines()]
    for name, region in [(s, s) for s in STATES] + [("Grand Total", "All-India")]:
        prefix = re.compile(rf"^(?:\d+\s+)?{re.escape(name)}\s+((?:[\d.]+\s+){{13}}[\d.]+)\s*$")
        matches = [m.group(1).split() for m in map(prefix.match, lines) if m]
        if len(matches) != 1:
            raise ValueError(f"expected one table row for {name}, found {len(matches)}")
        found[region] = {field: matches[0][position] for field, position in FIELDS.items()}
    return found


def read_page(path: str) -> str:
    import pypdf

    with open(path, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError(f"unexpected PDF (sha256 {digest})")
    return pypdf.PdfReader(path).pages[PDF_PAGE - 1].extract_text()


def main(path=DEFAULT_PDF):
    table = parse(read_page(path))
    with open(OUT, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        rows = [r for r in reader if r["assessment_year"] != str(ASSESSMENT_YEAR)]
    for region, values in table.items():
        rows.append({"state": region, "assessment_year": str(ASSESSMENT_YEAR), **values, "measurement_type": "observed",
                     "source_name": SOURCE_NAME, "source_url": SOURCE_URL, "publication_year": str(ASSESSMENT_YEAR)})
    order = STATES + ["All-India"]
    rows.sort(key=lambda r: (order.index(r["state"]), int(r["assessment_year"])))
    with open(OUT, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(table)} rows for assessment year {ASSESSMENT_YEAR}; {len(rows)} rows in total")


if __name__ == "__main__":
    main(*sys.argv[1:2])
