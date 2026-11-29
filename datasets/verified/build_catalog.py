"""Build the verified Prosopis juliflora catalog.

    python datasets/verified/build_catalog.py

Writes prosopis_juliflora_data.csv and sources_catalog.json next to this file.

Rule: every number below was transcribed from the cited document (see source_locator and
evidence_level) or comes from gbif_snapshot.json. Nothing is interpolated, converted or estimated.
Missing values stay empty and are marked not_reported with a reason.
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ACCESSED = "2026-11-29"
YEARS = range(2015, 2026)
STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
UNION_TERRITORIES = {"Delhi", "Chandigarh", "Puducherry"}
COLUMNS = [
    "record_id", "state", "region_type", "country", "year", "metric", "value", "value_min", "value_max",
    "uncertainty", "unit", "spatial_scope", "measurement_type", "evidence_level", "not_reported_reason",
    "data_period", "source_id", "source_name", "source_url", "publication_year", "source_locator", "notes",
]

# --------------------------------------------------------------------------------------------- sources
FSI = "Forest Survey of India (FSI), MoEFCC"
ISFR19_STATE_URL = "http://fsi.nic.in/isfr19/vol2/isfr-2019-vol-ii-{slug}.pdf"
ISFR23_V1_URL = "http://fsi.nic.in/uploads/isfr2023/isfr_book_eng-vol-1_2023.pdf"
ISFR23_V2_URL = "http://fsi.nic.in/uploads/isfr2023/isfr_book_eng-vol-2_2023.pdf"


def source(sid, title, year, url, access, supports, limitations, **extra):
    return {"source_id": sid, "title": title, "publication_year": year, "url": url, "accessed": ACCESSED,
            "access_level": access, "supports": supports, "limitations": limitations, **extra}


SOURCES = [
    source("isfr2019_v2", "India State of Forest Report 2019, Volume II (state and UT chapters)", 2019,
           "http://fsi.nic.in/isfr-volume-ii", "state chapter text and tables read (28 states; Delhi)",
           ["invasive extent inside RFA/Green Wash", "stems inside RFA by diameter class", "TOF relative abundance"],
           ["Only the top five species of each table are published: absence from a table is not absence from the state.",
            "Invasive extent is a sample-plot estimate for Recorded Forest Area / Green Wash only, not the whole state.",
            "State chapters do not state the inventory years behind these tables.",
            "Not like-for-like with ISFR 2021 or 2023: see the isfr2021 entry."],
           publisher=FSI, pdf_url_pattern=ISFR19_STATE_URL),
    source("isfr2023_v1", "India State of Forest Report 2023, Volume I", 2023, ISFR23_V1_URL,
           "text and tables read (chapter 7 and annexures)",
           ["national stems and growing stock in TOF and agroforestry", "state top-three agroforestry species rank"],
           ["Agroforestry figures use NFI plots from 2017-2022; TOF and growing-stock data span 2016-2022.",
            "State table gives only the rank among the top three species, not Prosopis juliflora counts.",
            "Not reported in the top 40 agroforestry species in the 2013 assessment, so no decadal change exists."],
           publisher=FSI),
    source("isfr2023_v2", "India State of Forest Report 2023, Volume II (state and UT chapters)", 2023,
           ISFR23_V2_URL, "state chapter text and tables read",
           ["invasive extent inside RFA/Green Wash", "tree numbers and volume in RFA, rural and urban areas"],
           ["Only the top five species of each table are published: absence from a table is not absence from the state.",
            "Invasive extent is a sample-plot estimate for Recorded Forest Area / Green Wash only.",
            "The report says NFI data of 2016-2022 were used; the period for each state table is not stated separately.",
            "Large differences from ISFR 2019 (e.g. Rajasthan 162 vs 642.73 sq km; Gujarat drops out of the top five) "
            "must not be read as real change without checking method changes."],
           publisher=FSI),
    source("kaur2012", "Community Impacts of Prosopis juliflora Invasion: Biogeographic and Congeneric Comparisons",
           2012, "https://doi.org/10.1371/journal.pone.0044966", "open-access full text checked",
           ["understory plant species richness under canopy vs open, India"],
           ["Four small field sites sampled 2008-2010 (before the 2015-2025 window).",
            "Understory richness only; absolute richness values appear in figures and were not transcribed.",
            "The Rajasthan control plots were about 2 km away (not paired)."],
           authors="Kaur R, Gonzales WL, Llambi LD, Soriano PJ, Callaway RM, Rout ME, Gallaher TJ, Inderjit",
           journal="PLoS ONE 7(9): e44966"),
    source("akilprasath2024", "Characterization of carbon fluxes, stock and nutrients in the sacred forest groves and "
           "invasive vegetation stands within the human dominated landscapes of a tropical semi-arid region", 2024,
           "https://doi.org/10.1038/s41598-024-55294-0", "open-access full text checked (PMC10894248)",
           ["biomass, carbon stock, tree species richness, modelled soil erosion, carbon flux in P. juliflora stands"],
           ["50 monodominant stands in six central Tamil Nadu districts; sampling years not found in the text checked.",
            "Soil erosion is a RUSLE model output, not a measurement.",
            "Comparison stands are sacred groves, not uninvaded open land, so differences are not a causal invasion effect.",
            "Large standard deviations relative to means."],
           authors="Akil Prasath RV, Mohanraj R, Balaramdas KR, Jhony Kumar Tagore A, Raja P, Rajasekaran A",
           journal="Scientific Reports 14: 4513"),
    source("meena2019", "Assessment of above- and belowground carbon pools in a semi-arid forest ecosystem of Delhi, India",
           2019, "https://doi.org/10.1186/s13717-019-0163-y", "abstract only (via OpenAlex)",
           ["share of tree biomass held by P. juliflora in two Delhi ridge forests"],
           ["Abstract gives an approximate share only; forest totals cover all species and are not recorded here.",
            "Sampling years not stated in the abstract."],
           authors="Meena A, Bidalia A, Hanief M, Dinakaran J, Rao KS", journal="Ecological Processes 8: 8"),
    source("gupta2024", "Use of remote sensing and GIS in assessing the impact of Prosopis juliflora proliferation on "
           "land use, land cover and diversity of native flora at Point Calimere Wildlife Sanctuary, India", 2024,
           "https://doi.org/10.11609/jott.8164.16.1.24451-24462", "abstract only",
           ["P. juliflora area growth inside one Tamil Nadu sanctuary"],
           ["Single protected area; the abstract does not state the end year of the 6 sq km value.",
            "Whole sq km values; classification accuracy 85% refers to land-cover change detection."],
           authors="Gupta S, Arandhara S, Sathishkumar S, Baskaran N", journal="Journal of Threatened Taxa 16(1)"),
    source("tnfd_page", "Tamil Nadu Forest Department, Invasive Species: progress on removal up to June 2026", 2026,
           "https://www.forests.tn.gov.in/pages/view/INVASIVESPECIES", "web page table read",
           ["infested, removed and remaining area, Tamil Nadu"],
           ["No survey year or spatial scope definition on the page; dated only by the 'upto June 2026' removal cut-off.",
            "Page contains placeholder text and may change."]),
    source("mhc2026", "Madras High Court, W.P.(MD) Nos. 16485 & 14699 of 2015 and W.P. No. 3075 of 2017, order of "
           "18 March 2026 (quoting a Water Resources Department status report)", 2026,
           "https://www.cseindia.org/Prosophis-juliflora-Madras-HC-order-March18-2026.pdf",
           "order text read (copy hosted by CSE, not the court website)",
           ["P. juliflora infested and removed area reported by the Water Resources Department, Tamil Nadu"],
           ["Administrative figure quoted from an earlier 2022 order; survey method not described.",
            "The quoted passage orders action on areas in water bodies; the exact survey scope is not defined.",
            "Must not be added to the Forest Department figure: different agencies, scopes and dates."]),
    source("gbif", "GBIF occurrence records, Prosopis juliflora (taxonKey 5358460), India, 2015-2025", 2026,
           "https://www.gbif.org/occurrence/search?country=IN&taxon_key=5358460", "API facet counts (gbif_snapshot.json)",
           ["occurrence record counts by state and year"],
           ["Presence records driven by observer effort; NOT extent, density or abundance.",
            "Zero records does not mean the plant is absent.", "Counts change as GBIF is updated.",
            "State assigned from record coordinates using GADM boundaries.",
            "Includes datasets under CC BY-NC; check licences before commercial use.",
            "API snapshot, not a GBIF download with a citable DOI; create one before formal publication."]),
    source("shiferaw2021", "Water use of Prosopis juliflora and its impacts on catchment water budget and rural "
           "livelihoods in Afar Region, Ethiopia", 2021, "https://doi.org/10.1038/s41598-021-81776-6",
           "open-access full text checked (PMC7846740)",
           ["tree transpiration, stand evapotranspiration and water use per unit area"],
           ["Ethiopia, not India: climate and soils differ; transfer needs validation.",
            "Short record: sap flow Nov 2016-Jan 2018, eddy covariance Jan-Nov 2017 at one site.",
            "The text's 'about six times' South African water use does not match its own figures (1241-1350 vs 544 mm/y).",
            "Per-tree mm/day rests on an assumed 2 m2 canopy area, so it is not recorded here."],
           authors="Shiferaw H, Alamirew T, Dzikiti S, Bewket W, Zeleke G, Schaffner U",
           journal="Scientific Reports 11: 2688"),
    source("mbaabu2020", "Restoration of degraded grasslands, but not invasion by Prosopis juliflora, avoids trade-offs "
           "between climate change mitigation and other ecosystem services", 2020,
           "https://doi.org/10.1038/s41598-020-77126-7", "open-access full text checked (PMC7686326)",
           ["soil organic carbon stock to 1 m under invasion vs degraded grassland"],
           ["Kenya (Baringo County), not India.", "Prosopis stands established 25-35 years, often on degraded land.",
            "Soil sampled 2017 and 2018 dry seasons."],
           authors="Mbaabu PR, Olago D, Gichaba M, Eckert S, Eschen R, Oriaso S, Choge SK, Linders TEW, Schaffner U",
           journal="Scientific Reports 10: 20391"),
    source("isfr2021", "India State of Forest Report 2021 (chapter 13 state chapters and annexures)", 2021,
           "https://fsi.nic.in/isfr-2021/chapter-13.pdf",
           "page images searched with OCR; every Prosopis juliflora value read from the page image",
           ["invasive extent inside RFA/Green Wash", "stems inside RFA by diameter class", "TOF relative abundance",
            "national TOF stems and volume (diameter 10 cm and above)"],
           ["Only the top five species of each table are published: absence from a table is not absence from the state.",
            "From 2019 to 2021 every one of 20 invasive-species estimates checked in Andhra Pradesh, Gujarat, Haryana "
            "and Rajasthan fell to 49-57% of its 2019 value, so the two editions are not like-for-like.",
            "The Delhi diameter-class table prints its unit as sq km, apparently in error, and is not recorded."],
           publisher=FSI, pdf_urls=["https://fsi.nic.in/isfr-2021/chapter-13.pdf",
                                    "https://fsi.nic.in/isfr-2021/refference-annxure-contribute.pdf"]),
    source("rbi_hsis_t107", "RBI Handbook of Statistics on Indian States 2024-25, Table 107: State-wise Status of "
           "Ground Water Extraction in India (source: CGWB National Compilation)", 2025,
           "https://www.rbi.org.in/scripts/PublicationsView.aspx?id=23556", "web table parsed",
           ["annual extractable groundwater resource, annual extraction and stage of extraction by state "
            "(cgwb_groundwater_data.csv), assessment years 2017, 2020, 2022, 2023, 2024"],
           ["Republication of CGWB figures; 'net ground water availability for future use' is not included.",
            "The 2025 assessment is taken from the original compilation instead (source gwra2025).",
            "West Bengal 2017 and 2020 carry the 2013 assessment.",
            "Punjab 2022 is printed inconsistently (17.07 extractable, 28.02 extraction, stage 165.99); copied as printed."], publisher="Reserve Bank of India"),
    source("gwra2025", "CGWB National Compilation on Dynamic Ground Water Resources of India, 2025", 2025,
           "https://cgwb.gov.in/GWRA/GWRA_2025.pdf",
           "PDF supplied by the user (datasets/raw/GWRA_2025.pdf, not stored in the repository); Annexure I state-wise "
           "table parsed from PDF page 169 (printed page 143) and compared with the page image",
           ["annual extractable resource, annual extraction, net availability for future use and stage of extraction "
            "by state, assessment year 2025 (cgwb_groundwater_data.csv)"],
           ["The All-India row is the table's grand total, which includes union territories.",
            "The table notes minor rounding discrepancies, and a 0.02 BCM lateral-flow contribution in Punjab."],
           publisher="Central Ground Water Board, Ministry of Jal Shakti",
           sha256="f2453ccf635761707926610e5d96300ae0ab1abf748a860bc3b3a998a32f7b8a"),
    source("mungi2025", "Jhala, Qureshi and Mungi: Trends in invasive plants in India (data set)", 2025,
           "https://doi.org/10.5281/zenodo.17287410",
           "open data file (CC BY 4.0) downloaded and summarised (prosopis_occupancy_wii.csv)",
           ["national grid-cell detections of P. juliflora in the 2006, 2010, 2014, 2018 and 2022 survey cycles"],
           ["Grid-cell numbers only: no coordinates or state names, so no state value can be derived.",
            "Occupancy (share of 25 sq km cells with a detection) is not invaded area.",
            "Replicates per cell differ between cycles; the 2006 cycle is far higher than later ones and is not used."],
           authors="Jhala YV, Qureshi Q, Mungi NA", journal="Zenodo"),
    source("tnpiper2022", "Tamil Nadu Policy on Invasive Plants and Ecological Restoration of Habitats (TN PIPER)",
           2022, "https://era-india.org/wp-content/uploads/2022/05/TN-PIPER_plants-invasive-species-list.pdf",
           "PDF text read (copy hosted by ERA-India)",
           ["two Tamil Nadu Forest Department estimates of area under P. juliflora (PDF page 17)"],
           ["The document calls published statewide estimates unavailable and the two figures broad approximations.",
            "Survey years and method are not stated; forest divisions only. Not used in the modelled series."],
           publisher="Government of Tamil Nadu"),
    # ---- consulted, but contributing no values -----------------------------------------------------
    source("isfr2015", "India State of Forest Report 2015", 2015, "http://fsi.nic.in/forest-report-2015",
           "state chapters (181 pages), growing stock, tree cover and annexure searched as page images", [],
           ["No state table or figure for Prosopis juliflora found. The Rajasthan chapter mentions its plantation and "
            "regeneration as a reason for forest cover change, without a value.",
            "The national trees-outside-forests annexure lists 40 leading species and does not include it.",
            "The forest cover chapter was not examined."], publisher=FSI),
    source("isfr2017", "India State of Forest Report 2017", 2017, "http://fsi.nic.in/forest-report-2017",
           "all 28 state chapters, growing stock and tree cover chapters searched as page images", [],
           ["No mention of Prosopis juliflora or invasive species found in the state chapters.",
            "Forest cover, carbon, introduction and annexure chapters were not examined."], publisher=FSI),
    source("bhojvaid1998", "Soil dynamics in an age sequence of Prosopis juliflora planted for sodic soil restoration "
           "in India", 1998, "https://doi.org/10.1016/s0378-1127(97)00310-1", "not accessed (record only)", [],
           ["Likely holds Haryana soil carbon values by plantation age; obtain the full text before use."],
           authors="Bhojvaid PP, Timmer VR", journal="Forest Ecology and Management 106: 181-193"),
    source("kumar2021", "Different Prosopis species influence sodic soil ecology by favouring carbon build-up and "
           "reclamation in North-West India", 2021, "https://doi.org/10.1007/s42965-020-00126-1",
           "not accessed (record only)", [], ["May hold P. juliflora soil carbon values; full text needed."],
           authors="Kumar P et al.", journal="Tropical Ecology 62: 71-81"),
    source("pasha2014", "Satellite image based quantification of invasion and patch dynamics of mesquite (Prosopis "
           "juliflora) in Great Rann of Kachchh, Gujarat", 2014, "https://doi.org/10.1007/s12040-014-0486-0",
           "not accessed (publisher pages refused or required sign-in)", [],
           ["A 42.9% increase 1977-2011 is attributed to it by another abstract; not verified, so not recorded."],
           authors="Pasha SV, Satish KV, Reddy CS, Prasada Rao PVV, Jha CS", journal="J. Earth System Science 123(7)"),
    source("pasha2022", "Trends in Hotspots of Alien Plant Invasion in Kachchh Biosphere Reserve", 2022,
           "https://doi.org/10.1007/s12524-022-01637-1", "not accessed (sign-in required)", [],
           ["Search summaries quote area figures; not verified, so not recorded."],
           authors="Pasha SV, Reddy CS", journal="J. Indian Society of Remote Sensing 51(3)"),
    source("tundia2025", "Possible influences of Prosopis juliflora on groundwater resources in Gujarat", 2025,
           "https://doi.org/10.1016/j.jhydrol.2025.133993", "not accessed (publisher refused the request)", [],
           ["Most relevant Indian groundwater study located; obtain the full text before any groundwater coefficient."],
           authors="Tundia K, Ghosh S, Chinnasamy P", journal="Journal of Hydrology 662: 133993"),
    source("tundia2022", "Satellite based Assessment of Groundwater Depletion by the Invasive Tree Species Prosopis "
           "juliflora in a Semi-Arid Region of Gujarat (EGU22-12254)", 2022,
           "https://doi.org/10.5194/egusphere-egu22-12254", "conference abstract read", [],
           ["Reports no depletion rate or water volume; authors call the 2002-2017 record brief."],
           authors="Tundia K, Rao A, Shastri Y"),
    source("mungi2023", "Distribution, drivers and restoration priorities of plant invasions in India", 2023,
           "https://doi.org/10.1111/1365-2664.14506", "abstract read", [],
           ["Pools all high-concern invasive plants; no Prosopis juliflora figure in the abstract."],
           authors="Mungi NA, Qureshi Q, Jhala YV", journal="Journal of Applied Ecology 60(11)"),
    source("majumdar2025", "Invasive Prosopis associated with large, but idiosyncratic, ecosystem changes and loss of "
           "native biodiversity across India", 2025, "https://doi.org/10.1007/s11258-025-01569-z",
           "not accessed (sign-in required)", [], ["Multi-site Indian impact study; obtain before Phase 2 modelling."],
           authors="Majumdar S, Kaur S, Liao H, et al.", journal="Plant Ecology 226: 1315-1333"),
    source("icfre2020", "A Handbook on Invasive Species", 2020, "https://icfre.gov.in/pdf/books-file/book7.pdf",
           "text extracted and searched", [],
           ["No state or district Prosopis juliflora area table found in the extracted text.",
            "District areas attributed to an ICFRE 2020 publication in akilprasath2024 were not found here, "
            "so they are not recorded."], publisher="Indian Council of Forestry Research and Education"),
]
SOURCE_BY_ID = {s["source_id"]: s for s in SOURCES}


# ---------------------------------------------------------------------------------------------- records
def region(state):
    if state == "All India":
        return "national", "India"
    if not state:
        return "outside_india", ""
    return ("union_territory" if state in UNION_TERRITORIES else "state"), "India"


def record(metric, state, year, source_id, locator, unit="", value="", lo="", hi="", unc="", scope="",
           mtype="observed", evidence="primary_text_checked", period="", notes="", url=None, country=None,
           reason=""):
    region_type, default_country = region(state)
    src = SOURCE_BY_ID.get(source_id, {})
    return {
        "state": state, "region_type": region_type, "country": country or default_country, "year": year,
        "metric": metric, "value": value, "value_min": lo, "value_max": hi, "uncertainty": unc, "unit": unit,
        "spatial_scope": scope, "measurement_type": mtype,
        "evidence_level": "" if mtype == "not_reported" else evidence, "not_reported_reason": reason,
        "data_period": period, "source_id": source_id, "source_name": src.get("title", ""),
        "source_url": url or src.get("url", ""), "publication_year": src.get("publication_year", ""),
        "source_locator": locator, "notes": notes,
    }


RFA = "Recorded Forest Area / Green Wash"
ROWS = []

# ISFR 2019, Volume II: state -> (pdf slug, {metric: (value, table, pdf page)})
ISFR19 = {
    "Andhra Pradesh": ("andhra-pradesh", {"extent": ("94", "11.1.22", 10)}),
    "Gujarat": ("gujarat", {"extent": ("290", "11.8.22", 10), "stems": (("14925", "0", "0"), "11.8.16", 9),
                            "tof_rural": ("5.79", "11.8.19", 10)}),
    "Haryana": ("haryana", {"extent": ("54", "11.9.22", 9), "stems": (("3038", "158", "0"), "11.9.16", 8),
                            "tof_urban": ("8.99", "11.9.20", 9)}),
    "Punjab": ("punjab", {"stems": (("16782", "1001", "0"), "11.22.16", 9)}),
    "Rajasthan": ("rajasthan", {"extent": ("162", "11.23.22", 11), "tof_rural": ("7.57", "11.23.19", 10),
                                "tof_urban": ("15.83", "11.23.20", 10)}),
    "Delhi": ("delhi", {"extent": ("8.13", "11.6.20", 8), "stems": (("588", "12", "0"), "11.6.16", 8),
                        "tof_rural": ("35.35", "11.6.18", 8), "tof_urban": ("5.85", "11.6.19", 8)}),
}
for state, (slug, metrics) in ISFR19.items():
    url = ISFR19_STATE_URL.format(slug=slug)
    for key, (value, table, page) in metrics.items():
        locator = f"Table {table}, PDF page {page} of the state chapter"
        if key == "extent":
            ROWS.append(record("invasive_extent_forest", state, 2019, "isfr2019_v2", locator, "sq km", value,
                               scope=RFA, url=url))
        elif key == "stems":
            for band, count in zip(("10_30cm", "30_60cm", "over_60cm"), value):
                ROWS.append(record(f"stems_forest_dbh_{band}", state, 2019, "isfr2019_v2", locator,
                                   "thousand stems", count, scope=RFA, url=url))
        else:
            area = key.split("_")[1]
            ROWS.append(record(f"tof_{area}_relative_abundance", state, 2019, "isfr2019_v2", locator, "percent",
                               value, scope=f"Trees outside forests, {area}", url=url,
                               notes="Share of tree numbers among species outside forests."))

# ISFR 2023, Volume II. area -> (trees '000, volume M m3, table, pdf page); extent -> (sq km, table, page)
ISFR23 = {
    "Andhra Pradesh": {"rural": ("111773", "1.574", "10.1.15", 50), "urban": ("1082", "0.041", "10.1.16", 50)},
    "Delhi": {"forest": ("544", "0.20", "10.6.12", 102), "rural": ("1136", "0.060", "10.6.13", 103),
              "urban": ("709", "0.055", "10.6.14", 103), "extent": ("9.21", "10.6.16", 103)},
    "Gujarat": {"forest": ("15022", "0.97", "10.8.13", 120), "rural": ("87795", "2.082", "10.8.14", 121),
                "urban": ("1453", "0.059", "10.8.15", 121)},
    "Haryana": {"forest": ("2640", "0.41", "10.9.13", 131), "rural": ("7254", "0.411", "10.9.14", 131),
                "urban": ("627", "0.046", "10.9.15", 131), "extent": ("61.30", "10.9.17", 132)},
    "Karnataka": {"rural": ("99870", "1.470", "10.12.15", 176)},
    "Maharashtra": {"rural": ("85351", "1.983", "10.15.14", 220)},
    "Punjab": {"forest": ("7661", "2.17", "10.21.13", 277), "urban": ("444", "0.027", "10.21.15", 278),
               "extent": ("43.09", "10.21.17", 278)},
    "Rajasthan": {"rural": ("166706", "3.865", "10.22.14", 289), "urban": ("4117", "0.200", "10.22.15", 289),
                  "extent": ("642.73", "10.22.17", 290)},
    "Tamil Nadu": {"rural": ("100552", "2.306", "10.24.14", 311), "urban": ("5664", "0.175", "10.24.15", 311),
                   "extent": ("166.42", "10.24.17", 311)},
    "Telangana": {"rural": ("24927", "0.421", "10.25.14", 321), "urban": ("982", "0.018", "10.25.15", 322)},
    "Uttar Pradesh": {"forest": ("7965", "1.71", "10.27.12", 343), "rural": ("24746", "0.843", "10.27.13", 344),
                      "urban": ("1907", "0.090", "10.27.14", 344), "extent": ("448.92", "10.27.16", 344)},
    "Chandigarh": {"rural": ("4", "0.0010", "10.31.13", 384)},
    "Puducherry": {"rural": ("447", "0.011", "10.36.11", 423)},
}
PERIOD23 = "Report edition 2023; NFI data 2016-2022"
for state, metrics in ISFR23.items():
    for key, values in metrics.items():
        locator = f"Table {values[-2]}, PDF page {values[-1]}"
        if key == "extent":
            ROWS.append(record("invasive_extent_forest", state, 2023, "isfr2023_v2", locator, "sq km", values[0],
                               scope=RFA, period=PERIOD23))
        else:
            scope = RFA if key == "forest" else f"{key.title()} area"
            ROWS.append(record(f"trees_{key}_number", state, 2023, "isfr2023_v2", locator, "thousand trees",
                               values[0], scope=scope, period=PERIOD23))
            ROWS.append(record(f"trees_{key}_volume", state, 2023, "isfr2023_v2", locator, "million cubic m",
                               values[1], scope=scope, period=PERIOD23))

# ISFR 2023, Volume I
for state, rank in {"Andhra Pradesh": 2, "Delhi": 1, "Gujarat": 2, "Rajasthan": 1, "Tamil Nadu": 2,
                    "Telangana": 3, "Puducherry": 1}.items():
    page = 246 if state == "Puducherry" else 245
    ROWS.append(record("agroforestry_species_rank_by_stems", state, 2023, "isfr2023_v1",
                       f"Table 7.4, PDF page {page}", "rank (1 = most stems)", rank, scope="Agroforestry",
                       period="NFI plots 2017-2022", notes="Position in the 'top 3 species' column."))
NATIONAL = [
    ("agroforestry_stems_total", "487625", "thousand stems", "Agroforestry", "Table 7.5, PDF pages 246-247"),
    ("agroforestry_growing_stock", "9.89", "million cubic m", "Agroforestry", "Table 7.5, PDF pages 246-247"),
    ("agroforestry_share_of_all_stems", "5.88", "percent", "Agroforestry", "Section 7.4.3 text, PDF page 247"),
    ("agroforestry_species_rank_by_stems", "3", "rank (1 = most stems)", "Agroforestry", "Table 7.5, PDF page 246"),
    ("agroforestry_stems_dbh_5_10cm", "395927", "thousand stems", "Agroforestry", "Annexure table, PDF page 358"),
    ("agroforestry_stems_dbh_10_30cm", "89125", "thousand stems", "Agroforestry", "Annexure table, PDF page 358"),
    ("agroforestry_stems_dbh_30_50cm", "2127", "thousand stems", "Agroforestry", "Annexure table, PDF page 358"),
    ("agroforestry_stems_dbh_over_50cm", "446", "thousand stems", "Agroforestry", "Annexure table, PDF page 358"),
    ("tof_stems_total", "743130", "thousand stems", "Trees outside forests", "Annexure table, PDF page 353"),
    ("tof_stems_dbh_5_10cm", "605654", "thousand stems", "Trees outside forests", "Annexure table, PDF page 353"),
    ("tof_stems_dbh_10_30cm", "133629", "thousand stems", "Trees outside forests", "Annexure table, PDF page 353"),
    ("tof_stems_dbh_30_60cm", "3426", "thousand stems", "Trees outside forests", "Annexure table, PDF page 353"),
    ("tof_stems_dbh_over_60cm", "421", "thousand stems", "Trees outside forests", "Annexure table, PDF page 353"),
    ("tof_growing_stock", "16.39", "million cubic m", "Trees outside forests", "Annexure table, PDF page 354"),
]
for metric, value, unit, scope, locator in NATIONAL:
    ROWS.append(record(metric, "All India", 2023, "isfr2023_v1", locator, unit, value, scope=scope,
                       period="NFI data 2016-2022",
                       notes="Agroforestry and trees-outside-forests totals overlap in coverage; do not add them."))

# ISFR 2021, chapter 13 (page numbers are pages of chapter-13.pdf)
IMAGE = "page_image_read"
for state, value, table, page in (("Andhra Pradesh", "46", "13.1.19", 12), ("Gujarat", "143", "13.8.19", 71),
                                  ("Haryana", "29", "13.9.19", 80), ("Rajasthan", "83", "13.22.19", 192),
                                  ("Delhi", "3.00", "13.6.18", 54)):
    ROWS.append(record("invasive_extent_forest", state, 2021, "isfr2021", f"Table {table}, PDF page {page}", "sq km",
                       value, scope=RFA, evidence=IMAGE))
for state, values, table, page in (("Haryana", ("2250", "105", "0"), "13.9.13", 79),
                                   ("Punjab", ("14136", "835", "56"), "13.21.13", 181)):
    for band, count in zip(("10_30cm", "30_60cm", "over_60cm"), values):
        ROWS.append(record(f"stems_forest_dbh_{band}", state, 2021, "isfr2021", f"Table {table}, PDF page {page}",
                           "thousand stems", count, scope=RFA, evidence=IMAGE))
for state, area, value, table, page in (
    ("Delhi", "rural", "29.52", "13.6.14", 53), ("Delhi", "urban", "8.11", "13.6.15", 53),
    ("Gujarat", "rural", "6.34", "13.8.14", 69), ("Haryana", "urban", "6.30", "13.9.15", 79),
    ("Rajasthan", "rural", "10.13", "13.22.14", 190), ("Rajasthan", "urban", "14.89", "13.22.15", 190),
    ("Uttar Pradesh", "urban", "4.12", "13.27.15", 235), ("Chandigarh", "rural", "8.17", "13.31.14", 273),
):
    ROWS.append(record(f"tof_{area}_relative_abundance", state, 2021, "isfr2021", f"Table {table}, PDF page {page}",
                       "percent", value, scope=f"Trees outside forests, {area}", evidence=IMAGE,
                       notes="Share of tree numbers among species outside forests."))
ANNEX21 = "https://fsi.nic.in/isfr-2021/refference-annxure-contribute.pdf"
for metric, value, unit, locator in (
    ("tof_stems_total", "133119", "thousand stems", "Annexure III C, PDF page 18"),
    ("tof_stems_dbh_10_30cm", "129250", "thousand stems", "Annexure III C, PDF page 18"),
    ("tof_stems_dbh_30_60cm", "3549", "thousand stems", "Annexure III C, PDF page 18"),
    ("tof_stems_dbh_over_60cm", "320", "thousand stems", "Annexure III C, PDF page 18"),
    ("tof_growing_stock", "10.94", "million cubic m", "Annexure III D, PDF page 19"),
):
    ROWS.append(record(metric, "All India", 2021, "isfr2021", locator, unit, value, scope="Trees outside forests",
                       evidence=IMAGE, url=ANNEX21,
                       notes="Counts diameter 10 cm and above; ISFR 2023 also counts 5-10 cm."))

# Reference constant: physical upper bound for projections, not a Prosopis measurement
AREAS = (162923, 83743, 78438, 94163, 135192, 3702, 196244, 44212, 55673, 79716, 191791, 38852, 308252, 307713, 22327,
         22429, 21081, 16579, 155707, 50362, 342239, 7096, 130060, 112122, 10486, 240928, 53483, 88752)
AREA_NOTE = "Reference constant used to bound projections; not a Prosopis juliflora measurement."
for state, area in zip(STATES, AREAS):
    ROWS.append(record("reference_geographical_area", state, 2023, "isfr2023_v1", "Table 7.4, PDF page 245", "sq km",
                       str(area), scope="Notified geographical area", notes=AREA_NOTE))
ROWS.append(record("reference_geographical_area", "All India", 2023, "isfr2023_v1", "Table 7.4, PDF page 246", "sq km",
                   "3287469", scope="Notified geographical area", notes=AREA_NOTE))

# Administrative figures, Tamil Nadu
for metric, value in (("forest_dept_infested_area", "14563"), ("forest_dept_removed_area", "4548"),
                      ("forest_dept_remaining_area", "10015")):
    ROWS.append(record(metric, "Tamil Nadu", 2026, "tnfd_page", "Progress table, 'upto June 2026'", "ha", value,
                       scope="Forest Department schemes", period="up to June 2026",
                       notes="Outside the 2015-2025 window; no survey year given."))
ROWS.append(record("water_dept_infested_area", "Tamil Nadu", 2022, "mhc2026", "Quoted order, PDF page 23", "ha",
                   "193030.43", scope="Water Resources Department identified area", period="status report 2022",
                   notes="Value as quoted: 'around 1,93,030.43 hectare'."))
ROWS.append(record("water_dept_removed_area", "Tamil Nadu", 2022, "mhc2026", "Quoted order, PDF page 23", "ha",
                   "3715.43", scope="Water Resources Department identified area",
                   period="2022-04-01 to 2022-10-31"))

# Peer-reviewed measurements, India
COEF = "peer_reviewed_coefficient"
for state, year, value, scope in (("Delhi", 2010, "-32", "Delhi site"), ("Gujarat", 2008, "-54", "Kutch site"),
                                  ("Rajasthan", 2010, "-78", "Jaipur site"),
                                  ("Punjab", 2010, "-63", "Deer Park, Patiala")):
    ROWS.append(record("understory_species_richness_change_vs_open", state, year, "kaur2012",
                       "Results, species richness text", "percent", value, scope=scope, mtype=COEF,
                       period=str(year), notes="Under P. juliflora canopy relative to areas without it."))
ROWS.append(record("understory_species_richness_change_vs_open", "All India", "", "kaur2012",
                   "Results, species richness text", "percent", "-56", scope="Mean of Delhi, Gujarat and Rajasthan sites",
                   mtype=COEF, period="2008-2010", notes="A three-site mean, not a national estimate."))
TN_SCOPE = "50 monodominant stands, six central Tamil Nadu districts"
for metric, value, unc, unit, note in (
    ("aboveground_biomass_stock", "56", "SD 35", "t/ha", ""),
    ("belowground_biomass_stock", "16.2", "SD 10.3", "t/ha", ""),
    ("vegetation_carbon_stock", "32", "SD 20.6", "t C/ha", "Unit printed as tons/ha."),
    ("tree_species_richness_in_stands", "9", "SD 6", "species", "Stand description, not a change attributable to invasion."),
    ("soil_erosion_rate_modelled", "7.52", "SD 2.55", "t/ha/year", "RUSLE model output."),
    ("net_ecosystem_productivity_mature_stands", "-0.34", "SD 0.12", "g C/m2/day", "Negative = carbon source."),
):
    ROWS.append(record(metric, "Tamil Nadu", "", "akilprasath2024", "Abstract and Results", unit, value, unc=unc,
                       scope=TN_SCOPE, mtype=COEF, notes=note))
ROWS.append(record("share_of_tree_biomass", "Delhi", "", "meena2019", "Abstract", "percent", "40",
                   scope="North and central ridge forests", mtype=COEF, evidence="abstract_checked",
                   notes="Printed as approximately 40%."))
ROWS.append(record("sanctuary_area_initial", "Tamil Nadu", 1995, "gupta2024", "Abstract", "sq km", "3",
                   scope="Point Calimere Wildlife Sanctuary", evidence="abstract_checked",
                   period="since 1995", notes="Baseline year precedes the 2015-2025 window."))
ROWS.append(record("sanctuary_area_later", "Tamil Nadu", "", "gupta2024", "Abstract", "sq km", "6",
                   scope="Point Calimere Wildlife Sanctuary", evidence="abstract_checked",
                   period="imagery spans 1995-2018; end year of this value not stated"))

# Peer-reviewed coefficients measured outside India
ETH, KEN = "Afar Region, Ethiopia", "Baringo County, Kenya"


def foreign(metric, country, source_id, locator, unit, scope, **kw):
    kw.setdefault("notes", "Measured outside India; not validated for Indian conditions.")
    ROWS.append(record(metric, "", kw.pop("year", ""), source_id, locator, unit, scope=scope, mtype=COEF,
                       country=country, **kw))


foreign("tree_transpiration", "Ethiopia", "shiferaw2021", "Results, sap flow text and Table 1", "litres/tree/day",
        ETH, value="6.8", unc="+/- 2.9", year=2017, period="2016-11 to 2018-01")
foreign("dense_stand_evapotranspiration", "Ethiopia", "shiferaw2021", "Abstract and Results", "mm/day", ETH,
        value="3.7", unc="+/- 1.6", year=2017, period="2017-01 to 2017-11")
foreign("full_cover_stand_water_use", "Ethiopia", "shiferaw2021", "Discussion text", "mm/year", ETH,
        lo="1241", hi="1350", period="2016-2018")
foreign("water_use_averaged_over_invaded_area", "Ethiopia", "shiferaw2021", "Upscaling results text", "mm/year", ETH,
        value="279", period="2016-2018", notes="Average over 1.18 million ha of mixed cover. Outside India.")
for metric, value, unc, note in (
    ("soil_organic_carbon_0_100cm_high_prosopis_cover", "40.05", "+/- 1.28",
     "Comparators in the same study: degraded grassland 31.52 +/- 3.04; pristine grassland 49.76 +/- 2.28. Outside India."),
    ("soil_organic_carbon_0_100cm_low_prosopis_cover", "36.99", "+/- 2.51",
     "Comparators in the same study: degraded grassland 31.52 +/- 3.04; pristine grassland 49.76 +/- 2.28. Outside India."),
):
    foreign(metric, "Kenya", "mbaabu2020", "Results, total SOC text (Fig. 2A)", "t C/ha", KEN, value=value, unc=unc,
            period="soil sampled 2017-2018", notes=note)

# ------------------------------------------------------------------- GBIF counts and coverage grids
GADM_NAMES = {"NCT of Delhi": "Delhi"}
with open(os.path.join(HERE, "gbif_snapshot.json"), encoding="utf-8") as handle:
    GBIF = json.load(handle)
for year in YEARS:
    entry = GBIF["years"][str(year)]
    counts = {GADM_NAMES.get(n, n): v for n, v in entry["states"].items()}
    unknown = set(counts) - set(STATES) - UNION_TERRITORIES
    assert not unknown, f"unmapped GADM names: {unknown}"
    for state in STATES + sorted(set(counts) - set(STATES)):
        if state in counts:
            gid = counts[state]["gadm_gid"]
            url = ("https://api.gbif.org/v1/occurrence/search?taxonKey=5358460&country=IN"
                   f"&year={year}&gadmGid={gid}")
            ROWS.append(record("gbif_occurrence_records", state, year, "gbif", f"snapshot {GBIF['accessed']}",
                               "records", counts[state]["records"], scope="Statewide, opportunistic records",
                               evidence="database_query", url=url, notes="Not extent or abundance."))
        else:
            ROWS.append(record("gbif_occurrence_records", state, year, "gbif", f"snapshot {GBIF['accessed']}",
                               "records", mtype="not_reported", reason="no_gbif_records", url=entry["query_url"]))

# Tamil Nadu policy 2022: two forest department estimates that disagree; neither is dated by survey year.
for value, who in (("560.00", "estimate for the High Court expert committee (56,000 ha)"),
                   ("199.37", "estimate for the policy drafting committee (19,937 ha)")):
    ROWS.append(record("forest_division_area_estimate", "Tamil Nadu", 2022, "tnpiper2022", "PDF page 17", "sq km",
                       value, scope=f"Forest divisions; {who}", period="Policy document 2022",
                       notes="Converted from hectares. The document calls these broad approximations."))

# One invasive-extent row for every state and year.
EDITION_GAPS = {
    2015: ("isfr2015", "no_species_table_in_state_chapter", "State chapter searched: no species or invasive table."),
    2017: ("isfr2017", "no_species_table_in_state_chapter", "State chapter searched: no species or invasive table."),
    2019: ("isfr2019_v2", "not_in_published_top_five", None),
    2021: ("isfr2021", "not_in_published_top_five", None),
    2023: ("isfr2023_v2", "not_in_published_top_five", None),
}
TOP_FIVE_NOTE = "Table checked; it lists only leading species. This is not evidence of absence."
have = {(r["state"], r["year"]) for r in ROWS if r["metric"] == "invasive_extent_forest"}
for state in STATES:
    for year in YEARS:
        if (state, year) in have:
            continue
        if year in EDITION_GAPS:
            sid, reason, note = EDITION_GAPS[year]
            url = None
            if year == 2019:
                slug = "tamilnadu" if state == "Tamil Nadu" else state.lower().replace(" ", "-")
                url = ISFR19_STATE_URL.format(slug=slug)
            ROWS.append(record("invasive_extent_forest", state, year, sid, "state chapter", "sq km",
                               mtype="not_reported", reason=reason, url=url, scope=RFA, notes=note or TOP_FIVE_NOTE))
        else:
            ROWS.append(record("invasive_extent_forest", state, year, "", "", "sq km", mtype="not_reported",
                               reason="no_isfr_edition_for_year", scope=RFA,
                               notes="ISFR is biennial; no edition dated this year was found on fsi.nic.in."))

# One coverage row per state for each impact theme that has no state-specific value.
THEMES = {
    "water_use_or_evapotranspiration": ("transpiration", "evapotranspiration", "water_use"),
    "groundwater_effect": ("groundwater",),
    "soil_organic_carbon_or_fertility": ("soil_organic_carbon", "soil_fertility"),
    "native_biodiversity_change": ("species_richness_change",),
    "biomass_or_carbon_stock": ("biomass_stock", "carbon_stock"),
}
THEME_NOTES = {
    ("Gujarat", "groundwater_effect"): "Studies exist (tundia2025, tundia2022) but no value could be verified.",
    ("Haryana", "soil_organic_carbon_or_fertility"): "bhojvaid1998 studied Haryana soils; full text not accessed.",
}
for state in STATES:
    metrics = {r["metric"] for r in ROWS if r["state"] == state and r["measurement_type"] != "not_reported"}
    for theme, needles in THEMES.items():
        if not any(n in m for m in metrics for n in needles):
            ROWS.append(record(theme, state, "", "", "", mtype="not_reported", reason="no_value_located",
                               notes=THEME_NOTES.get((state, theme),
                                                     "No verified state-specific value in the sources consulted.")))


def main():
    ordered = sorted(ROWS, key=lambda r: (r["metric"], r["country"], r["state"], str(r["year"]), r["source_id"]))
    for number, row in enumerate(ordered, 1):
        row["record_id"] = f"PJ-{number:05d}"
    with open(os.path.join(HERE, "prosopis_juliflora_data.csv"), "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(ordered)
    catalog = {
        "species": "Prosopis juliflora (Sw.) DC. (synonym Neltuma juliflora)",
        "compiled": ACCESSED,
        "edition_comparability": COMPARABILITY,
        "measurement_types": {
            "observed": "Survey, database or administrative figure as published.",
            "peer_reviewed_coefficient": "Value from a peer-reviewed field, remote-sensing or model study.",
            "not_reported": "No verified value; see not_reported_reason. Never treat as zero.",
        },
        "global_limitations": [
            "No source gives a complete annual state series for 2015-2025; gap years in the processed dataset are "
            "estimates and are tagged as such.",
            "No verified Indian value for P. juliflora water use per hectare or groundwater change.",
            "Year is the report edition or sampling year given by the source; see data_period.",
            "ISFR invasive-extent estimates are not comparable between editions; see edition_comparability.",
        ],
        "legacy_dataset_audit": LEGACY_AUDIT,
        "gbif_datasets": [
            {**d, "source_name": d["title"], "publication_year": GBIF["publication_year"],
             "source_url": f"https://doi.org/{d['doi']}" if d["doi"] else GBIF["source_url"],
             "measurement_type": "observed"}
            for d in GBIF["datasets"]
        ],
        "sources": SOURCES,
    }
    with open(os.path.join(HERE, "sources_catalog.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(catalog, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    kinds = {}
    for row in ordered:
        kinds[row["measurement_type"]] = kinds.get(row["measurement_type"], 0) + 1
    print(f"{len(ordered)} records {kinds}")


COMPARABILITY = (
    "ISFR invasive-extent estimates are not like-for-like between editions. From 2019 to 2021 all 20 estimates checked "
    "(five species each in Andhra Pradesh, Gujarat, Haryana and Rajasthan) fell to 49-57% of the 2019 value, which "
    "points to a change of method or scaling rather than of vegetation. Across 89 non-Prosopis estimates in all 28 "
    "states, 2023 figures are also typically about twice the 2019 figures, with a wide spread. Raw editions must not be "
    "compared directly; the modelled series divides each edition by the typical shift measured on other species "
    "(isfr_invasive_tables.csv), which is an adjustment, not a measurement."
)

LEGACY_AUDIT = {
    "file": "datasets/archive/legacy_22_parameters/data.csv",
    "verdict": "Synthetic or formula-generated. Do not use any record or coefficient.",
    "evidence": [
        "Carbon_Seq_MT, Charcoal_Yield_MT, Bioethanol_2G_KL and Water_Consumed_ML are exactly 0.47, 0.30, 0.24 and "
        "4.15 times Biomass_Yield_MT in all 1,240 rows; Economic_Value_USD is exactly 150 times Charcoal_Yield_MT.",
        "Water_Consumed_ML / Area_Invaded_ha is 81.8-86.8 ML/ha, i.e. about 8,200-8,700 mm per year. The verified "
        "full-cover figure from Ethiopia (shiferaw2021) is 1,241-1,350 mm per year, and the file's own rainfall never "
        "exceeds 900 mm.",
        "Rainfall_mm and Salinity_dSm have quantiles matching uniform distributions, with year-to-year autocorrelation "
        "near zero and nearly identical state means (rainfall 492-511 mm for Rajasthan, Gujarat, Andhra Pradesh and "
        "Tamil Nadu).",
        "Districts are anonymous (D1-D10), there is no source, and the series claims 31 consecutive annual surveys.",
    ],
}

if __name__ == "__main__":
    main()
