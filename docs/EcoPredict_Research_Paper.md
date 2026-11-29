---
title: EcoPredict: A Provenance-Tracked Screening Framework for *Prosopis juliflora* Impact and Groundwater Risk in India
authors: Arnav Sharma and Arshpreet Kaur
footnote: A. Sharma and A. Kaur are second-year students (third semester), Department of Computer Science and Engineering (AI/ML), Chitkara University, Punjab, India.
footnote: Submitted to Mr. Ramkumar Ramcharan Ketti.
footnote: Preprint; not peer reviewed.
---

:::abstract
Abstract: *Prosopis juliflora* (Kikar) is an invasive tree of India's dry lands that supplies wood and stores carbon while reducing native plant diversity and consuming water. Evidence on where it grows is thin and the available forest surveys are not directly comparable. This paper presents EcoPredict, a screening framework and web application covering 28 Indian states and an All-India roll-up for 2015–2025, with projections to 2050. It combines India State of Forest Report (ISFR) invasive-species tables, a national invasive-plant occupancy data set, public occurrence records, the 2025 national groundwater assessment, and peer-reviewed conversion coefficients. Each value carries a provenance tag. Across other invasive species, ISFR 2021 figures run at 0.503 times and ISFR 2023 figures at 2.173 times the 2019 figures; EcoPredict divides each Kikar figure by its edition factor. Only seven states have a published area. Of 1,914 modelled values, four (0.21%) are direct observations.

For 2025 the seven measured states hold about 1,007 km² of Kikar on the 2019 survey scale, using an estimated 1.25 billion m³ of water a year if stand-level water use measured in Ethiopia applies. Under compound growth, only Rajasthan receives a state groundwater "Day Zero" (2065). An All-India scenario in which Rajasthan keeps spreading gives 2169, but requires Kikar to cover 66% of that state; the date ranges from 2085 to none under other assumptions. In pooled hold-out tests against later surveys the forecasting models did not meaningfully outperform assuming no change.

These values are screening projections, not field-validated predictions. The main outcome is a transparent account of what the available data can and cannot support.

Index Terms: invasive species, *Prosopis juliflora*, groundwater, data provenance, survey reconciliation, time-series forecasting, decision support, India
:::

## Introduction

Invasive alien plants alter native vegetation and the services that land provides. *Prosopis juliflora*, called Kikar or *vilayati kikar* in north India (synonym *Neltuma juliflora*), is a thorny tree of American origin that is now widespread in India's dry regions. It is used for fuelwood and charcoal and holds a measurable stock of biomass and carbon [@akilprasath2024]. It is also associated with lower native plant richness beneath its canopy [@kaur2012], and stand-level measurements outside India show high water use [@shiferaw2021]. Land managers therefore face a species with both benefits and costs.

The difficulty is evidence. The Forest Survey of India (FSI) publishes only the leading invasive species of each state, the figures change sharply between report editions, and most states report no Kikar area at all [@isfr2019_v2; @isfr2023_v2]. A tool that hides these gaps would present invented precision. A tool that refuses to compute anything would give managers nothing to examine.

This paper takes a middle course. EcoPredict reconciles the published figures onto one scale, fills the remaining years and states by stated rules, labels every value with how it was obtained, and then applies simple, auditable arithmetic to growth, impacts, forecasts and groundwater risk. The main contributions are:

1. A reconciliation procedure that estimates the shift between forest-survey editions from invasive species other than Kikar.
2. A complete 28-state, 2015–2025 matrix in which every modelled value carries a provenance tag.
3. Explicit equations for impact conversion, damped forecasting and a groundwater Day Zero screening metric, with an All-India uncontrolled-spread scenario.
4. A back-test and sensitivity analysis that report the weakness of the results alongside the results themselves.

## Related Work

### Ecological, Carbon and Water Effects

