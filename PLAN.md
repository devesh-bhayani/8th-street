# 8th Street Stop — Research Project Plan

> **The question:** The N train blows through 8th Street on the heart of the NYU campus even though there *is* a station there (8 St–NYU). Why — and can we use data, simulation, and ML to prove it *should* stop?
>
> **The frame:** This is a classic **access-vs-speed tradeoff** — the exact mirror image of Josh Wolk's viral "close the 3rd Ave L stop" analysis. He argued for *removing* a low-use stop to save time; we argue for *adding service* at a high-potential stop to serve a huge population.

---

## 0. TL;DR — The Reframe (the "aha")

The premise "the N doesn't stop at 8th Street" needs a small but important correction:

- **There *is* a station on the campus: `8 St–NYU`** (right by Weinstein Hall / the Tisch building on Broadway). It sits on the **BMT Broadway Line** — the *same physical line the N runs on*.
- **The N *physically passes through* 8 St–NYU** but, on **weekdays**, it is designated an **express** service through Lower Manhattan (34th St → Canal St), so it rides the *express tracks* and **skips** the station.
- The **W** and **R** are **local** services and **do stop** at 8 St–NYU on weekdays.
- On **weekends and late nights**, the N runs **local** and **does stop** at 8 St–NYU.

**So the real finding is hopeful and actionable:** the platform, tracks, and entrances *already exist*. Making the N stop is a **scheduling / service-pattern change, not a construction project.** It's cheap to try and reversible. The only cost is dwell time added to every N rider; the benefit is dramatically better access for a dense student + office + residential population.

**Refined lever (honesty check):** the campus is *not* subway-less — the **W + R local trains stop at 8 St–NYU on weekdays**, the **W 4 St express** is a ~5-min walk across the square, and the **NYU shuttle hub (715 Broadway) sits right next door** to the station. So the real levers are **effective frequency + seasonality + connectivity** — not "add a stop to a stopless campus." The N stopping is *one* lever among several, and the data picks which one matters (§0.5, §2, §6).

**That turns the project into a clean, quantifiable tradeoff:**
> *Does the access gained for the people near 8th Street outweigh the time added to the people riding the N the full length?*

That is a genuinely interesting research question, and it's the inverse of the viral L-train analysis.

---

## 0.5 Scope & Decisions — Locked with the Owner

**Scope (user-approved):** Start **tight on 8 St–NYU only** — the owner is a current NYU student with a personal stake; the answer affects their commute first. Expand system-wide as **Act Two** once the pipeline is proven (Wolk-scale: all stops on the BMT Broadway Line, then all 356 stops → a city-wide "stop worth-iness" map).

**Interventions (user-approved):** Do NOT pre-pick the answer. Model the **full menu** (A–F in §1, including the *existing* NYU shuttle) and **let the data pick the winner.** The owner specifically raised the existing NYU shuttle (14th St/Union Sq ↔ campus) as a serious contender, noting a ~10-min shuttle wait may not be viable — so the shuttle is scored on its *measured* headway and seasonality, not assumed away.

**Decision rule (my call, pending final confirmation):** the winner is the intervention with the best **net-welfare score** from §1 (passenger-minutes + access + equity + seasonality). If the status quo (A) wins under honest assumptions, that is a *valid, publishable* result, and the case pivots to the *nearest* lever (e.g., W/R frequency shift or summer shuttle extension).

---

## 1. The Real Question (precise)

**Decision to evaluate:** change the **N** (and possibly reconfigure the N/Q/W/R express–local pattern) so the N makes a **local stop at 8 St–NYU on weekdays**.

