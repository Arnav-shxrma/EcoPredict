# EcoPredict: Presentation Script (8 minutes)

## Title

**"Mapping an Invisible Thirst: What EcoPredict Can and Cannot Tell India About Kikar and Its Groundwater"**

## Central message

EcoPredict turns scattered, inconsistent government data about the invasive tree Kikar (*Prosopis juliflora*) into one clear,
free dashboard about area, carbon, water and groundwater risk. It is most valuable when people use it honestly. Its biggest strength is
showing where each number comes from. Its biggest risk is people trusting its projections more than the thin data allows.

**Timing guide:** about 140 words per minute. Each part is about 560 spoken words, or roughly 4 minutes.
Lines in *[brackets]* are stage directions, not spoken.

---

## Part 1: Arnav, Positive Impacts (0:00–4:00)

**[0:00] Opening and motivation**

Good morning, everyone. I'm Arnav, and this is my teammate Arshpreet. Our project is called EcoPredict.

Anyone who's been to Punjab, Haryana or Rajasthan has surely seen a thorny, scruffy tree along the roads and
on empty land. Most people call it *vilayati kikar*. Its scientific name is *Prosopis juliflora*. It came from the Americas and was planted here
for firewood and to hold back the desert. Today it's everywhere.

We picked this topic because it's a real problem that most people walk past every day without noticing.
In 2023, IPBES, the UN-backed science body for biodiversity, reported that invasive species cost the world more than
**423 billion US dollars a year**, and that they were a major factor in **60% of recorded extinctions**. Instead of another ordinary app, we wanted to use
what we're learning in AI and ML on a question that actually matters to India.

**[0:55] The problem we're solving**

The question is simple: how much Kikar is there, and what is it doing to our water? Answering it is hard. The Forest Survey of India publishes figures, but they jump sharply between editions. Between the 2019 and 2021 reports, *every*
invasive species we checked suddenly halved, which tells you the method changed, not the forest. And most states report no Kikar figure at all.

EcoPredict fixes this. It puts every survey on one common scale and covers 28 states plus an All-India view for 2015 to 2025.
It then forecasts up to 2050. And every one of its 1,914 values carries a label saying whether it was measured,
calculated, filled in, or forecast.

**[1:45] Why water makes this urgent**

The reason this matters is water. According to the World Bank, India uses about **230 cubic kilometres of groundwater a year, more
than a quarter of the world's total**. The government's own 2025 groundwater assessment puts India's national extraction at
**60.6%** of what can safely be extracted. But look at the states where Kikar grows. Rajasthan is at **147%**, Punjab at **156%** and
Haryana at **137%**. They already take out more than nature puts back.

Now add a tree that's known for drinking heavily. Using water-use measurements from a peer-reviewed study, EcoPredict estimates
that Kikar in Rajasthan uses about **0.37 billion cubic metres a year**. That's almost **40% of the groundwater Rajasthan has left over
for future use**. Without a tool that puts these datasets side by side, nobody sees that.

**[2:40] What users actually get**

So who benefits? A student, a forest officer or a policymaker can see, in one place, area trends, carbon,
water use and a groundwater "Day Zero" date for each state. That Day Zero for Rajasthan is **2065**, and it's a warning sign,
not a prediction. Every chart explains itself in plain English. There's also a built-in assistant you
can ask, "What if Rajasthan removes 30% of its Kikar?" and it does the arithmetic on the spot.

It's also balanced: it shows the tree stores about **3.2 million tonnes of carbon** in the
seven states we could measure, alongside the harm. Under its canopy in Rajasthan, research recorded **78% fewer native plant species**.
Users see both sides.

**[3:25] Technical and educational value**

Technically, it runs with no paid AI service and no API key, so anyone can run it for free on a laptop. It's checked by 277 automated tests.
And it taught us that a good model starts with being honest about your data.

That brings me to the other side of the story. Arshpreet?

---

## Transition (4:00)

**Arnav:** Every tool that makes numbers easy to read can also make them easy to *misread*. Arshpreet will tell you where EcoPredict can go wrong.

**Arshpreet:** Thanks, Arnav.

---

## Part 2: Arshpreet, Negative Impacts and Limitations (4:00–8:00)

**[4:05] The data is thinner than the charts look**

Arnav showed you a dashboard that covers every state and every year. I want to show you what's underneath it.

Of those 1,914 values, only **4 are direct observations**. That's **0.2%**. About **57% are filled in** using rules we wrote, and about **38% are zeros**.
Those zeros mean "nobody recorded Kikar here," not "there's no Kikar here." A smooth line on a chart looks like solid knowledge, and
that's the first risk: people trusting the picture more than the evidence behind it.

