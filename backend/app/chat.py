"""EcoPredict Assistant: deterministic, data-grounded questions and answers.

No language model and no outside service. A question is matched to a topic with plain rules, the regions and amounts
it names are extracted, and the answer is assembled from the same store, growth, forecast and Day Zero code that
serves the dashboard. Anything it cannot match gets an honest "I don't know" with questions it can answer.
"""
import difflib
import re

from app import analytics
from app.data.build_datasets import derived_values
from app.forecasting import day_zero
from app.forecasting.backtest import backtest
from app.forecasting.model import extent_forecast, parameter_result

EXTENT = "prosopis_invaded_extent_sq_km"
BIOMASS = "prosopis_aboveground_biomass_tonnes"
CARBON = "prosopis_carbon_stock_tonnes_c"
WATER = "prosopis_water_consumption_bcm_yr"
RICHNESS = "native_species_richness_loss_pct"

# Two-letter codes are matched only in capitals, so that ordinary words such as "up" are not read as states.
CODES = {"AP": "Andhra Pradesh", "GJ": "Gujarat", "HR": "Haryana", "PB": "Punjab", "RJ": "Rajasthan",
         "TN": "Tamil Nadu", "UP": "Uttar Pradesh", "MP": "Madhya Pradesh", "WB": "West Bengal"}
ALIASES = {"orissa": "Odisha", "tamilnadu": "Tamil Nadu", "uttaranchal": "Uttarakhand", "bengal": "West Bengal"}
NATIONAL_WORDS = r"\b(all[\s-]?india|india'?s?|national|nationally|nation|country|countrywide|whole country)\b"
NOT_COVERED = ("delhi", "chandigarh", "puducherry", "pondicherry", "jammu", "kashmir", "ladakh", "andaman",
               "nicobar", "lakshadweep", "daman", "diu", "dadra")
STARTERS = ["What is All-India Day Zero?", "Explain the scale & units", "How does the Project Simulator work?",
            "Compare Rajasthan vs Gujarat"]
TOPIC_WORDS = {
    "forecast": r"forecast|2050|2030|2040|future|predict|projection",
    "growth": r"grow|spread|rate|expand|shrink|increas|decreas",
    "biomass": r"biomass|wood|plant matter|fuelwood",
    "carbon": r"carbon",
    "richness": r"species|richness|biodiversity|native|plant kinds",
    "groundwater": r"ground\s?water|extraction|aquifer|spare water|water stress|gwra|cgwb",
    "water": r"water",
    "extent": r"area|extent|how much|invad|cover|strength|sq\.? ?km",
}


def _num(value, digits=1):
    """Readable number: thousands separators, more decimals only for small values."""
    if value is None:
        return "not available"
    if value == 0:
        return "0"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    if abs(value) >= 10:
        return f"{value:,.{digits}f}"
    if abs(value) >= 1:
        return f"{value:.2f}"
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _amount(value, unit):
    return f"{_num(value)}{unit}" if unit == "%" else f"{_num(value)} {unit}"