**Sub-questions:**
1. **Access gap** — Who currently *lacks* good access near 8th St? (Walk time to the nearest *N-stopping* station vs. nearest *W/R-stopping* station, for every point on the campus + neighborhood.)
2. **Latent demand** — How many **new** trips would a weekday N stop at 8 St–NYU generate? (Boardings/alightings that *don't exist yet* because the N skips.) ← *the crux; the Wolk project explicitly excluded this.*
3. **System cost** — How much time does the added dwell cost every other N/W/R rider, line-wide, across a day? (Headway, connections, crowding.)
4. **Net welfare** — Weigh (2) against (3) with an explicit value-of-time and walking penalty. Does it net positive? For *whom*? (Equity: students vs. through-commuters.)
5. **Robustness** — Does the answer hold across time-of-day, season (semester vs. break), dwell-time assumptions, and walking-penalty assumptions?

**Candidate "interventions" to compare (not just one binary):**
- A) Status quo (N express, skips 8 St–NYU).
- B) N stops at 8 St–NYU only.
- C) N runs local for the whole Lower Manhattan section (stops at 8 St–NYU, W 4 St, Spring, Canal, …).
- D) Keep N express but **add frequency / shift** so the campus is served by more local trains (W/R headway reduced).
- E) **Leverage the *existing* NYU shuttle** (not a hypothetical new one): **Route E** (campus ↔ **14th St** / Irving Pl ≈ Union Sq) + the **715 Broadway hub** adjacent to 8 St–NYU — *increase frequency* (kill the ~10-min wait), *extend the season* (it runs **term-time only**: no summer/break service, Route W-only weekends), and *re-route* for better connectivity.
- F) (Wolk-style) the *opposite* — confirm which nearby stops, if any, are *not* worth keeping.

**Decision rule (user-approved):** no intervention is pre-chosen — all of A–F are scored on the §1 net-welfare metrics (time, access, equity, seasonality) and **the data picks the winner.** The only open piece is the *exact* weighting of those metrics, which we finalize in Phase 6's cost–benefit.

---

## 2. Why the N Doesn't Stop Today (the mechanism, for the writeup)

| Fact | Detail | Source |
|------|--------|--------|
| 8 St–NYU line | **BMT Broadway Line** (a *local* station) | Wikipedia: 8 St–NYU |
| N weekday pattern | **Express** 34th St–Herald Sq → Canal St (skips 8 St–NYU, W 4 St) | Wikipedia: N service |
| N weekend / night | **Local** → *stops* at 8 St–NYU | Wikipedia: N service |
| W / R weekday | **Local** on BMT Broadway → *stop* at 8 St–NYU | Wikipedia: BMT Broadway Line |
| 8 St–NYU layout | Local platform (Q, pre-reroute) + **express tracks "N/Q do not stop here"** | Wikipedia: 8 St–NYU station layout |
| W 4 St–Wash Sq | **IND** 6th+8th Ave *express* station (A/C/E + B/D/F/M); N comes down 6th Ave | Wikipedia: W 4 St |

**Historical note (great for the story):** the pattern has flipped before. In **2010** the W was cut and the N was made *local north of Canal at all times*; in **2016** the MTA restored the pre-2010 pattern (N express in Manhattan, W local) ahead of the Q's move to the **Second Avenue** line; in **2018–19** the N temporarily ran local again. So "the N stops at 8th St" is **operationally feasible and has precedent** — it's a pure policy/scheduling lever.