Kaur et al. compared understory communities under *P. juliflora* with open ground in India and elsewhere, reporting lower native species richness under the canopy; the Indian sites in Gujarat, Punjab and Rajasthan are used here [@kaur2012]. Akil Prasath et al. measured biomass, carbon stock and modelled soil loss in 50 monodominant stands in central Tamil Nadu [@akilprasath2024]. Meena et al. report the share of tree biomass held by the species in two Delhi ridge forests [@meena2019]. In Kenya, Mbaabu et al. found that restoring degraded grassland, but not invasion by *P. juliflora*, avoided trade-offs between carbon storage and other ecosystem services [@mbaabu2020]. Shiferaw et al. quantified the water use of *P. juliflora* in the Afar Region of Ethiopia [@shiferaw2021]. For India, a satellite study of groundwater under the species in Gujarat reports no depletion rate or water volume in its conference abstract [@tundia2022], and a later journal article was not accessible to us [@tundia2025].

### Distribution Evidence in India

FSI state chapters give the estimated extent of leading invasive species inside recorded forest area [@isfr2019_v2; @isfr2021; @isfr2023_v2]. National work on invasion drivers pools several high-concern plants [@mungi2023], and its authors later released grid-cell detections by species for five survey cycles [@mungi2025]. A sanctuary-scale study documents expansion at Point Calimere, Tamil Nadu [@gupta2024]. A Tamil Nadu policy document, a forest department page and a court order give administrative area figures that differ in scope and date [@tnpiper2022; @tnfd_page; @mhc2026]. Other potentially useful studies of soil effects and of mapping in Kachchh, and a multi-site impact study, were recorded but not accessed [@bhojvaid1998; @kumar2021; @pasha2014; @pasha2022; @majumdar2025].

### Positioning

EcoPredict does not propose a new ecological relationship or forecasting algorithm. It joins published figures and standard methods in one traceable pipeline. {tab:related} places it against the evidence it draws on.

## Materials and Methods

### Data Sources and Evidential Status

{tab:sources} lists the inputs. ISFR 2015 and 2017 chapters were searched as page images and yielded no state figure for Kikar [@isfr2015; @isfr2017]. ISFR 2023 Volume I supplies national agroforestry stem counts [@isfr2023_v1]. A handbook on invasive species held no state area table [@icfre2020]. Groundwater history for 2017–2024 comes from a central-bank handbook that republishes the national assessment [@rbi_hsis_t107]; the 2025 values used for Day Zero come from the original compilation [@gwra2025]. Sighting records come from the Global Biodiversity Information Facility (GBIF) [@gbif].

The 2006 occupancy cycle (41.9% of cells) is far above all later cycles and is excluded. The cycles used give 22.1% (2010), 26.5% (2014), 21.7% (2018) and 22.7% (2022). The file has no coordinates or state names, so it informs only a national trend. {tab:status} states the evidential status of each type of output.

