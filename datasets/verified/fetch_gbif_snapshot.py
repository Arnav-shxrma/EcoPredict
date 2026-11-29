"""Snapshot GBIF occurrence-record counts for Prosopis juliflora in India, by state and year.

    python datasets/verified/fetch_gbif_snapshot.py

Writes gbif_snapshot.json next to this file. Counts are records, not area or abundance, and they
change as GBIF is updated, so the snapshot (with its access date) is what the catalog is built from.
"""
import datetime
import json
import os
import urllib.parse
import urllib.request

API = "https://api.gbif.org/v1"
TAXON_KEY = 5358460  # Prosopis juliflora (Sw.) DC.; GBIF treats Neltuma juliflora as its synonym
YEARS = range(2015, 2026)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gbif_snapshot.json")


def get(path, params=None):
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    request = urllib.request.Request(url, headers={"User-Agent": "research-client/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8")), url


def facet(params, name):
    body, url = get("/occurrence/search", {**params, "limit": 0, "facet": name, "facetLimit": 200})
    counts = {c["name"]: c["count"] for f in body["facets"] for c in f["counts"]}
    return body["count"], counts, url


def main():
    base = {"taxonKey": TAXON_KEY, "country": "IN"}
    subdivisions, _ = get("/geocode/gadm/IND/subdivisions", {"limit": 100})
    names = {s["id"]: s["name"] for s in subdivisions}
    years = {}
    for year in YEARS:
        total, by_gid, url = facet({**base, "year": year}, "GADM_LEVEL_1_GID")
        years[str(year)] = {"total": total, "query_url": url,
                            "states": {names.get(g, g): {"gadm_gid": g, "records": n} for g, n in sorted(by_gid.items())}}
    _, by_dataset, _ = facet({**base, "year": "2015,2025"}, "DATASET_KEY")
    datasets = []
    for key, count in sorted(by_dataset.items(), key=lambda kv: -kv[1]):
        meta, _ = get(f"/dataset/{key}")
        datasets.append({"key": key, "title": meta.get("title"), "doi": meta.get("doi"),
                         "license": meta.get("license"), "records_2015_2025": count})
    accessed = datetime.date.today()
    snapshot = {"source_name": "GBIF occurrence records, Prosopis juliflora, India",
                "source_url": f"https://www.gbif.org/occurrence/search?country=IN&taxon_key={TAXON_KEY}",
                "publication_year": accessed.year, "measurement_type": "observed",
                "accessed": accessed.isoformat(), "taxon_key": TAXON_KEY, "country": "IN",
                "years": years, "datasets": datasets}
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(snapshot, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    print("total 2015-2025:", sum(y["total"] for y in years.values()),
          "| with a state:", sum(s["records"] for y in years.values() for s in y["states"].values()))
    print("state names:", sorted({n for y in years.values() for n in y["states"]}))


if __name__ == "__main__":
    main()