**[4:45] The forecasts don't beat a simple guess**

We tested our forecasting models honestly by hiding later surveys and seeing whether the models could predict them. The best model's error was
**36.9%**. Just assuming "nothing changes" gave **37.3%**. So our machine learning models are basically no better than a guess that nothing
will change. Our project is useful as a *screening* tool, but it should never be treated as a forecast you plan budgets around.

**[5:20] Day Zero can be misused**

The Day Zero date is the most eye-catching number on the site, and it's also the most fragile. Rajasthan's date is 2065.
If we change one adjustment factor between survey editions to a different but reasonable value, it becomes **2041**, or it disappears entirely.
The national date of 2169 only happens if Kikar covers **66% of Rajasthan**, which is ecologically unrealistic. A date sounds
precise, and a screenshot of "Day Zero 2041" shared without context could cause panic or push bad decisions.

**[6:00] Who could be harmed**

And those decisions affect real people. A study reported by Down To Earth, though it's an old one from the 1990s, found that in some
Tamil Nadu villages **over 60% of households got 80% of their fuel** from this one tree. In Gujarat's Banni grasslands, Kikar has taken
over **about half** of the land since 1961. Yet researchers there concluded that **removing it across the whole landscape is not the solution**,
because herders rely on it for income in drought years. If someone uses our water numbers to justify mass clearing, the poorest families
could lose fuel and income first.

**[6:45] Access and accuracy gaps**

There's also an access problem. Our site is in English only, but the 2011 Census found only about **10.6% of Indians** speak English.
The IAMAI 2024 report says **98% of Indian internet users** go online in Indian languages, and **51% of rural Indians** still don't use the
internet actively. The farmers and herders who live with Kikar are the people least able to use our tool.

Finally, our water figure comes from measurements in **Ethiopia**, and we count every drop the tree uses as groundwater, which probably
overstates the harm. On privacy, the site has no logins and collects no personal data, so that risk is low. The real risk is misinformation, not data leaks.

**[7:25] Conclusion**

So where does that leave us? Arnav showed that EcoPredict makes a hidden problem visible. I've shown that the same visibility can mislead
if people ignore the uncertainty. Both are true. That's why we labelled every value instead of hiding the gaps.

What India needs next isn't a smarter model. It's better measurement: a consistent survey, real water studies on Indian soil,
and our tool in Hindi and other Indian languages. EcoPredict can't give you the final answer on Kikar. What it does is show you
exactly how much we really know, and where we still need to look. Thank you.

---

## Statistics, sources and URLs