Table: Position of EcoPredict relative to its evidence. {#related wide}
| Work | Geography | What it provides | Role here |
|---|---|---|---|
| ISFR 2019, 2021, 2023 [@isfr2019_v2; @isfr2021; @isfr2023_v2] | Indian states | Leading invasive species by extent | Area anchors and edition factors |
| Jhala et al. data set [@mungi2025] | India, 25 km² cells | Detections, 2006–2022 | National temporal shape |
| Akil Prasath et al. [@akilprasath2024] | Tamil Nadu | Biomass, carbon, soil loss per hectare | Impact coefficients |
| Kaur et al. [@kaur2012] | Three Indian states and elsewhere | Understory richness difference | Richness coefficient |
| Shiferaw et al. [@shiferaw2021] | Ethiopia | Water use of stands | Water coefficient |
| CGWB 2025 [@gwra2025] | Indian states | Groundwater resource and use | Day Zero buffer |
| EcoPredict (this paper) | 28 states and All-India | Provenance-tracked screening | Integration and testing |

Table: Data sources and the variables taken from them. {#sources wide}
| Source | Coverage used | Variables |
|---|---|---|
| ISFR state chapters [@isfr2019_v2; @isfr2021; @isfr2023_v2] | 2019 and 2023, 28 states; 2021, four states | Invaded extent of leading invasive species (km²) |
| National occupancy data set [@mungi2025] | 21,703 grid cells; 2010, 2014, 2018, 2022 cycles | Share of cells with *P. juliflora* |
| GBIF [@gbif] | 2015–2025 | Occurrence records by state (presence evidence only) |
| CGWB compilation 2025 [@gwra2025] | 28 states and national total | Extractable resource, extraction, net availability, stage |
| Peer-reviewed studies [@akilprasath2024; @kaur2012; @shiferaw2021] | Site level | Per-area and percentage coefficients |

Table: Evidential status of inputs and outputs. {#status wide}
| Item | Status |
|---|---|
| Published areas, groundwater figures, occurrence counts | Reported by the cited source and copied without change |
| Edition-adjusted areas | Calculated from published figures using Eqs. (1) and (2) |
| Years between and beyond surveys; unmapped states | Filled by Eqs. (3)–(6); not observations |
| Biomass, carbon, soil loss, water use | Area multiplied by coefficients measured elsewhere |
| Forecasts, Day Zero, sensitivity cases | Model outputs under stated assumptions |

The matrix has 29 regions, 11 years and six modelled measures, giving 1,914 values: 4 observed (0.21%), 61 calculated from published figures (3.19%), 33 study coefficients (1.72%), 1,090 filled (56.95%) and 726 recorded as zero (37.93%). Three further measures (occurrence counts, trees outside forests and agroforestry stems) are context only and keep their gaps.

### Survey Reconciliation

From 2019 to 2021 every invasive-species figure checked fell to roughly half, which indicates a change of method or scaling rather than of vegetation. Let $x_{s,k,e}$ be the extent of species $k$ in state $s$ in edition $e$, and $P_e$ the set of state–species pairs, excluding *P. juliflora*, that appear in both edition $e$ and 2019. The edition factor is

$$ f_e = \operatorname{median}_{(s,k)\in P_e} \frac{x_{s,k,e}}{x_{s,k,2019}}, \qquad f_{2019}=1 . \tag{1} $$

This gives $f_{2021}=0.503$ (16 pairs; interquartile range 0.490–0.523) and $f_{2023}=2.173$ (89 pairs; 1.213–3.603). The 2023 factor is much less certain. Each published Kikar area $x_{s,e}$ becomes an anchor on the 2019 scale:

$$ a_{s,e} = \frac{x_{s,e}}{f_e} . \tag{2} $$

Between neighbouring anchors in years $y_0<t<y_1$ the area is linear:

$$ A_s(t) = a_{s,y_0} + \left(a_{s,y_1}-a_{s,y_0}\right)\frac{t-y_0}{y_1-y_0} . \tag{3} $$

Outside the anchored range the nearest anchor year $y^{*}$ is scaled by the national occupancy index $I(t)$:

$$ A_s(t) = a_{s,y^{*}}\,\frac{I(t)}{I(y^{*})} , \tag{4} $$

where $I(t)$ is the share of surveyed cells with the species, interpolated linearly between cycles and held at the 2022 value afterwards.

#### States without a published area

Each state table lists only leading species, so the extent $\ell_{s,e}$ of the last listed species is an upper limit for any unlisted one. The tightest limit on the common scale is

$$ L_s = \min_e \frac{\ell_{s,e}}{f_e} . \tag{5} $$

States with documented presence but no area (the *half-limit rule*) and states with no record (the *ecological-zero rule*) are filled as

$$ A_s(t) = \begin{cases} L_s/2, & \text{presence documented}, \\ 0, & \text{no record}. \end{cases} \tag{6} $$

Both fills carry the range $[0, L_s]$. Ten states fall in the first group: eight with GBIF records, and Bihar and Jharkhand, whose presence rests on literature reports that we did not verify in the original documents. Eleven states have no GBIF record and never list the species; their zero denotes absent records, not demonstrated absence. The All-India area sums only the set $M$ of seven measured states:

$$ A_{\mathrm{IN}}(t) = \sum_{s\in M} A_s(t). \tag{7} $$

### Growth Rates

For a measured series from year $y_0=2015$ to $y_1=2025$, the compound annual growth rate and the mean absolute change are

$$ \begin{aligned} g &= \left(\frac{A(y_1)}{A(y_0)}\right)^{1/(y_1-y_0)} - 1, \\ \Delta &= \frac{A(y_1)-A(y_0)}{y_1-y_0}. \end{aligned} \tag{8} $$

No rate is reported for unmapped or zero states. A positive rate implies a doubling time

$$ T_2 = \frac{\ln 2}{\ln(1+g)} . \tag{9} $$

### Impact Conversions

With area $A$ in km² (100 ha per km²), above-ground biomass $B$ (t), vegetation carbon $C$ (t C) and modelled soil loss $S$ (t/yr) are

$$ B = 100\,A\,\beta, \qquad \beta = 56\ \mathrm{t/ha}\ (\mathrm{SD}\ 35), \tag{10} $$

$$ C = 100\,A\,\kappa, \qquad \kappa = 32\ \mathrm{t\,C/ha}\ (\mathrm{SD}\ 20.6), \tag{11} $$

$$ S = 100\,A\,\sigma, \qquad \sigma = 7.52\ \mathrm{t/ha/yr}. \tag{12} $$

All three coefficients come from [@akilprasath2024]. The source found soil loss under Kikar *lower* than in the comparison forest, so $S$ is shown as background and not as a harm. Annual water use $W$, in billion cubic metres (BCM), for a water depth $w$ in mm/yr is

$$ W = \frac{A\,w\cdot 1000}{10^{9}} , \tag{13} $$

since 1 mm over 1 km² equals 1,000 m³. The headline value is $w=1241$ (full-cover stands), with 1350 as a high case and 279 as the average over mixed-density invaded land [@shiferaw2021]. Native understory richness loss $\lambda_s$ is a time-invariant percentage that applies beneath the canopy and is not multiplied by area [@kaur2012]:

$$ \lambda_s = \begin{cases} 54,\,63,\,78 & \text{study states}, \\ 56 & \text{other presence}, \\ 0 & \text{no record}. \end{cases} \tag{14} $$

Here the study states are Gujarat (54), Punjab (63) and Rajasthan (78), and 56 is a stand-in taken from the study's overall figure.

### Forecasting Models

Each measured state's 11-value series $y_t$ is projected to 2050. Unmapped and zero series are held constant.

#### Damped Holt smoothing

With level $l_t$, trend $b_t$, $\alpha=0.65$, $\beta^{*}=0.25$ and damping $\phi=0.96$,

$$ \begin{aligned} l_t &= \alpha y_t + (1-\alpha)(l_{t-1}+\phi b_{t-1}), \\ b_t &= \beta^{*}(l_t-l_{t-1}) + (1-\beta^{*})\,\phi\, b_{t-1}, \\ m_H(h) &= l_T + \Big(\sum_{j=1}^{h}\phi^{j}\Big) b_T . \end{aligned} \tag{15} $$

#### Linear ridge regression

With $u_t=t-2015$ and penalty $\lambda_R=18$ on the slope only,

$$ (\hat\theta_0,\hat\theta_1)=\arg\min \sum_t \left(y_t-\theta_0-\theta_1 u_t\right)^2 + \lambda_R\,\theta_1^2 . \tag{16} $$

Equivalently $\hat\theta_1 = \sum (u_t-\bar u)(y_t-\bar y) \big/ \big(\sum (u_t-\bar u)^2+\lambda_R\big)$; for 11 years the ordinary slope is shrunk by $110/128=0.86$. A quadratic term was rejected because it ran away over 25 years.

#### Random forest on lag features

The features for position $t$ use earlier values only:

$$ \mathbf{z}_t = \big(t,\; y_{t-1},\; \bar d_t\big), \tag{17} $$

where $\bar d_t$ is the mean first difference over the last five values before $t$.

A forest $F$ of 80 trees (maximum depth 4, fixed seed) is trained for $t\ge 2$ and applied recursively, blended with the observed recent slope $\bar d_0$:

$$ \hat y_t = 0.35\,F(\mathbf{z}_t) + 0.65\,\big(\hat y_{t-1}+\bar d_0\big). \tag{18} $$

#### Trend damping and ensemble

To bound long extrapolation, each model path $m_k(h)$ is re-anchored at the last value $y_T$ and its yearly changes are reduced by 10% per year ($\delta=0.9$):

$$ \hat y_k(T+h) = y_T + \sum_{j=1}^{h} \delta^{j}\,\big[m_k(j)-m_k(j-1)\big], \tag{19} $$

where $m_k(0)$ is the fitted (Holt, ridge) or last (forest) value. A constant yearly change therefore accumulates to at most $\sum_{j=1}^{25}0.9^{j}\approx 8.35$ years' worth by 2050. The ensemble is

$$ \hat y_{\mathrm{ens}} = 0.45\,\hat y_{H} + 0.40\,\hat y_{R} + 0.15\,\hat y_{F}. \tag{20} $$

Values are clipped to between zero and the state's land area. The displayed range is a heuristic, not a calibrated interval:

$$ \hat y \pm 1.96\,\sigma_r \sqrt{1 + h/n + 0.08h}, \tag{21} $$

where $n=11$ and $\sigma_r$ is the in-sample residual standard deviation, floored at $0.015\,|y_T|$. National forecasts are sums of the seven state forecasts. Accuracy is scored by the mean absolute percentage error,

$$ \mathrm{MAPE} = \frac{100}{N}\sum_{i=1}^{N}\frac{|\hat y_i-y_i|}{y_i}. \tag{22} $$

### Groundwater Day Zero

Day Zero is a screening convention, not a date when water physically runs out. From base year 2025, area grows at the 2015–2025 rate $r=g>0$, capped at land area $A^{\max}_s$, for $t=0,\ldots,200$:

$$ E_s(t) = \min\!\big(E_s(0)\,(1+r_s)^t,\; A^{\max}_s\big). \tag{23} $$

Water draw follows Eq. (13), $D_s(t) = E_s(t)\,w \cdot 1000/10^{9}$. The buffer $R$ is the published net groundwater availability for future use [@gwra2025]; if a source omits it, the code falls back to extractable resource minus extraction, floored at zero. Annual and cumulative excess are

$$ \begin{aligned} x_s(t) &= \max\big(0,\; D_s(t)-R_s\big), \\ \Phi_s(t) &= \sum_{\tau=0}^{t} x_s(\tau). \end{aligned} \tag{24} $$

Two times are reported, where $X_s$ is one year of extractable groundwater:

$$ t^{\mathrm{exc}}_s = \min\{t : D_s(t)\ge R_s\}, \tag{25} $$

$$ \begin{aligned} t^{*}_s &= \min\{t : \Phi_s(t) \ge X_s,\ \Phi_s(t)>0\}, \\ \text{Day Zero} &= 2025 + t^{*}_s . \end{aligned} \tag{26} $$

Ignoring the area cap, the first crossing has the closed form

$$ t^{\mathrm{exc}}_s = \left\lceil \frac{\ln\!\big(R_s\cdot 10^{6} / (w\,E_s(0))\big)}{\ln(1+r_s)} \right\rceil . \tag{27} $$

States with non-increasing area receive no date.

#### All-India uncontrolled spread

The summed series of the measured states declines slightly, so a national trend yields no date. A second scenario asks what happens if nothing restrains the states that are growing, while shrinking states are not allowed to shrink further. With $r_s^{+}=\max(r_s,0)$:

$$ \begin{aligned} E_{\mathrm{IN}}(t) = \sum_{s\in M} \min\!\big( & E_s(0)\,(1+r_s^{+})^t, \\ & A^{\max}_s\big), \end{aligned} \tag{28} $$

$$ \begin{aligned} \Phi_{\mathrm{IN}}(t) &= \sum_{\tau=0}^{t}\max\!\Big(0,\ \frac{E_{\mathrm{IN}}(\tau)\,w}{10^{6}} - R_{\mathrm{IN}}\Big) \\ &\ge X_{\mathrm{IN}} . \end{aligned} \tag{29} $$

The first $t$ satisfying Eq. (29) gives the national date, where $R_{\mathrm{IN}}=186.49$ BCM is India's net availability and $X_{\mathrm{IN}}=407.75$ BCM its annual extractable resource [@gwra2025]. A slower comparison case replaces compound growth with the damped ensemble forecast to 2050, held constant afterwards.

### Algorithm and Implementation

{alg} summarises the pipeline. It is implemented in Python (FastAPI, NumPy, scikit-learn and statsmodels) with a single-page dashboard and a rule-based question-answering endpoint that uses no external language model.

```algorithm
EcoPredict screening pipeline
Input: survey tables, occupancy cycles, records, coefficients, groundwater figures
compute edition factors $f_e$ from non-Kikar species (Eq. 1)
for each state $s$ do
  if $s$ has a published area then build $A_s(t)$ by Eqs. (2)–(4)
  else if presence is documented then $A_s(t) \leftarrow L_s/2$
  else $A_s(t) \leftarrow 0$
  convert $A_s(t)$ to impacts (Eqs. 10–14) and tag provenance
  if $s$ is measured then forecast to 2050 (Eqs. 15–21)
  if $s$ is measured and $g_s>0$ then find $t^{*}_s$ (Eqs. 23–26)
sum measured states (Eq. 7) and evaluate the national scenario (Eqs. 28–29)
return areas, impacts, forecasts, Day Zero, tags and sensitivity cases
```

## Results

These results are evaluations of the rules above, not new field observations.

### Reconciled Area and Growth

{tab:area} and {fig:series} show the measured states. Only Rajasthan grows (4.72% a year, doubling time about 15 years). Punjab, Tamil Nadu and Uttar Pradesh have one anchor each, so their decline of 1.05% a year is inherited entirely from the national occupancy index. Haryana's fall results mainly from dividing its 2023 figure by 2.173.

Among the unmapped states, the half-limit values range from 3.0 km² (Jharkhand) to 159.5 km² (Chhattisgarh). The latter rests on one occurrence record and a high reporting limit and is probably far too large. None of the ten enters the national sum.

### Impacts in 2025

{tab:impact} applies Eqs. (10), (11), (13) and (14). Biomass, carbon and water are proportional to area, so their ranking duplicates the area ranking.

### Forecasts to 2050

{tab:forecast} and {fig:forecast} give the damped forecasts. The national total changes by less than 9% under every model. The decline in Haryana is a consequence of the adjusted series and should not be read as expected clearance.

Table: Published and modelled Kikar area (km²) in measured states. {#area wide}
| State | ISFR 2019 | ISFR 2021 | ISFR 2023 | Modelled 2015 | Modelled 2025 | Growth (%/yr) |
|---|---|---|---|---|---|---|
| Andhra Pradesh | 94 | 46 | – | 108.2 | 92.5 | −1.55 |
| Gujarat | 290 | 143 | – | 333.8 | 287.7 | −1.48 |
| Haryana | 54 | 29 | 61.30 | 62.2 | 28.2 | −7.60 |
| Punjab | – | – | 43.09 | 22.0 | 19.8 | −1.05 |
| Rajasthan | 162 | 83 | 642.73 | 186.5 | 295.8 | +4.72 |
| Tamil Nadu | – | – | 166.42 | 85.1 | 76.6 | −1.05 |
| Uttar Pradesh | – | – | 448.92 | 229.5 | 206.6 | −1.05 |
| All seven | – | – | – | 1,027.3 | 1,007.2 | −0.20 |

![Reconciled area series for the seven measured states. Circles are published figures on their own edition's scale; lines are the modelled series on the 2019 scale.](figures/fig1_series.svg){#series wide}

Table: Estimated impacts in 2025. {#impact wide}
| Region | Biomass (million t) | Carbon (million t C) | Water (BCM/yr) | Richness loss (%) | Net groundwater available (BCM) | Stage of extraction (%) |
|---|---|---|---|---|---|---|
| Andhra Pradesh | 0.518 | 0.296 | 0.115 | 56 | 17.37 | 31.5 |
| Gujarat | 1.611 | 0.921 | 0.357 | 54 | 11.97 | 56.0 |
| Haryana | 0.158 | 0.090 | 0.035 | 56 | 1.11 | 136.8 |
| Punjab | 0.111 | 0.063 | 0.025 | 63 | 1.86 | 156.4 |
| Rajasthan | 1.656 | 0.946 | 0.367 | 78 | 0.93 | 147.1 |
| Tamil Nadu | 0.429 | 0.245 | 0.095 | 56 | 7.32 | 73.5 |
| Uttar Pradesh | 1.157 | 0.661 | 0.256 | 56 | 20.53 | 70.0 |
| All-India | 5.641 | 3.223 | 1.250 | 56 | 186.49 | 60.6 |

Table: Forecast Kikar area in 2050 (km²). {#forecast wide}
| Region | 2025 | Ensemble | Holt | Ridge | Random forest | Ensemble range |
|---|---|---|---|---|---|---|
| Andhra Pradesh | 92.5 | 88.4 | 91.4 | 83.4 | 92.8 | 79.7–97.2 |
| Gujarat | 287.7 | 276.3 | 285.0 | 261.7 | 288.8 | 249.1–303.4 |
| Haryana | 28.2 | 6.3 | 5.3 | 2.4 | 19.4 | 0.0–34.1 |
| Punjab | 19.8 | 19.5 | 20.0 | 18.9 | 19.9 | 17.4–21.7 |
| Rajasthan | 295.8 | 388.5 | 401.0 | 396.5 | 329.6 | 258.0–519.0 |
| Tamil Nadu | 76.6 | 75.5 | 77.1 | 73.1 | 76.9 | 67.1–83.9 |
| Uttar Pradesh | 206.6 | 203.7 | 208.1 | 197.3 | 207.4 | 180.9–226.4 |
| All-India | 1,007.2 | 1,058.1 | 1,087.9 | 1,033.3 | 1,034.8 | 852.1–1,285.7 |

![Damped forecasts of Kikar area to 2050 for Rajasthan and the seven-state national sum.](figures/fig2_forecast.svg){#forecast}

### Groundwater Day Zero

Rajasthan uses an estimated 0.367 BCM a year, 39.5% of its 0.93 BCM net availability. Under Eq. (23) the draw passes that buffer in 2046 and the cumulative excess reaches 11.62 BCM in **2065**. The other six measured states have non-increasing area and no date.

Nationally, Kikar draws 1.25 BCM a year, 0.67% of net availability. In the uncontrolled-spread scenario the draw passes 186.49 BCM in 2160 and the date is **2169**, 144 years from 2025 ({fig:national}). By then Rajasthan's Kikar would cover 226,791 km², 66% of the state. This is an extreme extrapolation and is best read as showing that, on these assumptions, a national groundwater constraint from Kikar is remote.

![All-India uncontrolled-spread scenario (logarithmic scale), with the damped-forecast water draw for comparison.](figures/fig3_national.svg){#national}

## Backtest Evaluation

Two tests were run. The *survey hold-out* rebuilds each series using only figures and occupancy cycles available up to 2019 or 2021 and compares forecasts with later published figures, adjusted by Eq. (2). It yields eight points from four states. The *rolling-origin* test trains on the filled series to each year from 2019 to 2024 and scores the remaining years; because most targets are filled values, it measures agreement with the construction rules rather than accuracy.

Table: Mean absolute percentage error (%). Lower is better. {#backtest wide}
| Test and region | Points | No change | Ensemble | Holt | Ridge | Random forest |
|---|---|---|---|---|---|---|
| Survey hold-out, pooled | 8 | 37.28 | 36.92 | 37.42 | 36.33 | 36.97 |
| Andhra Pradesh | 1 | 2.76 | 0.65 | 1.10 | 0.00 | 1.03 |
| Gujarat | 1 | 1.98 | 1.41 | 1.85 | 0.76 | 1.78 |
| Haryana | 3 | 67.41 | 64.92 | 65.78 | 63.96 | 64.93 |
| Rajasthan | 3 | 30.43 | 32.84 | 33.02 | 32.67 | 32.73 |
| Rolling-origin, national series | 21 | 6.46 | 8.58 | 8.42 | 8.99 | 8.36 |

Pooled over the real surveys, every model is within about one percentage point of the no-change guess, and single states differ in both directions. On the filled national series every model is worse than it. The small errors for Andhra Pradesh and Gujarat are partly circular, because their own survey tables contribute to $f_{2021}$; the hold-out also uses edition factors computed from all editions. No forecasting skill is demonstrated.

## Sensitivity Analysis

Because Eq. (27) is logarithmic in $E(0)$, removing a fraction $p$ of a growing area while keeping the rate delays the crossing by about

$$ \Delta t \approx \frac{\ln\!\big(1/(1-p)\big)}{\ln(1+r)} . \tag{30} $$

For Rajasthan and $p=0.3$ this gives 7.7 years; the simulation moves Day Zero from 2065 to 2073. Halving the growth *rate* moves it to 2094. {tab:sens} varies the water depth and the 2023 edition factor.

Table: Sensitivity of Day Zero. {#sens}
| Case | Rajasthan | All-India (uncontrolled) |
|---|---|---|
| Main case ($w=1241$, median $f_{2023}$) | 2065 | 2169 |
| High water use ($w=1350$) | 2063 | 2167 |
| Average over invaded land ($w=279$) | 2097 | none in 200 years |
| $f_{2023}$ at lower quartile (1.213) | 2041 | 2085 |
| $f_{2023}$ at upper quartile (3.603) | none (area not growing) | none |
| Area follows damped forecast | none in 200 years | none in 200 years |
| Net trend of the seven states | – | none (area not growing) |

The choice of edition factor changes whether a date exists at all. This single assumption dominates every other source of variation examined.

## Discussion

### What the Dates Mean

The state and national dates answer a conditional question: if a growth rate estimated from three adjusted figures persisted for decades, when would modelled water use exhaust the published margin? Rajasthan's margin is small, so a modest absolute area produces a date. The damped forecast, fitted to the same series, never reaches it. The two should be presented together.

### Benefits and Costs

Under fixed coefficients, benefits (biomass, carbon) and water cost rise and fall together with area, so area control trades one for the other. Richness loss is a property of invaded patches; removing area reduces the land affected rather than the loss beneath remaining stands. EcoPredict does not weigh these against each other.

### Value of Provenance

The framework's practical use is that a reader can separate published figures from constructed ones. A dashboard without that separation would show a smooth 28-state, 11-year data set where only a handful of measurements exist.

### Practical Implications

The results argue for new measurement more than for any particular forecast: a repeat survey with a fixed method, state-resolved locations for the occupancy data, and Indian measurements of stand water use would each remove a major assumption.

## Threats to Validity

### Internal Validity

- Edition factors assume that other invasive species shifted for the same methodological reason as Kikar. The 2023 factor has a wide spread.
- Reconciliation can conflict with other published limits: Kikar is absent from the 2023 leading-species tables of Gujarat and Andhra Pradesh, which implies values below those carried forward from 2019.
- The backcast and single-anchor states borrow a national occupancy trend; occupancy is not area, and survey effort differs between cycles.
- Half-limit values are conventions for censored data, not measurements.
- Forecast weights, ridge penalty, smoothing constants and the damping factor are fixed choices, not tuned or validated.

### External Validity

- Water use was measured in Ethiopia and biomass in Tamil Nadu; neither is validated across Indian states.
- Survey areas cover recorded forest land only, omitting farms, wasteland and many wetlands, so national area is probably understated.
- Union territories are not modelled, although the national groundwater totals include them.

### Construct Validity

- Treating all evapotranspiration as groundwater draw overstates groundwater demand; rainfall and soil moisture supply much of it.
- Existing Kikar water use is already inside the measured water balance, so comparing the whole draw with the remaining margin double-counts.
- Day Zero is a modelling convention with no validated link to wells running dry.
- Constant compound growth for more than a century is not ecologically credible.

## Future Work

Priority work includes obtaining a consistent, state-resolved area series (for example by satellite classification), validating water use on Indian sites, mapping the ten unmapped states, replacing fixed edition factors with a hierarchical model that propagates uncertainty, adding density-dependent spread, and re-testing forecasts when a new forest survey is released.

## Conclusions

EcoPredict assembles the scattered quantitative evidence on *P. juliflora* in India into a traceable screening tool. It finds a published area for only seven of 28 states, large differences between survey editions, and a single state with a growth signal. The resulting Day Zero values, 2065 for Rajasthan and 2169 nationally under uncontrolled spread, depend strongly on the survey adjustment and vanish under several reasonable alternatives. The forecasting models show no meaningful skill beyond a no-change guess. The framework is therefore best used to expose assumptions and to prioritise data collection, not to set intervention dates.

## *References and Data Sources

{{references}}
