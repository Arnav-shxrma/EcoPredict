"""Build EcoPredict_Research_Paper.pdf from EcoPredict_Research_Paper.md.

    python docs/build_paper.py

Needs matplotlib and a Chromium browser (Edge or Chrome); equations are typeset by MathJax from a CDN, so the build
needs internet access. Figures are drawn from the live project data, and the reference list is generated from
datasets/verified/sources_catalog.json so that no catalogued source can be left out.

Only the small Markdown subset used by the paper is supported.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

DOCS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(DOCS)
SOURCE = os.path.join(DOCS, "EcoPredict_Research_Paper.md")
OUTPUT = os.path.join(DOCS, "EcoPredict_Research_Paper.pdf")
CATALOG = os.path.join(ROOT, "datasets", "verified", "sources_catalog.json")
MATHJAX = "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-svg.js"
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII"]


# --------------------------------------------------------------------------------------------- figures
def make_figures():
    sys.path.insert(0, os.path.join(ROOT, "backend"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from app import analytics
    from app.data.store import Store
    from app.forecasting.model import extent_forecast

    matplotlib.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
                                "font.size": 8, "axes.linewidth": 0.6, "svg.hashsalt": "ecopredict"})
    store, extent = Store(), "prosopis_invaded_extent_sq_km"
    folder = os.path.join(DOCS, "figures")
    os.makedirs(folder, exist_ok=True)

    def save(figure, name):
        figure.savefig(os.path.join(folder, name), bbox_inches="tight", metadata={"Date": None})
        plt.close(figure)

    figure, axes = plt.subplots(2, 4, figsize=(7.1, 3.2), sharex=True)
    for axis, state in zip(axes.flat, store.measured_states):
        series = store.series(state, extent)
        published = store.classes[state]["published_extent_sq_km"]
        axis.plot(list(series), list(series.values()), color="black", linewidth=1.1, label="Modelled (2019 scale)")
        axis.plot([int(y) for y in published], list(published.values()), "o", mfc="white", mec="black", ms=4,
                  label="Published figure")
        axis.set_title(state, fontsize=8)
        axis.set_ylim(bottom=0)
        axis.set_xticks([2015, 2020, 2025])
        axis.grid(alpha=0.25, linewidth=0.4)
    spare = axes.flat[-1]
    spare.axis("off")
    spare.legend(*axes.flat[0].get_legend_handles_labels(), loc="center", frameon=False)
    for axis in axes[:, 0]:
        axis.set_ylabel("Area (km²)")
    figure.tight_layout()
    save(figure, "fig1_series.svg")

    figure, axes = plt.subplots(2, 1, figsize=(3.45, 3.7), sharex=True)
    styles = {"ensemble": ("-", "black", "Ensemble"), "holt": ("--", "#1f4e79", "Holt"),
              "ridge": ("-.", "#8b0000", "Ridge"), "random_forest": (":", "#2e6b2e", "Random forest")}
    for axis, region in zip(axes, ["Rajasthan", store.national]):
        series = store.series(region, extent)
        axis.plot(list(series), list(series.values()), color="grey", linewidth=1.6, label="2015–2025 series")
        for model, (line, colour, label) in styles.items():
            path = extent_forecast(store, region, model)
            axis.plot([2025, *path], [series[2025], *(p["value"] for p in path.values())], line, color=colour,
                      linewidth=1.1, label=label)
        axis.set_title("Rajasthan" if region == "Rajasthan" else "All-India (seven states)", fontsize=8)
        axis.set_ylabel("Area (km²)")
        axis.grid(alpha=0.25, linewidth=0.4)
    axes[0].legend(fontsize=6.5, frameon=False, ncol=2)
    figure.tight_layout()
    save(figure, "fig2_forecast.svg")

    report = analytics.day_zero_report(store)
    spread = report["all_india"]["uncontrolled_spread"]
    years = [p["year"] for p in spread["trajectory"]]
    ahead = extent_forecast(store, store.national, "ensemble")
    now = store.series(store.national, extent)[2025]
    water = spread["water_coefficient_mm"] / 1e6
    damped = [(now if y <= 2025 else ahead[min(y, 2050)]["value"]) * water for y in years]
    figure, axis = plt.subplots(figsize=(3.45, 2.7))
    axis.plot(years, [p["kikar_draw_bcm"] for p in spread["trajectory"]], "-", color="#8b0000", label="Water draw")
    axis.plot(years, damped, "--", color="grey", label="Draw, damped forecast")
    axis.plot(years, [p["cumulative_excess_bcm"] or float("nan") for p in spread["trajectory"]], "-.", color="#b36b00",
              label="Cumulative excess")
    axis.axhline(spread["r_avail_bcm"], color="#1f4e79", linewidth=1, label="Net availability (186.49)")
    axis.axhline(spread["annual_extractable_gw_bcm"], color="black", linestyle=":", label="Extractable (407.75)")
    axis.set_yscale("log")
    axis.set_ylim(0.3, 900)
    axis.set_xlabel("Year")
    axis.set_ylabel("BCM (per year or cumulative)")
    axis.grid(alpha=0.25, linewidth=0.4)
    axis.legend(fontsize=6.3, frameon=False, loc="upper left", bbox_to_anchor=(0, 0.83))
    figure.tight_layout()
    save(figure, "fig3_national.svg")


# --------------------------------------------------------------------------------------------- references
def reference_entries():
    """{key: HTML} for every catalogued source and every contributing GBIF data set."""
    with open(CATALOG, encoding="utf-8") as handle:
        catalog = json.load(handle)
    link = lambda url: f'<a href="{html.escape(url)}">{html.escape(url)}</a>'
    entries = {}
    for source in catalog["sources"]:
        who = source.get("authors") or source.get("publisher") or {
            "gbif": "Global Biodiversity Information Facility", "tnfd_page": "Tamil Nadu Forest Department",
            "mhc2026": "Madras High Court", "tundia2022": "K. Tundia et al."}.get(source["source_id"], "")
        parts = [f"{html.escape(who)}, " if who else "", f"“{html.escape(source['title'])},” "]
        if source.get("journal"):
            parts.append(f"<i>{html.escape(source['journal'])}</i>, ")
        parts.append(f"{source['publication_year']}. {link(source['url'])}")
        for url in source.get("pdf_urls", []):
            if url != source["url"]:
                parts.append(f"; {link(url)}")
        if source.get("pdf_url_pattern"):
            parts.append(f"; state files {html.escape(source['pdf_url_pattern'])}")
        access = source["access_level"]
        if access.startswith("not accessed"):
            parts.append(" <b>[Listed only; not accessed.]</b>")
        elif access.startswith("abstract") or "abstract read" in access:
            parts.append(" [Abstract only.]")
        entries[source["source_id"]] = "".join(parts)
    for number, data in enumerate(catalog["gbif_datasets"], 1):
        entries[f"gbifset{number}"] = (f"“{html.escape(data['title'])},” GBIF contributing data set. "
                                       f"{link(data['source_url'])}")
    accessed = sorted({s["accessed"] for s in catalog["sources"]})
    return entries, accessed[-1]


# --------------------------------------------------------------------------------------------- markdown
class Paper:
    def __init__(self, text):
        self.entries, self.accessed = reference_entries()
        self.order = []
        header, body = text.split("---\n", 2)[1:]
        self.meta, self.footnotes = {}, []
        for line in header.strip().splitlines():
            key, value = line.split(": ", 1)
            if key == "footnote":
                self.footnotes.append(value)
            else:
                self.meta[key] = value
        self.labels, counters = {}, {"table": 0, "figure": 0}
        for match in re.finditer(r"^(Table:|!\[).*\{#(\w+)", body, re.M):
            kind = "table" if match.group(1) == "Table:" else "figure"
            counters[kind] += 1
            name = (f"Table {ROMAN[counters[kind] - 1]}" if kind == "table" else f"Fig. {counters[kind]}")
            self.labels[("tab" if kind == "table" else "fig", match.group(2))] = name
        self.body = body

    def cite(self, match):
        numbers = []
        for key in re.findall(r"@(\w+)", match.group(0)):
            if key not in self.entries:
                raise SystemExit(f"unknown citation key: {key}")
            if key not in self.order:
                self.order.append(key)
            numbers.append(self.order.index(key) + 1)
        return ", ".join(f"[{n}]" for n in numbers)

    def inline(self, text):
        math = []
        text = re.sub(r"\$[^$]+\$", lambda m: math.append(m.group(0)) or f"\x00{len(math) - 1}\x00", text)
        text = html.escape(text, quote=False)
        text = re.sub(r"\[@[^\]]+\]", self.cite, text)
        text = re.sub(r"\{(tab|fig):(\w+)\}", lambda m: self.labels[(m.group(1), m.group(2))], text)
        text = text.replace("{alg}", "Algorithm 1")
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
        text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
        return re.sub("\x00(\\d+)\x00", lambda m: html.escape(math[int(m.group(1))], quote=False), text)

    def blocks(self, text):
        out, lines, section, subsection, subsub = [], text.strip("\n").split("\n"), 0, 0, 0
        i, caption, references = 0, None, False
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            if line.startswith("## *"):
                out.append("<!--references-->")
                references = line[4:]
                i += 1
            elif line.startswith("## "):
                section, subsection = section + 1, 0
                out.append(f'<h2>{ROMAN[section - 1]}. <span>{self.inline(line[3:])}</span></h2>')
                i += 1
            elif line.startswith("### "):
                subsection, subsub = subsection + 1, 0
                out.append(f"<h3>{chr(64 + subsection)}. {self.inline(line[4:])}</h3>")
                i += 1
            elif line.startswith("#### "):
                subsub += 1
                out.append(f"<h4>{subsub}) {self.inline(line[5:])}:</h4>")
                i += 1
            elif line.startswith("$$"):
                chunk = [line]
                while not chunk[-1].rstrip().endswith("$$") or (len(chunk) == 1 and line.strip() == "$$"):
                    i += 1
                    chunk.append(lines[i])
                math = " ".join(chunk).strip()[2:-2]
                out.append(f'<div class="eq">\\[{html.escape(math, quote=False)}\\]</div>')
                i += 1
            elif line.startswith("```algorithm"):
                chunk = []
                i += 1
                while lines[i] != "```":
                    chunk.append(lines[i])
                    i += 1
                i += 1
                title, first, steps = chunk[0], chunk[1], chunk[2:]
                rows = "".join(f'<li style="padding-left:{(len(s) - len(s.lstrip())) * 0.6}em">{self.inline(s.strip())}</li>'
                               for s in steps)
                out.append(f'<div class="algorithm"><div class="alg-title"><b>Algorithm 1:</b> {self.inline(title)}</div>'
                           f'<div class="alg-in">{self.inline(first)}</div><ol>{rows}</ol></div>')
            elif line.startswith("Table: "):
                caption = re.match(r"Table: (.*?)\s*\{#(\w+)( wide)?\}", line).groups()
                i += 1
            elif line.startswith("|"):
                table = []
                while i < len(lines) and lines[i].startswith("|"):
                    table.append([c.strip() for c in lines[i].strip("|").split("|")])
                    i += 1
                title, label, wide = caption
                head = "".join(f"<th>{self.inline(c)}</th>" for c in table[0])
                body = "".join("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>" for r in table[2:])
                number = self.labels[("tab", label)].split()[1]
                out.append(f'<figure class="table{" wide" if wide else ""}"><figcaption>TABLE {number}<br>'
                           f'<span>{self.inline(title)}</span></figcaption>'
                           f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></figure>")
            elif line.startswith("!["):
                text_, path, label, wide = re.match(r"!\[(.*)\]\((.*?)\)\{#(\w+)( wide)?\}", line).groups()
                out.append(f'<figure class="plot{" wide" if wide else ""}"><img src="{path}" alt="">'
                           f'<figcaption>{self.labels[("fig", label)]}. {self.inline(text_)}</figcaption></figure>')
                i += 1
            elif re.match(r"(\d+\.|-) ", line):
                ordered, items = line[0].isdigit(), []
                while i < len(lines) and re.match(r"(\d+\.|-) ", lines[i]):
                    items.append(f"<li>{self.inline(lines[i].split(' ', 1)[1])}</li>")
                    i += 1
                tag = "ol" if ordered else "ul"
                out.append(f"<{tag}>{''.join(items)}</{tag}>")
            elif line == "{{references}}":
                i += 1
            else:
                out.append(f"<p>{self.inline(line)}</p>")
                i += 1
        return out, references

    def html(self):
        abstract = re.search(r":::abstract\n(.*?)\n:::\n", self.body, re.S)
        front = []
        for paragraph in filter(None, abstract.group(1).split("\n\n")):
            lead = re.match(r"(Abstract|Index Terms): (.*)", paragraph, re.S)
            inner = f"<i>{lead.group(1)}</i>—{self.inline(lead.group(2))}" if lead else self.inline(paragraph)
            front.append(f'<p class="abstract{" terms" if lead and lead.group(1) == "Index Terms" else ""}">{inner}</p>')
        blocks, heading = self.blocks(self.body[abstract.end():])
        # The introduction opens the first page and takes a drop capital.
        first = next(n for n, b in enumerate(blocks) if b.startswith("<p>"))
        blocks[first] = re.sub(r"<p>(\w)(\w*)", r'<p class="intro"><span class="drop">\1</span><span class="caps">\2</span>',
                               blocks[first], count=1)
        split = next(n for n, b in enumerate(blocks) if n > first and b.startswith("<figure"))
        flow = "".join(blocks[split:]).replace("<!--references-->", "")
        for key in self.entries:  # sources never cited in the text are still listed
            if key not in self.order:
                self.order.append(key)
        items = "".join(f'<li><span>[{n}]</span> {self.entries[key]}</li>' for n, key in enumerate(self.order, 1))
        title = self.inline(self.meta["title"])
        return PAGE.format(
            title=title, plain=html.escape(re.sub(r"\*", "", self.meta["title"])),
            authors=html.escape(self.meta["authors"]),
            footnotes="".join(f"<div>{html.escape(f)}</div>" for f in self.footnotes),
            opening="".join(front + blocks[:split]), flow=flow, heading=heading.upper(),
            accessed=self.accessed, references=items, count=len(self.order), mathjax=MATHJAX)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{plain}</title>
<style>
@page {{ size: letter; margin: 0.72in 0.65in 0.65in;
  @top-left {{ content: "PREPRINT"; font: 8pt "Times New Roman", serif; }}
  @top-right {{ content: counter(page); font: 8pt "Times New Roman", serif; }} }}
html, body {{ margin: 0; padding: 0; }}
body {{ width: 7.2in; font: 9.6pt/1.18 "Times New Roman", Times, serif; color: #000; text-align: justify; hyphens: auto; }}
h1 {{ font-weight: normal; font-size: 22pt; line-height: 1.12; text-align: center; margin: 0 0 8pt; hyphens: none; }}
.authors {{ text-align: center; font-size: 11pt; margin-bottom: 14pt; }}
.first {{ height: 9.55in; display: flex; flex-direction: column; break-after: page; overflow: hidden; }}
.cols {{ flex: 1; min-height: 0; display: flex; gap: 0.25in; }}
.col {{ width: 3.475in; display: flex; flex-direction: column; min-height: 0; }}
.fill {{ flex: 1; min-height: 0; overflow: hidden; }}
.fill h2:first-child {{ margin-top: 0; }}
.foot {{ font-size: 7.8pt; line-height: 1.2; padding-top: 5pt; }}
.foot div {{ text-indent: 1em; }}
p {{ margin: 0; text-indent: 1em; orphans: 2; widows: 2; }}
p.abstract {{ font-weight: bold; font-size: 8.8pt; line-height: 1.17; }}
p.terms {{ margin-top: 5pt; }}
p.intro {{ text-indent: 0; }}
.drop {{ float: left; font-size: 28pt; line-height: 0.86; padding-right: 2pt; }}
.caps {{ text-transform: uppercase; }}
h2 {{ font-size: 9.8pt; font-weight: normal; text-align: center; margin: 9pt 0 4pt; break-after: avoid; }}
h2 span {{ font-variant: small-caps; }}
h3 {{ font-size: 9.6pt; font-weight: normal; font-style: italic; text-align: left; margin: 6pt 0 3pt; break-after: avoid; }}
h4 {{ font-size: 9.6pt; font-weight: normal; font-style: italic; margin: 3pt 0 1pt 1em; break-after: avoid; }}
ol, ul {{ margin: 3pt 0; padding-left: 2.2em; }}
ol {{ list-style: none; counter-reset: item; }}
ol > li {{ counter-increment: item; position: relative; }}
ol > li::before {{ content: counter(item) ")"; position: absolute; left: -1.5em; }}
.flow {{ column-count: 2; column-gap: 0.25in; }}
.eq {{ break-inside: avoid; margin: 1pt 0; }}
.eq mjx-container {{ margin: 3pt 0 !important; }}
.eq mjx-container svg {{ max-width: 100%; height: auto; }}
mjx-container svg g, mjx-container svg path, mjx-container svg use {{ stroke: none !important; }}
figure {{ margin: 6pt 0 7pt; break-inside: avoid; }}
figure.wide {{ column-span: all; }}
figure.table figcaption {{ text-align: center; font-size: 8pt; margin-bottom: 4pt; }}
figure.table figcaption span {{ font-variant: small-caps; font-size: 8.6pt; }}
table {{ margin: 0 auto; border-collapse: collapse; font-size: 7.9pt; line-height: 1.15; text-align: left; hyphens: none;
  border-top: 1pt solid #000; border-bottom: 1pt solid #000; }}
th {{ border-bottom: 0.5pt solid #000; padding: 2pt 5pt; text-align: left; }}
td {{ padding: 1pt 5pt; vertical-align: top; }}
figure.plot img {{ width: 100%; display: block; }}
figure.plot figcaption {{ font-size: 8pt; margin-top: 3pt; }}
.algorithm {{ break-inside: avoid; border-top: 1.2pt solid #000; border-bottom: 0.8pt solid #000; margin: 6pt 0; font-size: 8.6pt; text-align: left; hyphens: none; }}
.alg-title {{ border-bottom: 0.5pt solid #000; padding: 2pt 0; }}
.alg-in {{ padding: 2pt 0 0 1.6em; }}
.algorithm ol {{ margin: 1pt 0 3pt; }}
.algorithm ol > li::before {{ content: counter(item); font-size: 7pt; }}
.refs {{ break-before: page; }}
.refs h2 {{ margin-top: 0; }}
.flow table {{ max-width: 100%; }}
.refs p {{ font-size: 7.6pt; text-indent: 0; margin-bottom: 4pt; }}
.refs ol {{ column-count: 2; column-gap: 0.25in; padding: 0; margin: 0; font-size: 7.35pt; line-height: 1.16; text-align: left; hyphens: none; }}
.refs li {{ break-inside: avoid; padding-left: 2.4em; text-indent: -2.4em; margin-bottom: 1.6pt; overflow-wrap: anywhere; }}
.refs li::before {{ content: none; }}
.refs li span {{ display: inline-block; width: 2.4em; text-indent: 0; }}
a {{ color: #000; text-decoration: none; }}
</style>
<script>
window.MathJax = {{ tex: {{ inlineMath: [["$", "$"]] }}, svg: {{ fontCache: "local" }}, startup: {{ typeset: true,
  pageReady: () => MathJax.startup.defaultPageReady().then(paginate) }} }};
// Fill the two columns of page one exactly; whatever does not fit moves to the next column or to page two.
function spill(box, target) {{
  const moved = [];
  while (box.scrollHeight > box.clientHeight + 1 && box.lastElementChild) {{
    const last = box.lastElementChild;
    const bottom = box.getBoundingClientRect().bottom - 2;
    // Anything that cannot keep at least one line here moves whole; only a straddling paragraph is split.
    if (last.tagName !== "P" || last.getBoundingClientRect().top > bottom - 16) {{ moved.unshift(last); last.remove(); continue; }}
    const rest = last.cloneNode(false);
    rest.classList.remove("intro"); rest.style.textIndent = "0";
    while (last.getBoundingClientRect().bottom > bottom + 0.5 && last.lastChild) {{
      const node = last.lastChild;
      if (node.nodeType === 3) {{
        const words = node.textContent.split(/(?<=\\s)/);
        if (words.length > 1) {{ rest.prepend(words.pop()); node.textContent = words.join(""); continue; }}
      }}
      rest.prepend(node);
    }}
    if (!last.textContent.trim()) {{ rest.classList.toggle("intro", last.classList.contains("intro")); rest.style.textIndent = ""; last.remove(); }}
    else last.style.textAlignLast = "justify";
    if (rest.textContent.trim()) moved.unshift(rest);
    break;
  }}
  // A heading must not be stranded at the foot of a column.
  while (box.lastElementChild && /^H[234]$/.test(box.lastElementChild.tagName)) {{ moved.unshift(box.lastElementChild); box.lastElementChild.remove(); }}
  target.prepend(...moved);
}}
function paginate() {{
  const [left, right] = document.querySelectorAll(".fill");
  spill(left, right);
  spill(right, document.querySelector(".flow"));
  const wide = [...document.querySelectorAll(".eq")].filter(eq => {{
    const box = eq.querySelector("mjx-container");
    return box && (box.scrollWidth > eq.clientWidth + 1 || parseFloat(getComputedStyle(box).minWidth) > eq.clientWidth + 1);
  }}).map(eq => eq.querySelector("mjx-container").textContent.slice(0, 20) || eq.innerHTML.match(/data-latex|\(\d+\)/));
  document.body.dataset.wideEquations = String(wide.length);
  document.body.dataset.wideIndex = [...document.querySelectorAll(".eq")].map((eq, n) => {{
    const box = eq.querySelector("mjx-container");
    return box && (box.scrollWidth > eq.clientWidth + 1 || parseFloat(getComputedStyle(box).minWidth) > eq.clientWidth + 1) ? n + 1 : "";
  }}).filter(Boolean).join(",");
}}
</script>
<script src="{mathjax}"></script>
</head><body>
<section class="first"><h1>{title}</h1><div class="authors">{authors}</div>
<div class="cols"><div class="col"><div class="fill">{opening}</div><div class="foot">{footnotes}</div></div>
<div class="col"><div class="fill"></div></div></div></section>
<div class="flow">{flow}</div>
<section class="refs"><h2><span>{heading}</span></h2>
<p>All {count} sources and data sets recorded in the project catalogue (accessed {accessed}). Entries marked “listed only” contributed no values.</p>
<ol>{references}</ol></section>
</body></html>
"""


