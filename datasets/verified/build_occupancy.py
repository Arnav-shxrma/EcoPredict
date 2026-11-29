"""Summarise Prosopis juliflora detections in the national tiger-reserve survey grid.

    python datasets/verified/build_occupancy.py path/to/occupancy_matrix.xlsx

Input: Jhala, Qureshi and Mungi (2025), "Trends in invasive plants in India", Zenodo,
https://doi.org/10.5281/zenodo.17287410 (CC BY 4.0). The file is not stored in this repository.
Output: prosopis_occupancy_wii.csv, one row per survey cycle.

The file gives a grid-cell number only, with no coordinates or state names, so only national totals are possible.
Standard library only.
"""
import csv
import hashlib
import os
import re
import sys
import zipfile
from xml.etree.ElementTree import iterparse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "prosopis_occupancy_wii.csv")
EXPECTED_MD5 = "a3a5a8ef1aa74fb90f3d49ca39c2f6f4"
YEARS = (2006, 2010, 2014, 2018, 2022)
SOURCE_NAME = ("Jhala YV, Qureshi Q, Mungi NA (2025). Trends in invasive plants in India [data set]. Zenodo "
               "(sheet 'matrix', columns pj1-pj5 and nrep)")
SOURCE_URL = "https://doi.org/10.5281/zenodo.17287410"
COLUMNS = ["survey_year", "grid_cells_surveyed", "grid_cells_with_prosopis", "naive_occupancy", "replicates",
           "replicates_with_prosopis", "detection_rate", "measurement_type", "source_name", "source_url",
           "publication_year", "source_file_md5"]
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def sheet_rows(path, sheet="xl/worksheets/sheet1.xml"):
    """Rows of the first worksheet as lists of cell values."""
    archive = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in archive.namelist():
        for _, element in iterparse(archive.open("xl/sharedStrings.xml")):
            if element.tag == NS + "si":
                shared.append("".join(t.text or "" for t in element.iter(NS + "t")))
                element.clear()
    for _, element in iterparse(archive.open(sheet)):
        if element.tag != NS + "row":
            continue
        values = []
        for cell in element.findall(NS + "c"):
            column = 0
            for letter in re.match(r"[A-Z]+", cell.get("r")).group():
                column = column * 26 + ord(letter) - 64
            values += [None] * (column - 1 - len(values))
            raw = cell.find(NS + "v")
            if raw is None:
                values.append(None)
            elif cell.get("t") == "s":
                values.append(shared[int(raw.text)])
            else:
                values.append(float(raw.text))
        element.clear()
        yield values


def summarise(rows):
    header = next(rows)
    index = {name: position for position, name in enumerate(header)}
    data = list(rows)
    records = []
    for cycle, year in enumerate(YEARS, 1):
        replicates = [row[index[f"{year}_nrep"]] or 0 for row in data]
        detections = [row[index[f"pj{cycle}"]] or 0 for row in data]
        surveyed = sum(n > 0 for n in replicates)
        present = sum(d > 0 for d, n in zip(detections, replicates) if n > 0)
        records.append({
            "survey_year": year, "grid_cells_surveyed": surveyed, "grid_cells_with_prosopis": present,
            "naive_occupancy": f"{present / surveyed:.6f}", "replicates": int(sum(replicates)),
            "replicates_with_prosopis": int(sum(detections)),
            "detection_rate": f"{sum(detections) / sum(replicates):.6f}",
            "measurement_type": "derived_from_verified", "source_name": SOURCE_NAME, "source_url": SOURCE_URL,
            "publication_year": 2025, "source_file_md5": EXPECTED_MD5,
        })
    return records


def main(path):
    with open(path, "rb") as handle:
        digest = hashlib.md5(handle.read()).hexdigest()
    if digest != EXPECTED_MD5:
        raise SystemExit(f"Unexpected file (md5 {digest}). Nothing written.")
    records = summarise(sheet_rows(path))
    with open(OUT, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    for record in records:
        print(record["survey_year"], record["grid_cells_with_prosopis"], record["grid_cells_surveyed"],
              record["naive_occupancy"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