| # | Statistic used | What it supports | Source | URL |
|---|---|---|---|---|
| 1 | Invasive species cost the world over US$423 billion a year (2019); a major factor in 60% (sole driver in 16%) of recorded extinctions; >37,000 alien species | Invasion is a serious global problem | IPBES Invasive Alien Species Assessment, media release, 4 Sept 2023 | https://www.ipbes.net/IASmediarelease |
| 2 | India uses about 230 km³ of groundwater a year, over a quarter of the global total | Why water use matters for India | World Bank feature, "India Groundwater: a Valuable but Diminishing Resource" (2012) | https://www.worldbank.org/en/news/feature/2012/03/06/india-groundwater-critical-diminishing |
| 3 | National stage of extraction 60.6%; Rajasthan 147.1%, Punjab 156.4%, Haryana 136.8%; India's net availability 186.49 BCM, extractable 407.75 BCM; Rajasthan's net availability 0.93 BCM | States where Kikar grows already overdraw groundwater | CGWB, National Compilation on Dynamic Ground Water Resources of India, 2025 (stored in project dataset) | https://cgwb.gov.in/GWRA/GWRA_2025.pdf |
| 4 | Kikar water use 1,241 mm/yr in full-cover stands (279 mm averaged over invaded land) | Basis of the 0.37 BCM and 40% figures | Shiferaw et al. 2021, *Scientific Reports* 11:2688 | https://doi.org/10.1038/s41598-021-81776-6 |
| 5 | Rajasthan Kikar ≈ 0.367 BCM/yr = 39.5% of net availability; Day Zero 2065; All-India 2169 needing 66% cover; sensitivity 2041 / none | Project outputs | EcoPredict research paper, Results and Sensitivity sections | `docs/EcoPredict_Research_Paper.pdf` |
| 6 | 78% lower native plant richness under the canopy (Rajasthan), 63% Punjab, 54% Gujarat | Biodiversity cost | Kaur et al. 2012, *PLoS ONE* 7(9):e44966 | https://doi.org/10.1371/journal.pone.0044966 |
| 7 | Carbon 32 t C/ha, giving ≈ 3.2 million t C in 7 states | Benefit side | Akil Prasath et al. 2024, *Scientific Reports* | https://doi.org/10.1038/s41598-024-55294-0 |
| 8 | 1,914 values: 4 observed (0.21%), 1,090 filled (56.95%), 726 zero (37.93%) | Data thinness | EcoPredict paper, Materials and Methods | `docs/EcoPredict_Research_Paper.pdf` |
| 9 | Hold-out error: no-change 37.28%, ensemble 36.92% (MAPE) | Forecasts show no meaningful skill | EcoPredict paper, Backtest Evaluation | `docs/EcoPredict_Research_Paper.pdf` |
| 10 | >60% of village households used Prosopis for 80% of their fuel (Bharathidasan University study, Pudukottai area, Tamil Nadu); "single largest source of fire-wood in rural India" | Livelihood dependence (**dated: 1995**, say so if asked) | Down To Earth, "Plant prospects", 31 Dec 1995 | https://www.downtoearth.org.in/coverage/plant-prospects-29183 |
| 11 | Prosopis has taken over about 50% of Banni grasslands since 1961; landscape-wide removal not recommended | Removal has social costs | Mongabay India (Aug 2021), reporting Nerlekar et al. 2021, *Restoration Ecology* | https://india.mongabay.com/2021/08/large-scale-removal-of-bannis-invasive-mad-tree-prosopis-is-not-the-solution-study/ |
| 12 | About 129 million people, roughly 10.6% of the population, speak English (first, second or third language) | English-only site excludes most people | Census of India 2011, Table C-17 (bilingualism and trilingualism); summary on Wikipedia | https://censusindia.gov.in/census.website/data/census-tables and https://en.wikipedia.org/wiki/Multilingualism_in_India |
| 13 | 886 million active internet users in 2024; 98% use Indic languages; 51% of rural population not active users | Digital and language divide | IAMAI–Kantar, *Internet in India 2024* | https://www.iamai.in/sites/default/files/research/Kantar_%20IAMAI%20report_2024_.pdf |

**Before presenting:** open links 2, 12 and 13 once yourselves. They were confirmed through search summaries, not read in full.
Link 10 is from 1995, so always call it "an older study".

---

## Likely faculty questions, with answers

**1. "If only 4 values are observed, isn't the whole dashboard made up?"**
No. All 61 calculated values come directly from published survey figures, and the filled values follow written rules. The point is
that every value is labelled, so you can see which is which. We'd rather show the gaps than hide them behind smooth numbers.

**2. "Your ML models didn't beat a naive guess. Why use them?"**
That result *is* a finding. With only three survey points per state, there's no signal for any model to learn. We kept the models,
but we damp them and report the backtest openly, so nobody mistakes them for real predictive skill. With a consistent yearly survey, the same pipeline could be tested properly.

**3. "Does Day Zero 2065 mean Rajasthan's wells will run dry in 2065?"**
No. It's a screening convention. It marks the year modelled Kikar water use would add up to one year's extractable groundwater beyond
the state's spare margin, if growth carried on unchanged. It also counts all of the tree's water use as groundwater, which overstates it.

**4. "Why trust a water figure measured in Ethiopia?"**
It's the best peer-reviewed stand-level measurement we found, and we couldn't find a comparable Indian study. We show a high case (1,350 mm)
and a low case (279 mm). Under the low case, Rajasthan's date moves to 2097. Getting Indian measurements is our top recommendation.

**5. "What is the 'edition factor' and why does it matter so much?"**
Survey figures for *other* invasive species halved between 2019 and 2021 and then roughly doubled in 2023, which signals a change in
method. We use the median of those ratios (0.503 and 2.173) to put Kikar on one scale. Moving the 2023 factor within its spread
shifts Rajasthan's date from 2041 to none, so we report that openly as the single biggest uncertainty.

**6. "Where is the AI in the chatbot?"**
The assistant is rule-based on purpose: it runs offline, needs no API key, and only answers from our own data, so it can't invent figures.
The AI/ML part is the forecasting ensemble (Holt smoothing, ridge regression and a random forest) and the backtesting.

**7. "What would you do next?"**
Add Hindi and other Indian languages, use satellite images to map Kikar state by state, add water measurements from Indian sites, and re-run the backtest when the next forest survey comes out.