class ChatEngine:
    def __init__(self, store):
        self.store = store
        self._lookup = {s.lower(): s for s in store.states} | ALIASES

    # ------------------------------------------------------------------ understanding the question
    def regions(self, message: str) -> list:
        """Regions named in the question, in the order they appear. Tolerates small spelling mistakes."""
        text = message.lower()
        found = {}
        for name, region in sorted(self._lookup.items(), key=lambda kv: -len(kv[0])):
            for match in re.finditer(rf"\b{re.escape(name)}\b", text):
                if not any(start <= match.start() < end for start, end, _ in found.values()):
                    found.setdefault(region, (match.start(), match.end(), region))
        for code, region in CODES.items():
            match = re.search(rf"\b{code}\b", message)
            if match:
                found.setdefault(region, (match.start(), match.end(), region))
        words = [(m.start(), m.end(), m.group()) for m in re.finditer(r"[a-z]+", text)]
        pairs = [(a[0], b[1], f"{a[2]} {b[2]}") for a, b in zip(words, words[1:])]
        for start, end, phrase in pairs + words:
            if len(phrase) < 5 or any(s < end and start < e for s, e, _ in found.values()):
                continue
            close = difflib.get_close_matches(phrase, self._lookup, n=1, cutoff=0.84)
            if close:
                found.setdefault(self._lookup[close[0]], (start, end, self._lookup[close[0]]))
        national = re.search(NATIONAL_WORDS, text)
        if national:
            found.setdefault(self.store.national, (national.start(), national.end(), self.store.national))
        return [region for _, _, region in sorted(found.values())]

    @staticmethod
    def percentage(text: str):
        match = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent)", text)
        if match:
            return float(match.group(1))
        for pattern, value in ((r"\b(all|completely|entirely|eradicat\w*|eliminat\w*|total removal)\b", 100.0),
                               (r"\bhalf|\bhalve", 50.0), (r"\bquarter\b", 25.0)):
            if re.search(pattern, text):
                return value
        return None

    def topic(self, text: str, regions: list) -> str:
        has = lambda pattern: re.search(pattern, text) is not None
        named = [r for r in regions if r != self.store.national]
        change = has(r"what.?if|reduc|\bcut|remov|clear|eradicat|eliminat|control|slow|halve|\bhalf\b|"
                     r"(increas|grows?) by|expand\w* by")
        if has(r"simulator") and self.percentage(text) is None:
            return "project_simulator"
        if change and (self.percentage(text) is not None or has(r"what.?if")):
            return "what_if"
        if has(r"simulator|intervention|what.?if|scenario"):
            return "project_simulator"
        if has(r"compare|\bvs\.?\b|versus|difference between") or (len(regions) >= 2 and not has(r"which")):
            return "compare"
        if has(r"day\s?-?zero|run\s?(s|ning)? out|water crisis|dry up"):
            if has(r"calculat|how (is|do|does|was)|method|formula|assum|work") or (
                    not regions and has(r"what (is|does)|explain|mean|define")):
                return "day_zero_method"
            return "state_day_zero" if named else "national_day_zero"
        if has(r"\bscale\b|\bunits?\b|\bbcm\b|billion cubic|sq\.? ?km|square k|stage of extraction|extractable|"
               r"net availability|spare (ground)?water|log(arithmic)? scale|hectare") and (
                not regions or has(r"what (is|does|do)|mean|explain|define")):
            return "scale_units"
        if has(r"source|cite|citation|reference|where .*(data|from)|which report|based on"):
            return "sources"
        if has(r"limitation|accura|reliab|trust|confiden|uncertain|how good|back.?test|real data|fake|caveat"):
            return "limitations"
        if has(r"kikar|prosopis|juliflora|mesquite|neltuma") and has(
                r"what('s| is| are)|tell me about|explain|why|harm|bad|good|invasive") and not regions \
                and not has(r"area|extent|how much|water|carbon|biomass|forecast|growth|species"):
            return "kikar_info"
        if has(r"which state|which are|top|highest|largest|most|worst|biggest|rank|lowest|least"):
            return "ranking"
        if any(has(pattern) for pattern in TOPIC_WORDS.values()):
            return "state_data"
        if regions:
            return "state_summary"
        if has(r"\b(hi|hello|hey|help|thanks|thank you)\b|what can you|who are you|how many states"):
            return "help"
        return "unknown"

    # ------------------------------------------------------------------ entry point
    def answer(self, message: str, context_state: str = None) -> dict:
        message = (message or "").strip()
        context = self.store.region(context_state) if context_state else None
        if not message:
            return self._reply("Type a question about Kikar in India, or pick one of the suggestions.",
                               "empty_input", [], STARTERS)
        text = message.lower()
        regions = self.regions(message)
        outside = [name for name in NOT_COVERED if re.search(rf"\b{name}\b", text)]
        if outside and not regions:
            return self._reply(
                f"{outside[0].title()} is not covered. EcoPredict holds the 28 states and an All-India roll-up; union "
                "territories are not included.", "out_of_scope_region", [], STARTERS)
        if not regions and context and re.search(r"\b(here|this state|my state|selected state|it)\b", text):
            regions = [context]
        topic = self.topic(text, regions)
        return getattr(self, f"_{topic}")(text, regions, context)

    def _reply(self, answer, topic, entities, followups):
        return {"answer": answer, "matched_topic": topic, "referenced_entities": list(dict.fromkeys(entities)),
                "suggested_followups": list(followups)[:4]}

    # ------------------------------------------------------------------ shared facts
    def _day_zero(self, region):
        report = analytics.day_zero_report(self.store)
        if region == self.store.national:
            return report["all_india"]
        return next(record for record in report["states"] if record["state"] == region)

    def _area_note(self, region):
        data_class = self.store.data_class(region)
        if region == self.store.national:
            return (f"All-India adds only the {len(self.store.measured_states)} states with a published Kikar area; it "
                    "is not a full national total.")
        if data_class == "measured":
            years = ", ".join(map(str, self.store.survey_years(region)))
            return (f"Official forest survey figures exist for {years}; other years are filled in and survey editions "
                    "are adjusted to one scale.")
        if data_class == "estimate":
            limit = self.store.classes[region]["reporting_limit"]["limit"]
            return (f"No mapped Kikar area is published for {region}. The figure is a stand-in: half the forest survey's "
                    f"reporting limit, anywhere from 0 to {_num(limit)} sq km.")
        return (f"No Kikar is recorded in {region} (no public sightings and not in the forest survey tables). That is "
                "absence of records, not proof of absence.")

    def _value(self, region, parameter, year):
        return parameter_result(self.store, region, parameter, year, "ensemble")

    def _day_zero_line(self, region):
        record = self._day_zero(region)
        status = record["day_zero_status"]
        if region == self.store.national:
            spread = record["uncontrolled_spread"]
            if spread["day_zero_year"]:
                return (f"All-India uncontrolled-spread Day Zero: {spread['day_zero_year']} "
                        f"({spread['years_to_day_zero']} years after {spread['base_year']}); on the net national trend "
                        "there is no date.")
            return "All-India has no Day Zero date, even in the uncontrolled-spread scenario."
        if status == "projected":
            return (f"Day Zero: {record['day_zero_year']} ({record['years_to_day_zero']} years after "
                    f"{record['base_year']}), only if Kikar keeps compounding at its recent rate.")
        return {
            "not_projected_non_increasing_kikar": "No Day Zero date: its Kikar area is not growing.",
            "beyond_200_year_horizon": "No Day Zero within 200 years.",
            "no_depletion_zero_kikar": "No Day Zero: no Kikar is recorded, so it draws no water.",
            "not_assessed_estimate_only": "No Day Zero date is calculated because its Kikar area is not mapped.",
        }.get(status, "No Day Zero date: the data are insufficient.")

    # ------------------------------------------------------------------ topics
    def _empty_input(self, text, regions, context):
        return self.answer("")

    def _help(self, text, regions, context):
        return self._reply(
            "I answer from the EcoPredict data only. Ask me about any of the 28 states or All-India (Kikar area, 2050 "
            "forecast, growth, biomass, carbon, native species loss, groundwater, Day Zero), compare states, run a "
            "what-if such as \"What if Rajasthan reduces Kikar by 30%?\", or ask about units, method, sources and "
            "limits.", "help", [], STARTERS)

    def _unknown(self, text, regions, context):
        return self._reply(
            "I couldn't match that to anything in the EcoPredict data, so I won't guess. I can answer questions about "
            "Kikar (Prosopis juliflora) in India: state figures, forecasts, Day Zero, units, what-if scenarios, "
            "sources and limits.", "unknown", [], STARTERS)

    def _out_of_scope_region(self, text, regions, context):
        return self._unknown(text, regions, context)

    def _kikar_info(self, text, regions, context):
        c = self.store.metadata["coefficients"]
        loss = ", ".join(f"{study['value']:g}% fewer native plant kinds under it in {state}"
                         for state, study in c["native_species_richness_loss_pct"].items())
        return self._reply(
            "Kikar here means Prosopis juliflora (also named Neltuma juliflora), a thorny invasive tree from the "
            "Americas that spreads through India's dry lands.\n"
            f"Benefits: about {_num(c['aboveground_biomass_t_per_ha']['value'])} tonnes of plant matter and "
            f"{_num(c['carbon_stock_t_c_per_ha']['value'])} tonnes of carbon per hectare of dense stand (Tamil Nadu "
            "study).\n"
            f"Costs: {loss} (Kaur et al. 2012), and heavy water use of {_num(c['water_use_mm_per_year']['low'])} mm "
            "a year on full stands (measured in Ethiopia, not India).",
            "kikar_info", ["Prosopis juliflora"],
            ["Which state has the most Kikar?", "How is Day Zero calculated?", "What are the sources?"])

    def _scale_units(self, text, regions, context):
        meta = self.store.metadata
        parts = [
            "Area: sq km = square kilometre = 100 hectares. Kikar area covers recorded forest land only, on the scale of "
            "the 2019 forest survey.",
            "Water: BCM = billion cubic metres (1 BCM = 1 cubic kilometre = 1,000 billion litres). 1 mm of water use "
            "over 1 sq km = 1,000 cubic metres.",
            "Annual extractable groundwater: what can sustainably be pumped in a year. Extraction: what is pumped now.",
            "Stage of extraction = extraction / extractable x 100. CGWB classes: up to 70% safe, 70-90% semi-critical, "
            "90-100% critical, above 100% over-exploited.",
            "Spare groundwater (net availability for future use): what remains for new demand after current and "
            "reserved uses, as published by CGWB 2025.",
            "Biomass is in tonnes and carbon in tonnes of carbon; native species loss is a percentage.",
            "Some charts use a squeezed (logarithmic) scale: each step up is ten times bigger.",
        ]
        national = self.store.cgwb[self.store.national]
        parts.append(f"Example, All-India 2025: {_num(national['annual_extractable_gw_bcm'], 2)} BCM extractable, "
                     f"{_num(national['current_annual_extraction_bcm'], 2)} BCM extracted, stage "
                     f"{national['stage_of_extraction_pct']:.2f}%, spare "
                     f"{_num(national['net_gw_availability_future_bcm'], 2)} BCM.")
        assert meta["national_region"] == self.store.national
        return self._reply("\n".join(parts), "scale_units", ["CGWB 2025"],
                           ["How is Day Zero calculated?", "What is All-India Day Zero?", "What are the limitations?"])

    def _day_zero_method(self, text, regions, context):
        lines = [
            "Day Zero is a screening calculation, not a date when taps run dry.",
            "1. Kikar water use (BCM/yr) = area (sq km) x 1,241 mm x 1,000 / 1,000,000,000.",
            "2. A growing area compounds at its 2015-2025 yearly rate, capped at the state's land area.",
            "3. Each year, water use above the spare groundwater (CGWB 2025) is added to a running total.",
            "4. Day Zero is the first year that total reaches one full year of extractable groundwater.",
            "Shrinking areas and unmapped states get no date. All-India has an extra uncontrolled-spread scenario: "
            "growing states keep compounding while the others stay at their 2025 area.",
        ]
        entities = []
        for region in regions:
            lines.append(f"{region}: {self._day_zero_line(region)}")
            entities.append(region)
        return self._reply("\n".join(lines), "day_zero_method", entities,
                           ["What is All-India Day Zero?", "What is the Day Zero for Rajasthan?",
                            "What if Rajasthan reduces Kikar by 30%?"])

    def _national_day_zero(self, text, regions, context):
        record = self._day_zero(self.store.national)
        spread = record["uncontrolled_spread"]
        lines = []
        if spread["day_zero_year"]:
            lines.append(f"All-India uncontrolled-spread Day Zero: {spread['day_zero_year']}, "
                         f"{spread['years_to_day_zero']} years after {spread['base_year']}.")
        else:
            lines.append("All-India has no Day Zero date in the uncontrolled-spread scenario.")
        lines.append(f"Kikar uses {_num(spread['kikar_draw_bcm'], 3)} BCM of water a year now, "
                     f"{spread['share_of_spare_used_pct']:.2f}% of India's {spread['r_avail_bcm']:.2f} BCM spare "
                     "groundwater (CGWB 2025).")
        for state in spread["expanding_states"]:
            if state["extent_at_day_zero_sq_km"]:
                lines.append(
                    f"The date needs {state['state']}'s Kikar to grow {state['cagr_pct']:.2f}% every year, from "
                    f"{_num(state['extent_now_sq_km'])} to {_num(state['extent_at_day_zero_sq_km'])} sq km "
                    f"({state['share_of_state_area_at_day_zero_pct']:.0f}% of the state's land). That is an extreme "
                    "assumption, so read it as a warning about unchecked spread, not a forecast.")
        if spread["year_draw_exceeds_buffer"]:
            lines.append(f"Yearly use would first pass the spare groundwater around {spread['year_draw_exceeds_buffer']}.")
        years = [c["day_zero_year"] for c in spread["sensitivity"] if c["day_zero_year"]]
        undated = len(spread["sensitivity"]) - len(years)
        if years:
            lines.append(f"Changing water use or the survey adjustment moves it between {min(years)} and {max(years)}; "
                         f"{undated} case(s) give no date.")
        lines.append("Compared with that: on the net national trend there is no date (total area is not growing), and "
                     "on the damped 2050 forecast there is none within 200 years.")
        return self._reply("\n".join(lines), "national_day_zero", [self.store.national, "CGWB 2025"],
                           ["How is Day Zero calculated?", "What is the Day Zero for Rajasthan?",
                            "What if India removes half its Kikar?"])

    def _state_day_zero(self, text, regions, context):
        named = [r for r in regions if r != self.store.national] or [context or self.store.national]
        region = named[0]
        if region == self.store.national:
            return self._national_day_zero(text, regions, context)
        record = self._day_zero(region)
        lines = [f"{region}. {self._day_zero_line(region)}",
                 f"Kikar uses {_num(record['kikar_draw_bcm'], 4)} BCM a year; spare groundwater is "
                 f"{_num(record['r_avail_bcm'], 2)} BCM (CGWB 2025)."]
        if record["day_zero_status"] == "projected":
            exceeds = record["years_until_kikar_exceeds_net_buffer"]
            if exceeds is not None:
                lines.append(f"Yearly use passes the spare water around {record['base_year'] + exceeds}.")
            for case in record["sensitivity"]:
                when = case["day_zero_year"] or "no date"
                lines.append(f"  - {case['case']}: {when}")
        lines.append(self._area_note(region))
        return self._reply("\n".join(lines), "state_day_zero", [region, "CGWB 2025"],
                           [f"What if {region} reduces Kikar by 30%?", "How is Day Zero calculated?",
                            f"Tell me about {region}", "What is All-India Day Zero?"])

    def _summary_lines(self, region):
        area = self._value(region, EXTENT, 2025)["value"]
        later = extent_forecast(self.store, region, "ensemble")[2050]["value"]
        growth = self.store.growth(region)
        water = self.store.cgwb[region]
        trend = (f"{growth['cagr_pct']:+.2f}% a year (2015-2025)" if growth["cagr_pct"] is not None
                 else "no trend available")
        return [
            f"Kikar area 2025: {_num(area)} sq km; 2050 forecast: {_num(later)} sq km; change: {trend}.",
            f"Plant matter: {_num(self._value(region, BIOMASS, 2025)['value'])} tonnes; carbon stored: "
            f"{_num(self._value(region, CARBON, 2025)['value'])} tonnes.",
            f"Kikar water use: {_num(self._value(region, WATER, 2025)['value'], 3)} BCM a year; native plant kinds "
            f"lost under it: {_num(self._value(region, RICHNESS, 2025)['value'])}%.",
            f"Groundwater (CGWB 2025): {_num(water['current_annual_extraction_bcm'], 2)} of "
            f"{_num(water['annual_extractable_gw_bcm'], 2)} BCM extracted (stage "
            f"{water['stage_of_extraction_pct']:.2f}%), spare {_num(water['net_gw_availability_future_bcm'], 2)} BCM.",
            self._day_zero_line(region),
        ]

    def _state_summary(self, text, regions, context):
        region = regions[0] if regions else context or self.store.national
        lines = [f"{region}:", *self._summary_lines(region), self._area_note(region)]
        return self._reply("\n".join(lines), "state_summary", [region],
                           [f"What is the 2050 forecast for {region}?", f"What if {region} reduces Kikar by 30%?",
                            "Compare Rajasthan vs Gujarat", "What are the sources?"])

    def _state_data(self, text, regions, context):
        region = regions[0] if regions else context or self.store.national
        asked = [name for name, pattern in TOPIC_WORDS.items() if re.search(pattern, text)]
        if "groundwater" in asked or "water" in asked:
            asked = [a for a in asked if a not in ("extent", "growth")]
        if "forecast" in asked:
            asked = [a for a in asked if a != "growth"]
        year_match = re.search(r"\b(20[1-4]\d|2050)\b", text)
        year = int(year_match.group(1)) if year_match and int(year_match.group(1)) >= 2015 else None
        lines, entities = [], [region]
        subjects = {"biomass": BIOMASS, "carbon": CARBON, "richness": RICHNESS, "water": WATER, "extent": EXTENT}
        if "groundwater" in asked:
            water = self.store.cgwb[region]
            lines.append(f"{region} groundwater (CGWB 2025): extractable "
                         f"{_num(water['annual_extractable_gw_bcm'], 2)} BCM, extraction "
                         f"{_num(water['current_annual_extraction_bcm'], 2)} BCM, stage "
                         f"{water['stage_of_extraction_pct']:.2f}%, spare for future use "
                         f"{_num(water['net_gw_availability_future_bcm'], 2)} BCM.")
            lines.append(f"Kikar uses {_num(self._value(region, WATER, 2025)['value'])} BCM a year of this.")
            entities.append("CGWB 2025")
            asked = [a for a in asked if a != "water"]
        if "forecast" in asked:
            target = year if year and year > 2025 else 2050
            targets = [subjects[a] for a in asked if a in subjects] or [EXTENT]
            for parameter in targets:
                item, now = self._value(region, parameter, target), self._value(region, parameter, 2025)
                lines.append(f"{region} - {item['plain_name']}: {_num(now['value'])} in 2025, forecast "
                             f"{_amount(item['value'], item['unit'])} in {target}"
                             + (f" (likely range {_num(item['value_low'])} to {_num(item['value_high'])})."
                                if item["value_low"] is not None else "."))
                entities.append(parameter)
        else:
            if "growth" in asked:
                growth = self.store.growth(region)
                lines.append(f"{region} Kikar area changed {growth['cagr_pct']:+.2f}% a year from 2015 to 2025."
                             if growth["cagr_pct"] is not None else
                             f"There is no growth rate for {region}: no measured trend exists.")
            for name in asked:
                if name not in subjects:
                    continue
                item = self._value(region, subjects[name], year or 2025)
                lines.append(f"{region} - {item['plain_name']} in {year or 2025}: "
                             f"{_amount(item['value'], item['unit'])}.")
                if name == "richness" and item["value"]:
                    lines.append("This is a fixed study figure (Kaur et al. 2012) for ground under Kikar canopy.")
                entities.append(subjects[name])
        if not lines:
            return self._state_summary(text, regions, context)
        lines.append(self._area_note(region))
        return self._reply("\n".join(lines), "state_data", entities,
                           [f"Tell me about {region}", f"What is the Day Zero for {region}?",
                            f"What if {region} reduces Kikar by 30%?", "What does sq km / BCM mean?"])

    def _compare(self, text, regions, context):
        picked = list(dict.fromkeys(regions))
        if len(picked) == 1 and context and context != picked[0]:
            picked.append(context)
        if len(picked) == 1:
            picked.append(self.store.national if picked[0] != self.store.national else "Rajasthan")
        if not picked:
            return self._reply("Name two states to compare, for example \"Compare Rajasthan vs Gujarat\".",
                               "compare", [], ["Compare Rajasthan vs Gujarat", "Which state has the most Kikar?"])
        picked = picked[:4]
        lines = [f"Comparing {' vs '.join(picked)}:"]
        for region in picked:
            lines += ["", f"{region}", *[f"  {line}" for line in self._summary_lines(region)],
                      f"  {self._area_note(region)}"]
        return self._reply("\n".join(lines), "compare", picked,
                           [f"What is the Day Zero for {picked[0]}?", f"What if {picked[0]} reduces Kikar by 30%?",
                            "Which state has the most Kikar?"])

    def _ranking(self, text, regions, context):
        store = self.store
        if re.search(r"stage|over.?exploit|ground\s?water|water stress", text) and "kikar" not in text:
            label, unit, value = "stage of groundwater extraction (CGWB 2025)", "%", \
                lambda s: store.cgwb[s]["stage_of_extraction_pct"]
        elif re.search(r"water", text):
            label, unit, value = "Kikar water use in 2025", "BCM a year", \
                lambda s: self._value(s, WATER, 2025)["value"]
        elif re.search(r"grow|spread|increas|fast", text):
            label, unit, value = "Kikar growth, 2015-2025", "% a year", lambda s: store.growth(s)["cagr_pct"]
        elif re.search(r"day\s?-?zero|risk", text):
            return self._national_day_zero(text, regions, context)
        elif re.search(r"carbon", text):
            label, unit, value = "carbon stored in Kikar, 2025", "tonnes", \
                lambda s: self._value(s, CARBON, 2025)["value"]
        else:
            label, unit, value = "Kikar area in 2025", "sq km", lambda s: self._value(s, EXTENT, 2025)["value"]
        rows = [(s, value(s)) for s in store.states if value(s) is not None]
        lowest = re.search(r"lowest|least|smallest", text) is not None
        rows.sort(key=lambda r: r[1], reverse=not lowest)
        top = rows[:5]
        lines = [f"{'Lowest' if lowest else 'Top'} {len(top)} states by {label}:"]
        if "growth" in label:
            growing = [s for s, number in rows if number > 0]
            lines.append(f"Only {', '.join(growing)} shows growth; negative numbers mean shrinking."
                         if growing else "No state shows growth.")
        for position, (state, number) in enumerate(top, 1):
            note = " (stand-in, area not mapped)" if store.data_class(state) == "estimate" and "stage" not in label \
                else ""
            lines.append(f"{position}. {state}: {_num(number, 2)} {unit}{note}")
        return self._reply("\n".join(lines), "ranking", [s for s, _ in top],
                           [f"Tell me about {top[0][0]}", "What is All-India Day Zero?", "Explain the scale & units"])

    def _project_simulator(self, text, regions, context):
        example = self._scenario("Rajasthan", 30.0, 0.0)
        return self._reply(
            "The dashboard's Project Simulator menu (solar park, afforestation, watershed and so on) is switched off: "
            "no verified study says how those projects change Kikar, so EcoPredict does not invent effects.\n"
            "What you can simulate here is Kikar control, by asking me:\n"
            "  - removing part of the area: water use, plant matter and carbon fall in the same proportion, and a Day "
            "Zero date moves later;\n"
            "  - slowing the growth rate: today's amounts stay the same but a Day Zero date moves later;\n"
            "  - native species loss per patch does not change, but less land is affected.\n"
            "These are simple arithmetic scenarios that assume cleared Kikar does not come back.\n\n"
            f"Example - {example}", "project_simulator", ["Rajasthan"],
            ["What if Rajasthan reduces Kikar by 30%?", "What if Rajasthan slows growth by 50%?",
             "What if India removes half its Kikar?"])

    def _scenario(self, region, area_cut, growth_cut):
        """Text for removing area_cut % of the area and/or growth_cut % of the growth rate. Negative = increase."""
        store = self.store
        national = region == store.national
        coefficients = store.metadata["coefficients"]
        specs = store.metadata["parameters"]
        area = store.growth(region)["end_extent_sq_km"]
        after = area * (1 - area_cut / 100.0)
        change = []
        if area_cut:
            change.append(f"{'removes' if area_cut > 0 else 'adds'} {abs(area_cut):g}% of its Kikar area")
        if growth_cut:
            change.append(f"{'slows' if growth_cut > 0 else 'speeds up'} growth by {abs(growth_cut):g}%")
        lines = [f"{region} {' and '.join(change)} (2025 starting point):"]
        if area == 0:
            return f"{region} has no recorded Kikar, so there is nothing to change."
        for label, parameter, digits in (("Water use", WATER, 4), ("Plant matter", BIOMASS, 0), ("Carbon stored", CARBON, 0)):
            before_value = derived_values(area, specs[parameter], coefficients)[0]
            after_value = derived_values(after, specs[parameter], coefficients)[0]
            lines.append(f"  - {label}: {_num(before_value, digits)} -> {_num(after_value, digits)} "
                         f"{specs[parameter]['unit']}")
        lines.append(f"  - Area: {_num(area)} -> {_num(after)} sq km")
        loss = self._value(region, RICHNESS, 2025)["value"]
        lines.append(f"  - Native plant kinds under remaining Kikar: still about {_num(loss)}% fewer, on "
                     f"{'less' if area_cut > 0 else 'more' if area_cut < 0 else 'the same'} land")
        lines.append(f"  - Day Zero: {self._scenario_day_zero(region, after, area_cut, growth_cut)}")
        if store.data_class(region) == "estimate":
            lines.append(f"  Note: {self._area_note(region)}")
        if national:
            lines.append(f"  Note: {self._area_note(region)}")
        return "\n".join(lines)

    def _scenario_day_zero(self, region, after, area_cut, growth_cut):
        store = self.store
        water = store.metadata["coefficients"]["water_use_mm_per_year"]["low"]
        if store.data_class(region) == "estimate":
            return "not calculated, because the area is not mapped"
        factor = 1 - growth_cut / 100.0
        keep = 1 - area_cut / 100.0

        def adjusted(growth):
            rate = growth["cagr_pct"]
            return {**growth, "end_extent_sq_km": growth["end_extent_sq_km"] * keep,
                    "cagr_pct": rate * factor if rate > 0 else rate}

        if region == store.national:
            cgwb = store.cgwb[region]
            parts = [{"state": s, **{k: adjusted(store.growth(s))[k] for k in ("cagr_pct",)},
                      "extent_sq_km": adjusted(store.growth(s))["end_extent_sq_km"],
                      "area_limit_sq_km": store.area_limit(s)} for s in store.measured_states]
            base = self._day_zero(region)["uncontrolled_spread"]
            before = base["day_zero_year"]
            if after <= 0:
                later = None
            else:
                run = day_zero.uncontrolled_spread(parts, cgwb["net_gw_availability_future_bcm"],
                                                   cgwb["annual_extractable_gw_bcm"], water)
                later = None if run["years_to_day_zero"] is None else base["base_year"] + run["years_to_day_zero"]
            scope = "uncontrolled-spread date "
        else:
            before = self._day_zero(region)["day_zero_year"]
            if after <= 0:
                later = None
            else:
                later = day_zero.assess(adjusted(store.growth(region)), store.cgwb[region], water,
                                        store.area_limit(region))["day_zero_year"]
            scope = ""
        if before is None and later is None:
            return f"{scope}no date before or after the change"
        if later is None:
            return f"{scope}{before} -> no date within 200 years"
        if before is None:
            return f"{scope}no date -> {later}"
        shift = later - before
        moved = "unchanged" if shift == 0 else f"{abs(shift)} years {'later' if shift > 0 else 'earlier'}"
        return f"{scope}{before} -> {later} ({moved})"

    def _what_if(self, text, regions, context):
        region = regions[0] if regions else context
        amount = self.percentage(text)
        followups = ["What if Rajasthan reduces Kikar by 30%?", "What if Rajasthan slows growth by 50%?",
                     "How does the Project Simulator work?"]
        if region is None or amount is None:
            missing = "a state (or India)" if region is None else "an amount, such as 30% or half"
            return self._reply(f"Tell me {missing} to run the numbers, for example \"What if Rajasthan reduces Kikar "
                               "by 30%?\"", "what_if", [region] if region else [], followups)
        increase = re.search(r"increas|expand|more kikar|grows? by|faster|speed", text) is not None \
            and re.search(r"reduc|\bcut|remov|clear|slow|halve", text) is None
        growth_only = re.search(r"growth|spread|rate|slow|faster|speed", text) is not None
        if not increase and amount > 100:
            return self._reply("You can't remove or slow more than 100%. Try a number from 0 to 100.", "what_if",
                               [region], followups)
        if amount > 500:
            return self._reply("That change is too large to be meaningful. Try 500% or less.", "what_if", [region],
                               followups)
        signed = -amount if increase else amount
        area_cut, growth_cut = (0.0, signed) if growth_only else (signed, 0.0)
        answer = self._scenario(region, area_cut, growth_cut)
        answer += ("\nScreening arithmetic only: it assumes removed Kikar does not regrow and that the study figures "
                   "apply.")
        return self._reply(answer, "what_if", [region],
                           [f"What if {region} removes all Kikar?", f"What if {region} slows growth by 50%?",
                            f"What is the Day Zero for {region}?", "How is Day Zero calculated?"])

    def _sources(self, text, regions, context):
        by_id = {s["source_id"]: s for s in self.store.sources}
        wanted = [("isfr2019_v2", "Kikar area"), ("isfr2021", "Kikar area"), ("isfr2023_v2", "Kikar area"),
                  ("mungi2025", "national trend 2006-2022"), ("gwra2025", "groundwater, Day Zero"),
                  ("gbif", "sighting records"), ("akilprasath2024", "biomass, carbon, soil loss"),
                  ("kaur2012", "native species loss"), ("shiferaw2021", "water use")]
        lines = ["Main sources:"]
        for source_id, use in wanted:
            source = by_id[source_id]
            lines.append(f"  - {source['title']} ({source['publication_year']}) - {use}: {source['url']}")
        lines.append("Open \"View Verified Sources & Citations\" on the dashboard for the full list and limits.")
        for region in regions:
            lines.append(f"{region}: {self._area_note(region)}")
        return self._reply("\n".join(lines), "sources", [by_id[i]["source_id"] for i, _ in wanted],
                           ["What are the limitations?", "How is Day Zero calculated?", "Explain the scale & units"])

    def _limitations(self, text, regions, context):
        provenance = analytics.overall_provenance(self.store)
        counts, total = provenance["counts"], provenance["total_values"]
        report = backtest(self.store, self.store.national)
        holdout = report["survey_holdout"]
        classes = provenance["data_classes"]
        lines = [
            f"Only {counts['observed']} of {total:,} modelled 2015-2025 values are directly observed; "
            f"{counts['interpolated_from_verified']:,} are filled in and {counts['verified_ecological_zero']:,} are "
            "zeros from absent records.",
            f"{len(classes['measured'])} states have published areas, {len(classes['estimate'])} have only a stand-in "
            f"value and {len(classes['zero'])} have no records.",
            "Forest survey editions used different methods, so they are adjusted to one scale; Day Zero depends "
            "strongly on that adjustment.",
            f"Back-test against later surveys ({holdout['n_points']} points): ensemble average miss "
            f"{holdout['mape_pct']['ensemble']}%, versus {holdout['mape_pct']['naive']}% for assuming no change - "
            "no real forecasting skill.",
            "Water use per area was measured in Ethiopia, and all water use is treated as groundwater.",
            "Area covers recorded forest land only, so Kikar on farms and wasteland is missing.",
        ]
        for region in regions:
            lines.append(f"{region}: {self._area_note(region)}")
        return self._reply("\n".join(lines), "limitations", regions,
                           ["What are the sources?", "How is Day Zero calculated?", "What is All-India Day Zero?"])