**Fun detail for the narrative:** when **W 4 St–Washington Square** was built, **NYU asked for purple tile bands** (NYU's color). The city refused to protect the IND color-coding system. The campus has literally *begged* the subway for a stop for a century.

### What's Actually at 8th St Today (baseline — the honest picture)

| Asset | What it is | Pattern / access |
|---|---|---|
| **8 St–NYU** (BMT Broadway, local platform) | The station in question | **Weekday: W + R stop; N + Q express → skip.** **Weekend/late night: N runs local → stops** (Q's weekend pattern to verify in GTFS) |
| **W 4 St–Washington Square** (IND express) | A/C/E + B/D/F/M — the "up to midtown" option that doesn't need the N | ~5-min walk across the square |
| **14 St–Union Square** | B/D/F/M (IND) + W/R/Q (BMT structure) — the all-lines hub | ~7–8-min walk up Broadway; exact line mix per structure to verify in GTFS |
| **NYU shuttle hub, 715 Broadway** | All campus routes; **adjacent to 8 St–NYU** (Broadway b/w Washington Pl & Waverly Pl) | **7am–midnight, TERM-TIME ONLY** — no summer/break service; Route W-only weekends |
| **NYU shuttle Route E** (the one you recalled) | Campus ↔ **14th St** (1st/3rd Ave, Irving Pl ≈ Union Sq) | Ties campus to the all-lines hub; actual headways via Passio Go |

**Takeaway:** the campus is *not* subway-less, so our claim must be honest: we're asking for **better service** (stop pattern + frequency + season) at a station that already serves a slice of its surroundings. The refined lever is **effective frequency + seasonality + connectivity** — not "add a stop to a stopless campus."

---

## 3. The Inspiration, Decoded — Josh Wolk's "Stop the Stop"

The post you saw (Oct 1 2026, ~615K views, picked up by Curbed + Fox 5) is by **Josh Wolk** — a **Brooklyn software engineer** and L-train commuter who "turns MTA data into music" (not a professor, but same spirit). Site: **stopthestop.com**.

**His method (the template we'll adapt):**
1. **Trips:** MTA **Subway Origin–Destination Ridership Estimate** → ~**4.05M** trips on an average weekday (Jan–Aug 2026).
2. **Routing:** route *every* trip on the **MTA weekday GTFS timetable** using **RAPTOR** (standard transit routing: fastest path on trains that actually run, counting platform wait, ≤3 transfers).
3. **Counterfactual:** **delete one stop, re-route everything**, measure the difference.
4. **Dwell time:** the timetable doesn't publish it → **assume 50 s** to brake/open/re-acc; **sweep 20–90 s**.
5. **Walking penalty:** count **1 min of walking = 2 min riding** (conservative).
6. **Score:** net hours saved per stop. He tested **356 stops**; 3rd Ave (L) was the *only* one where cutting it *helped* (298/356 would *hurt* if cut — Penn Station by ~22,000 hrs/day).

**His 3rd Ave (L) numbers:**
- ~**177,000** trips *pass through*; only **11,000** start/end there.
- 5–6 pm: **1 in 19** people on board gets on/off. Neighbor **Union Sq moves 13×** as many.
- 3rd Ave is a **5-min walk** from *both* 1st Ave and Union Sq (5× and 17× its rush ridership).
- Result: **195,000** trips faster, **11,000** get a longer walk, **3.8M** unchanged. Train time saved **2,655 hrs/day** − walking **832 hrs/day** = **net 1,824 hrs/day**. Wins in **39 of 40** assumption combos.
- **What he excluded:** *new riders a faster/added stop would attract*, crowding, delays, buses, major transfer hubs, last stops.

**Why we're the mirror image:** Wolk's case *only* works because the stop has ~zero origin/destination demand. **Ours depends on the exact thing he left out — the *latent* demand** a stop *would* generate for a campus of ~60K students. That's the hardest, most original, and most valuable part of our project.

**Data sources Wolk used (all public, all reusable):**
- Ridership/OD: MTA Subway OD Estimate — `data.ny.gov/d/28vm-gjqr`
- Schedule: MTA weekday GTFS — `new.mta.info/developers`
- Streets/walking: **OpenStreetMap**
- Station entrances: MTA — `data.ny.gov/d/i9wp-a4ja`
- Residents: **2020 Census** (TIGER); Jobs: **Census LEHD**
- Prior art: Anita's **NYC Subway Riders** — `anita.garden/nycriders`

---

## 4. Data We Can Actually Use (confirmed)

| Dataset | What it gives us | Why it matters | Status |
|---------|-----------------|----------------|--------|
| **MTA Subway OD Estimate** (`28vm-gjqr`) | Trips between station pairs, by hour + day-of-week, monthly avg (≈4M/weekday) | The backbone of "who trips where" + counterfactual routing | ✅ public (2026 edition live) |
| **MTA Subway Hourly Ridership** (`wujg-7c2s`, 2020–2024 + 2025) | Entries per **station complex** per hour, by fare class **incl. *students*** + payment method (OMNY/MetroCard) | Boarding demand at 8 St–NYU **and a student-specific lens** | ✅ public (121M rows) |
| **MTA weekday GTFS** (stops/routes/shapes/calendar/trips/frequencies) | The real timetable + geometry + which line serves which stop | Routing + the express/local stop pattern | ✅ public |
| **MTA GTFS-RT / Planned & Actual Trip / ATS archive** | Real vehicle positions + **actual** arrival/departure → **true dwell + running times** | Replace Wolk's *assumed* 50 s with *measured* dwell | ✅ public (historical archive) |
| **MTA station entrances** (`i9wp-a4ja`) | Exact entrance locations per station | Real walking access (not just a point) | ✅ public |
| **OpenStreetMap** | Streets, sidewalks, crossings, land use, campus buildings | Walk-time / isochrone computation | ✅ public |
| **Census ACS / TIGER** | Population, housing, income, **students** by block | Who lives/studies in each walkshed | ✅ public |
| **Census LEHD** | Jobs by block | Destination demand (offices) | ✅ public |
| **NYU enrollment** | **60,525** total (Fall 2025): 29,471 undergrad + 27,804 grad/prof; most FYRE housing near Washington Square, TRUE near Union Sq | Sizes the demand pool at the doorstep | ✅ public |
| **NYU Shuttle** (Passio Go real-time GTFS-RT + published schedule Google Sheets) | Actual headways, stops, routes of the *existing* campus shuttle; term-time-only seasonality | Baseline for intervention E — the *measured* shuttle wait + the summer/weekend access gap | ✅ public (app + sheets) |
| **Subway APC (per-door boardings/alightings)** | Door-level counts | *Bonus* precision — but **subway APC public availability is uncertain** (bus APC is public; subway not confirmed) | ⚠️ verify; not required (OD + hourly ridership suffices, as Wolk showed) |

**Feasibility verdict:** we can do the *entire* analysis on **confirmed-public** data (OD + hourly ridership + GTFS + GTFS-RT + OSM + Census + LEHD + NYU + NYU shuttle). APC is a nice-to-have, not a blocker.

---

## 5. The Plan — a Phased Learning Journey

Each phase answers part of the question **and** teaches a distinct technique / tool / model. This is the "try out different techniques and models" spine you asked for.

### Phase 0 — Framing & Data Discovery
- **Goal:** lock the exact decision; pull + inventory every dataset; build a raw-data lake.
- **Techniques/tools:** HTTP APIs (`requests`/`pandas.read_csv`), Socrata OData (`data.ny.gov`), MTA developer GTFS endpoints, Git for data provenance, a dataset catalog/README.
- **Learn:** the open-data landscape, GTFS file spec, API auth, reproducible ingestion.
- **Deliverable:** `data/raw/…` + a `DATA_DICTIONARY.md` + a notebook that re-downloads everything with one command.

### Phase 1 — Geospatial Foundations
- **Goal:** map the line, stops, entrances, NYU campus, and **walksheds**; quantify the *access gap*.
- **Techniques/tools:** **GeoPandas**, **Folium/Kepler.gl/Mapbox**, spatial joins, **walk-time / isochrone** computation (OSM road network, `osmnx`), buffer + nearest-neighbor.
- **Key outputs:** (a) the N's express vs local path; (b) for every campus/neighborhood point, walk time to nearest *N-stopping* vs *W/R-stopping* station; (c) a **coverage map** of who's >5–10 min from any N stop; access points include **8 St–NYU, W 4 St, 14 St, and the 715 Broadway shuttle hub** (the shuttle competes for the same walkshed — it must be modeled, not ignored).
- **Learn:** geospatial analysis, walking-time modeling, kernel density, map design.

### Phase 2 — Travel-Time & Dwell Modeling (real telemetry)
- **Goal:** measure **actual** running + **dwell** times from GTFS-RT/ATS, plus the **measured NYU shuttle Route E headways** (Passio Go GTFS-RT — is that ~10-min wait real, and does it spike off-peak?); build predictive models.
- **Techniques/tools:** time-series feature engineering, **scikit-learn**, **XGBoost/LightGBM**, **SHAP** for feature importance, (stretch) **PyTorch** sequence model (LSTM/Transformer) for successive segment times.
- **Models to compare:** OLS → Ridge/ElasticNet → Random Forest → XGBoost → neural net. Evaluate RMSE/MAE; segment by time-of-day, direction, car type (R160 vs R82), signal regime.
- **Learn:** supervised learning, model comparison, interpretability (SHAP), working with streaming telemetry.

### Phase 3 — Demand & Counterfactual-Riders Modeling
- **Goal:** estimate the **latent** boardings/alightings a weekday N stop at 8 St–NYU would create (the thing Wolk left out).
- **Techniques/tools:** **origin–destination / gravity models**, regression + gradient boosting to predict *stop-level* boardings from land-use/population/student/proximity features; **revealed-preference** inference (use the W/R at the *same* station as a baseline, scale by the N's catchment).
- **Data:** hourly ridership (esp. the **student** fare class), OD matrix, Census/LEHD blocks, NYU enrollment + housing location.
- **Learn:** O-D modeling, gravity models, forecasting, handling *censored/latent* demand, seasonal (semester vs break) effects.

### Phase 4 — Simulation
- **Goal:** a full model of N/W/R service through Lower Manhattan + passengers; run the scenarios from §1.
- **Techniques/tools:** **discrete-event simulation (SimPy)** and/or **agent-based (Mesa)**; queueing theory for platform dwell + connections; vectorized Monte-Carlo for scale.
- **Metrics:** total passenger-minutes, wait time distribution, access (walk) time, line speed, headway, crowding, connection success (the "make the express" effect Wolk showed).
- **Deliverable:** before/after for scenarios A–E; replicate + invert the Wolk pipeline.
- **Learn:** simulation, queueing, agent-based modeling, scenario analysis, performance profiling.

### Phase 5 — Optimization
- **Goal:** find the **best express/local stop pattern** for the section (which stops the N serves) that maximizes *net* passenger benefit.
- **Techniques/tools:** brute-force enumeration (small stop set) → **integer programming (OR-Tools/PuLP)** → **metaheuristics** (genetic algorithm / simulated annealing) for larger spaces; optionally the Phase-2/3 ML models as the "black-box" objective inside the optimizer.
- **Learn:** operations research, integer programming, metaheuristics, model-based / bilevel optimization.

### Phase 6 — Business Case & Communication
- **Goal:** convert time/benefit into a decision-ready case and tell the story.
- **Techniques/tools:** **cost–benefit analysis** (value-of-time by population, willingness-to-pay, mode-shift/emissions, equity weighting); **interactive dashboard** (Streamlit/Dash/Kepler/Obsidian); a public site.
- **Deliverables:** an **`8thstreetstop.com`**-style page (our answer to `stopthestop.com`), a blog post, a one-pager for an **MTA public comment** / community board, and a short video/data-music piece (a nod to Wolk's style).
- **Learn:** cost–benefit analysis, data visualization & storytelling, web deployment, science communication.

### Cross-cutting learning threads (weave through all phases)
- **Git from day one** — treat it as a real project with a clean history.
- **Reproducibility** — notebooks → a small pipeline (Makefile/Snakemake/scripts) → optional **Docker**.
- **Tool/language variety** (the "try new things" spice): core **Python** (pandas, GeoPandas, scikit-learn, XGBoost, SimPy/Mesa, OR-Tools); do *one* analysis in **R (tidyverse)** or **Julia**; a couple of different viz stacks (Matplotlib vs Plotly vs Kepler).
- **Model variety:** OLS, logistic, RF, XGBoost, SVM, neural net, and a **probabilistic/Bayesian** model (e.g., Gaussian-process or hierarchical Bayesian) for dwell time.
- **Data-shape variety:** relational (GTFS), geospatial (OSM/GeoJSON), time-series (telemetry), O-D matrices, areal (Census), and (stretch) images/sensor data.

---

## 6. Brainstorm — Where This Can Take Us

Directions to discuss; pick one or a few to shape the project.

1. **Scope.** Tight (just the N at 8 St–NYU) vs. Wolk-scale (all 356 stops → a full "which stops help / which hurt" system map). *A system-wide "stop worth-iness" map would be a far bigger, more publishable artifact.*
2. **The real decision.** Is the ask (a) N stops at 8 St–NYU, (b) reconfigure the express/local pattern, (c) add local frequency, or (d) a campus shuttle? This decides the whole model. *(Now: the menu is **locked** in §0.5/§1, existing shuttle included — the open part is the **scoring**, not the list.)*
3. **Counterfactual demand (the crown jewel).** How credibly can we estimate *new* riders? Options: gravity/interaction model, revealed preference from W/R at the same stop, a small **on-the-ground survey** of students (a great primary-data + mixed-methods add), or housing + enrollment proxies.
4. **Equity & whose time counts.** Students (often lower-income, highly transit-dependent) vs. long-distance commuters. Should their time be weighted differently? This is the policy/ethics layer and makes the story much richer.
5. **Seasonality.** A **semester day** vs. a **break/summer day** is a completely different demand picture (students vs. office/residents). Modeling both is a compelling, under-done angle.
6. **Generalize it into a tool.** The access-vs-speed engine (stop add/remove, any line, any city) could become a **reusable product / open tool** — "is this stop worth it?" That's the biggest "where can this take us" answer: from one stop to a general method + possibly a paper.
7. **Real-world action.** Wolk got a petition + press. Ours could target an **MTA public-comment** on service patterns, a **Community Board** presentation, or an **NYU student-government** campaign — with the dashboard as the exhibit.
8. **The "viral" angle.** A crisp, visual, one-chart story ("the N skips the one station built next to 60,000 students") is shareable — and the inverse of a viral *remove* story is a *protect/add* story.

---

## 7. Key Risks & Open Questions to Resolve First

- **Subway APC availability** — is per-door boardings/alightings public for the *subway*? (Bus APC is; subway unconfirmed.) *Fallback: OD + hourly ridership is sufficient (Wolk proved it).*
- **OD estimate resolution/limitations** — monthly averages, hour-of-entry timestamping, station-complex aggregation (can't split a complex by line). Understand exactly how 8 St–NYU's "complex" is reported.
- **Is the pattern change truly unconstrained?** Confirm no hidden operational lock (track capacity, crossovers, train count, headway floor) makes "N local in Lower Manhattan" infeasible. *Likely fine (precedent exists), but verify against MTA service plans.*
- **Student vs. global enrollment** — 60,525 is NYU's *global* total (incl. Abu Dhabi + Shanghai). Refine the **Washington Square / downtown** share for the demand model.
- **Complex vs. single station** — 8 St–NYU (BMT) is near W 4 St (IND) and 14th St; define exactly which station/complex we're evaluating so the "who boards there" numbers are unambiguous.
- **NYU shuttle data is soft** — the schedule lives in Google Sheets + an app (no stable API); we'll scrape a point-in-time snapshot but lean on *measured* Passio Go positions for headways. Note the **term-time-only** seasonality is itself a key finding (summer = maximum access gap with the campus still populated), not a bug to work around.

---

## 8. Suggested First Steps (this week)

1. ✅ **Scope + decision — locked** (see §0.5: tight-first on 8 St–NYU; full intervention menu incl. the existing NYU shuttle; the data picks the winner).
2. **Phase 0:** scaffold the repo, pull GTFS + OD + hourly ridership + OSM + Census; write the data dictionary.
3. **Phase 1 (first cut):** map 8 St–NYU, W 4 St, 14th St, the campus, and the N's weekday vs weekend path; compute walk-time coverage. *(First "holy crap, look at that map" moment.)*
4. **Sanity-check against Wolk:** replicate his 3rd-Ave L number with the same public data → validates our pipeline before we invert it.

---

## 9. References / Links

- Josh Wolk — "Stop the Stop": **stopthestop.com** · his X post (Oct 1 2026) · Curbed: "Meet the Guy Who Wants to Close the Third Avenue L Station"
- MTA Open Data: **mta.info/open-data** · NYS Open Data: **data.ny.gov** · Metrics: **metrics.mta.info**
- MTA Subway OD Estimate: **data.ny.gov/d/28vm-gjqr** (intro: "Introducing the Subway Origin-Destination Ridership dataset")
- MTA Subway Hourly Ridership: **data.ny.gov/d/wujg-7c2s**
- MTA developer GTFS / GTFS-RT reference: **new.mta.info/developers** · GTFS-RT doc
- Wikipedia: 8 St–NYU (BMT Broadway) · West 4th St–Washington Square (IND) · BMT Broadway Line · N (NYC Subway service)
- Academic: "Optimization of urban rail transit station spacing for minimizing passenger travel time" (2022) · "Dwell-time station-service analysis using a Rasch technique" (2024) · Human Transit: stop-spacing basics
- NYU: "NYU at a Glance" (Fall 2025 enrollment)
- Prior art: Anita — "NYC Subway Riders" (**anita.garden/nycriders**)

---

## 10. Proposed Repo Structure

```
8th-street-stop/
├─ PLAN.md                     # this file
├─ README.md                   # project overview + quickstart
├─ data/
│  ├─ raw/                     # immutable downloaded data (GTFS, OD, hourly, OSM, census, lehd)
│  ├─ processed/               # cleaned, joined tables + geospatial layers
│  └─ DATA_DICTIONARY.md
├─ src/
│  ├─ ingest/                  # Phase 0: downloaders
│  ├─ geo/                     # Phase 1: walksheds, isochrones, maps
│  ├─ travel_time/             # Phase 2: dwell/running models (ML)
│  ├─ demand/                  # Phase 3: O-D, gravity, latent demand
│  ├─ simulation/              # Phase 4: SimPy / Mesa
│  ├─ optimize/                # Phase 5: OR / metaheuristics
│  └─ costbenefit/             # Phase 6: CBA + metrics
├─ notebooks/                  # exploratory analysis, one per phase
├─ viz/                        # dashboard + maps
├─ site/                       # public story page
└─ reports/                    # writeups, one-pagers
```