def find_browser():
    candidates = [shutil.which(name) for name in ("msedge", "google-chrome", "chromium", "chrome")]
    candidates += [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                   r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                   r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    raise SystemExit("No Edge or Chrome browser found.")


def wait_for_file(path, seconds=180):
    """The browser launcher can return before the PDF is written, so wait until the file stops growing."""
    size = -1
    for _ in range(seconds):
        time.sleep(1)
        if os.path.exists(path):
            current = os.path.getsize(path)
            if current > 0 and current == size:
                return
            size = current
    raise SystemExit(f"The browser did not write {path}")


def main(keep_html=None):
    make_figures()
    with open(SOURCE, encoding="utf-8") as handle:
        page = Paper(handle.read()).html()
    html_path = os.path.join(DOCS, "_paper_build.html")
    with open(html_path, "w", encoding="utf-8") as handle:
        handle.write(page)
    if os.path.exists(OUTPUT):
        os.remove(OUTPUT)
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            subprocess.run([find_browser(), "--headless=new", "--disable-gpu", f"--user-data-dir={profile}",
                            "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
                            "--virtual-time-budget=60000", f"--print-to-pdf={OUTPUT}",
                            "file:///" + html_path.replace("\\", "/")], check=True, timeout=180,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            wait_for_file(OUTPUT)
    finally:
        if keep_html:
            shutil.copy(html_path, keep_html)
        os.remove(html_path)
    print("wrote", OUTPUT)


if __name__ == "__main__":
    main(*sys.argv[1:2])
