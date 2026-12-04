# 8th Street Stop — Research Project Plan

> **⚠️ Correction (2026-12-04, §8.12):** the "mid-2026 Broadway re-plan" used as Act Two's natural experiment was **not a service change** — the MTA's published schedules show the same W/R service at every "treated" station in every month of 2025–2026, and the "44-stop W monster" is the W's long-standing rush-hour Brooklyn run. §8.11 / §8.11b and every "re-plan" statement below are superseded; the Band-1 verdict is withdrawn.

> **The question:** The N train blows through 8th Street on the heart of the NYU campus even though there *is* a station there (8 St–NYU). Why — and can we use data, simulation, and ML to prove it *should* stop?
>
> **The frame:** This is a classic **access-vs-speed tradeoff** — the exact mirror image of Josh Wolk's viral "close the 3rd Ave L stop" analysis. He argued for *removing* a low-use stop to save time; we argue for *adding service* at a high-potential stop to serve a huge population.

---

## 0. TL;DR — The Reframe (the "aha")

The premise "the N doesn't stop at 8th Street" needs a small but important correction:

- **There *is* a station on the campus: `8 St–NYU`** (right by Weinstein Hall / the Tisch building on Broadway). It sits on the **BMT Broadway Line** — the *same physical line the N runs on*.
- **The N *physically passes through* 8 St–NYU** but, on **weekdays**, it runs a **limited pattern** on the BMT Broadway — it stops at 34th St and 14th St (transfer hubs) and skips everything below 14th St (8 St, Prince, Canal, City Hall), riding the *express tracks* through the local stations.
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

## 2. Why the N Doesn't Stop Today (the verified world, 2024–2026)

Everything in this section is **measured from MTA data** (2024 + 2025 + 2026 schedule files, GTFS feeds, 3 yrs of OD, hourly ridership) — not Wikipedia.

| Route | 8 St–NYU service (measured) | Detail |
|---|---|---|
| **N** (Astoria ↔ Coney Island, full train — every month of 2024, 2025, 2026) | **A LIMITED pattern on BMT Broadway in weekday day: stops Times Sq + 34 St + 14 St (~98–100%); skips everything below 34 St — 8 St–NYU, Prince, Canal, City Hall.** Local through 8 St at night + most of weekends. | Trip-level share of N trips stopping 8 St–NYU: **weekday day 2024 1.4–1.6% · 2025 1.5–2.6% · 2026 2.3–2.9%** (that sliver = a local tail running 14 St→8 St→Prince) · **night 72.4% / 73.9% / 69.3%** · **weekend ≈95% / ≈90% / 87%**. In the mid-2026 re-plan (Schedule File 22, July) the weekday-day N **gained a Canal stop** — but **8 St + Prince are still skipped** (Oct-2026 GTFS: downtown pattern 14 St→Canal). |
| **W** (Astoria ↔ Whitehall all of 2024, 2025, and 2026 Jan–Jul; **the 44-stop monster from the mid-2026 re-plan** — 86 St → West End → 4th/3rd Av → Broadway all-local → Times Sq → 7th Av → Astoria; visible only in the Oct-2026 live GTFS) | **Local at 8 St every weekday of every year** (100% of W trips call 8 St every month of 2024, 2025, 2026 — steady state); weekend W mostly short-turns on the West End and barely reaches 8 St | 2024: 46,871 wd / 372 we calls at 8 St · 2025: 45,941 / 992 · 2026 (Jan–Jul): 185.3/day wd, 0 we. Logged `Line='N'`, `Trip Line='W'`. The monster's all-local Broadway run leaves the W's 8 St role unchanged — only its geometry + weekend mix changed. |
| **R** (Forest Hills ↔ Bay Ridge; Brooklyn/Queens local) | **Local at 8 St all day, all week** | 258 calls/day wd, 174 we (2026); 66,437 weekday calls in 2024. The "all-Q/B termini" are short-turns — it always transits the Broadway Line. |
| **Q** (96 St (Brooklyn) ↔ Coney Island, 34 stops; local through 8 St on the full pattern) | **Never goes below 14 St in weekday day — short-turns** (S-bound ends at 14 St: 85.5% of day S-trips; N-bound ends at 57 St: 85.3%) → **zero 8 St calls in weekday day**. Night: ~65% of Q trips run the full local through 8 St; weekend day ~5%. | 2024: Q calls at 8 St = 10,204 weekday (**all at night**) / 4,273 weekend (80% at night). Even short-turned, the origin/dest fields still say Q05/D43. MTA's own entrance data: **8 St–NYU "Daytime Routes" = "R W" only** — while 14 St = "4 5 6 L N Q R W". |

**So the honest baseline:** the campus gets **W + R all-day local service (≈ 2–6 min headway) + N and Q at night + N most of weekends** — and in weekday day the **only** trains that stop at 8 St–NYU are **R and W** (confirmed by the MTA's own station-entrance dataset). The gap is **weekday daytime N (+ Q) service** — the train the owner currently rides (D to W 4 St) and the one he'd naturally catch. The platform, tracks, and entrances already exist: making the N stop is a **scheduling/service-pattern change, not construction** — cheap to try, reversible. The only cost is dwell time added to every N rider (N = the longest BMT train, Queens-end to Queens-end).

### The verified history (why "it used to stop / it just changed" is NOT the story)

| When | What happened | Effect on 8 St |
|---|---|---|
| 2010 / 2016 / 2018–19 (history) | N made local, then restored to express, then local again | precedent that the lever works |
| **2024 · 2025 · 2026 (all measured, month by month)** | **N = Astoria ↔ Coney Island (full route, every month of all three years); W = Astoria ↔ Whitehall (every month); Q = 96 St ↔ Coney Island.** No month in any file shows a different route identity. | **None.** In weekday day the N/Q skip 8 St in *every month of every year* — a 3-year steady state, pinned three times over (2024 ≈ 2025 on every metric; 2026 Jan–Jul identical). |
| **mid-2026 re-plan** (Schedule File Number jumps 1 → 22 in July 2026 — **after** the 07/16 end of the Socrata 2026 file; first visible in the Oct-2026 live GTFS) | **W reconfigured into the 44-stop monster** (86 St → West End → 4th/3rd Av → all-local Broadway → Times Sq → 7th Av → Astoria); **the N gains a weekday-day Canal stop** | **None.** W stays 100% local at 8 St on every weekday; the N still skips 8 St + Prince in weekday day (GTFS: downtown pattern 14 St→Canal). The "W monster from 2026-01-01" claim was a misread of confusing republished timetables — corrected by the 2026 W forensics (all 7 months on disk: Astoria↔Whitehall, median 24 stops, 100% at 8 St). |
| **2026-05-17** | The "reconfiguration" the owner noticed (confusing MTA republished timetable) | **None** — Session 2 proved it a null result on the schedule side |

### Findings so far (Sessions 1–3 + resume) — read these before anything else

1. **Double null result.** Two candidate natural experiments, both dead: (a) the May 17, 2026 change left the N's 8 St pattern byte-identical (schedule side); (b) 3 years of monthly OD at all 4 target complexes show **no structural break in any month** (OD side).
2. **3+ year steady state, pinned three times.** The 2025 full-year file (365 days, monthly) + the 2024 twin (full year) + the 2026 file (Jan 1–Jul 16) all show the same route identities (N Astoria↔Coney Island; W Astoria↔Whitehall; Q 96 St↔Coney Island) and smooth seasonality only in 8 St call patterns. **The skip is a standing policy decision, not an accident and not a recent change.** The 2024 twin matches 2025 on every metric (N trips 96,558 vs 96,308; 8 St weekday calls 11,929 vs 12,323; pattern shares within 1–2 pts). Publishable framing: *"The MTA re-planned the Broadway Line in mid-2026 and never touched the 8 St skip; the skip has been unchanged for 3+ years — here's exactly what it would take."*
3. **7-day OD snapshots.** data.ny.gov OD holds one ~7-day chunk per month (12/12/8 chunks in 2024/2025/2026) — month-over-month snapshot series is the available resolution; per-day within-chunk is valid.
4. **The complex-name marker was a red herring** (`8 St-NYU (R,W)` byte-identical all 3 years).
5. **`Trip Line` ≠ `Line`** (W runs under `Line='N'`) — cost one silent analysis error.
6. **First latent-demand numbers exist** (v1, §5 Phase 3): making the N local weekday-day adds **≈ +6.0k boardings/day** at 8 St (S3 "station-parity"; range +2.2k floor → +6.3k peak-weighted) ≈ **+48%** on current weekday volume. This is the Wolk-inverse: the demand he explicitly excluded.
7. **The "why" is now fully measured** — the N's BMT Broadway limited-stop pattern (trip-level, 2024+2025+2026): **weekday day** stops Times Sq/34 St/14 St at ~98–100% and skips 28 St/23 St (~1–2.5%), **8 St–NYU + Prince (~1.5–2.9%)**, Canal/City Hall (0–2.1%); **night** flips to local through 8 St + Prince (69–74%) with Canal/City Hall 57–61%; **weekends** local through 8 St + Prince (87–95%) but skips Canal/City Hall on ~95% of weekend-day trips. **8 St–NYU is a local-only station the MTA has never served with the N in weekday day — for 3+ measured years.** (Track-geometry mechanics are inferred; the percentages are solid.)
8. **Q mystery solved.** Q = 96 St (Brooklyn, IND Second Av) ↔ Coney Island, 34 stops, local through 8 St on the full pattern — but in weekday day it **short-turns** (S-bound ends at 14 St: 85.5% of day S-trips; N-bound ends at 57 St: 85.3%) and never goes below 14 St; at night/weekend it runs through 8 St. **MTA's own entrance data confirms: 8 St–NYU "Daytime Routes" = "R W" only.** This is the cleanest possible statement of the owner's problem.
9. **W-monster date corrected.** The "W monster from 2026-01-01" claim was wrong: the 8.4 GB 2026 file (2026-01-02..07-16) shows W = Astoria↔Whitehall (~98% of trips, paths N..S72R/N..N72R) with **100% of trips calling 8 St every month, median 24 stops** — no monster route exists anywhere in it. The monster is a **mid-2026 (post-07/16) re-plan event**, first visible in the Oct-2026 live GTFS feed. (PLAN §2 + dictionary corrected.)
10. **Hourly ridership 2025–2026 analyzed** (522,098 rows, 4 target complexes; dataset `5wq4-mkjj`). 2025 totals match independent MTA daily-ridership refs ~100%. Two results: (a) the **OMNY transition is the big 2026 data change** — OMNY share climbs ~91–96% (2025-11) → 99.7–99.9% (mid-2026), the MetroCard phase-out, so raw 2026-vs-2025 YoY on hourly totals is distorted (8 St *looks* +70–77%; splitting by payment method shows a real OMNY growth component, direction-corroborated by the more-mute OD +0–23%); (b) the **student lens is flat** — OMNY-Students = 2.5–2.8% of 8 St boardings, comparable to the neighbors; 8 St is *not* an outlier student-fare station by this metric.
11. **The 8 St skip is not 100% — the MTA already publishes a local sliver.** In all three years ~1.4–2.9% of weekday-day N trips stop at 8 St–NYU. The full 2026 scan (`n_trips_2026_report.txt`) identifies them: full-route Astoria↔Coney Island trains on distinct path ids (N..N34R / N..S36R / N..S27R / …) running a **"local through Prince" pattern** — 100% of the sliver call 28 St/23 St/14 St/8 St/Prince, Canal still skipped. The skip is a ~97% majority pattern, and you've probably *seen* the sliver (≈1 in 40 weekday-day N).

**Reframe:** the ask is a *deliberate service change* the MTA has consciously declined to make twice. The project's job is to quantify both sides of that decision (access gained vs. system time cost) so the case stands on numbers, not vibes.

**Fun detail for the narrative:** when **W 4 St–Washington Square** was built, **NYU asked for purple tile bands** (NYU's color). The city refused to protect the IND color-coding system. The campus has literally *begged* the subway for a stop for a century.

### What's Actually at 8th St Today (baseline — the honest picture)

| Asset | What it is | Pattern / access |
|---|---|---|
| **8 St–NYU** (BMT Broadway, local platform) | The station in question | **Weekday: W + R stop; N + Q limited/short-turned → skip** (verified 2024–2026; MTA entrance data: Daytime Routes = "R W"). **Night: N + Q run local → stop** (~65–74%). **Weekends: N stops ~87–95%; Q runs it ~5% day / ~65% night** |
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
| **MTA Subway OD Estimate** (2026: `28vm-gjqr`; 2025: `y2qv-fytt`; 2024: `jsu2-fbtj`) | Trips between station pairs, by hour + day-of-week. **⚠️ One ~7-day snapshot per month** (12/12/8 chunks) — MoM snapshot series is the resolution | The backbone of "who trips where"; the 3-yr steady-state evidence (✅ pulled for the 4 target complexes) |
| **MTA Subway Schedules** (2026: `g8es-h7gb` ✅ 8.4 GB local 01/01–07/16; 2025: `q9nv-uegs` ✅ broadway-segment pull; 2024: `ebrw-j62c` ✅ broadway-segment pull (3.29M rows, verified); 2023 `7pnn-mafy` / 2022 `rq86-r8pt` / 2021 `y63v-kht3` available) | **Every scheduled stop of every trip** — route × daytype × hour pattern forensics at full-year resolution | The express/local truth (the GTFS feed only covers ~7 days); the definitive 3-year pattern proof + the re-configuration dating (all 3 files pulled, all 3 analyzed) | ✅ public (per-year datasets; segment pulls for the BMT Broadway window) |
| **MTA Daily Ridership 2020–2025** (`vxuj-8kew`) | Per-station daily totals | Independent cross-check of the steady-state story (no OD sampling noise) | ✅ public (not yet pulled) |
| **MTA Subway Hourly Ridership** (2025+ edition `5wq4-mkjj` ✅ **pulled** for the 4 complexes — 522,098 rows, full daily coverage; 2020–2024 edition = `wujg-7c2s`, not needed) | Entries per **station complex** per hour, by fare class **incl. *students*** (OMNY - Students) + payment method (OMNY/MetroCard) | Boarding demand at 8 St–NYU **and a student-specific lens** + semester seasonality (an independent, finer cross-check than the 7-day-chunk OD) | ✅ pulled 2026-10-17 + coverage verified |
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
- **✅ v1 DONE — revealed-preference "Wolk mirror":** the N is *already* local at 8 St at night + weekend, so its per-call ridership there (OD × N+Q call-share ÷ N+Q calls, R/W subtracted) is a measured lower/upper bracket for what a local N would pick up by day. Projected onto 268 weekday N trips: **S1 (night-level) +2.2k · S2 (wknd-level) +5.7k · S3 (station-parity) +6.0k · peak-weighted +6.3k new boardings/weekday day** at 8 St (`latent_demand_report.txt`). Caveats: per-call level assumed flat within a window; R/W share subtracted by call count; OD is AFC-sampled estimate.
- **Next (v2):** hourly ridership **student fare class** + season (semester vs break); then regression/gradient-boosting from land-use features; then gravity/interaction model; survey as primary-data kicker.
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
- **✅ RESOLVED (Session 3): OD estimate resolution/limitations** — the datasets hold **one ~7-day snapshot per month** (12/12/8 chunks in 2024/25/26); MoM snapshot series is the resolution; per-day within-chunk valid; complex = all lines aggregated (Canal complex is 6-dominated). Every OD sum must carry its own day count.
- **Is the pattern change truly unconstrained?** Confirm no hidden operational lock (track capacity, crossovers, train count, headway floor) makes "N local in Lower Manhattan" infeasible. *Likely fine (precedent exists), but verify against MTA service plans.*
- **Student vs. global enrollment** — 60,525 is NYU's *global* total (incl. Abu Dhabi + Shanghai). Refine the **Washington Square / downtown** share for the demand model.
- **Complex vs. single station** — 8 St–NYU (BMT) is near W 4 St (IND) and 14th St; define exactly which station/complex we're evaluating so the "who boards there" numbers are unambiguous.
- **NYU shuttle data is soft** — the schedule lives in Google Sheets + an app (no stable API); we'll scrape a point-in-time snapshot but lean on *measured* Passio Go positions for headways. Note the **term-time-only** seasonality is itself a key finding (summer = maximum access gap with the campus still populated), not a bug to work around.

---

## 8. Status & Next Steps (as of 2026-10-18, Session 6)

**Done:**
1. ✅ Scope + decision locked (§0.5); Phase 0 data lake (GTFS feeds, 3-yr OD, 2025/2026 schedule files, entrances);
2. ✅ May 17, 2026 forensics → **null result** (double-null with the OD side);
3. ✅ 2025 full-year pattern proof (365 days, monthly resolution; N local share 1.5–2.6% wd-day / 74% night / 90% wknd — steady state);
4. ✅ **2024 twin** — the 3-yr steady state is now pinned **three times over**: no transition existed in 2024 either (N = Astoria↔Coney Island + W = Astoria↔Whitehall all 12 months; 2024 ≈ 2025 on every metric);
5. ✅ **2026 W forensics** (8.4 GB file, month by month) — the "W monster from 2026-01-01" claim was **wrong**: W was Astoria↔Whitehall with 100% local at 8 St for the entire file (Jan–Jul); the monster is a **mid-2026 re-plan** (Schedule File 1 → 22, July; first visible in the Oct-2026 live GTFS);
6. ✅ **The "why" is fully measured** — the N's BMT Broadway limited-stop pattern (2024+2025+2026, trip-level): weekday day skips 8 St/Prince/Canal/City Hall (stops Times Sq/34 St/14 St); night + weekends local through 8 St. The Q short-turn mystery solved (daytime Q never goes below 14 St) + MTA entrance labels (8 St–NYU daytime = "R W" only) — independent confirmation;
7. ✅ **Latent demand v1** (the Wolk mirror; S3 station-parity **+6,014 boardings/weekday ≈ +48%**; range +2.2k floor → +6.3k peak-weighted);
8. ✅ **Hourly ridership 2025–2026 analysis** (`hourly_ridership_analysis.py`): coverage flags (8 St 2026 = 220/281 days, 61 missing, scattered; W 4 St 2025 missing 24 incl. Nov–Dec), sanity vs refs ~100%, student-fare share, Sept-semester jump, monthly YoY, hourly profiles — and the **OMNY-transition discovery** (finding 10).
9. ✅ **2026 N-pattern twin scripted + run** (`src/geo/n_trips_2026.py`, full 8.4 GB file): reproduces the known-good table (wd-day 8 St 2.3–2.9% / Canal 0.0–0.2%; night 69.3%; weekend 87.4–87.6%), dates the Canal stop to the mid-2026 re-plan (Socrata file ~0% wd-day Canal through 07/16 + Schedule File 001→022 in July), and finds the **local-through-Prince sliver** (finding 11).
10. ✅ **Dictionary + docs corrected**: the "2026 file double-lists every stop row" gotcha was a misread (only 0.5–1.4% exact-dup rows) — fixed everywhere it appeared.

**Next (in order):**
1. **Daily ridership `vxuj-8kew` pull** — independent steady-state cross-check (no OD sampling noise).
2. **Verify the Canal 2026 anomaly** — the hourly dataset shows Canal collapsing from mid-2026 (mostly the MetroCard rows vanishing) while the independent OD shows it stable; pin down the MTA's MetroCard phase-out timeline to state it precisely, and decide the 2026-baseline rules for the simulation.
3. **Phase 1 geospatial — ✅ DONE (Session 10, §8.5)** — walksheds over the campus: 8 St–NYU vs W 4 St vs 14 St vs the 715 Broadway shuttle hub (OSM + `station_entrances.csv`; osmnx isochrones). The "who's >5 min from an N stop" map = the access-gap half of the Wolk inverse.
4. **NYU shuttle (Passio Go) time-boxed side quest** — measured headways + seasonality for intervention E.
5. **Phase 4 simulation** (SimPy/Mesa) — scenarios A–F net-welfare (dwell cost on the N vs access gain = the decision), now with the sharper intervention menu: make-the-N-local-on-lower-Broadway is *the* direct lever; Q re-configuration; shuttle frequency/season.
6. **Optional:** 2023 sched `7pnn-mafy` (extend to 4 yrs); probe the July-2026 Schedule-File-22 re-plan contents (the file's only 2026 event — likely where the W monster + N's Canal stop were planned).

---

## 8.5 Status & Next Steps (as of 2026-10-27, Sessions 8–11)

**Headline:** Phase 1 is **done** — we now have the measured **access-gap half of the Wolk-inverse**: walk times from every campus spot to each of the four access points (8 St–NYU · W 4 St · 14 St–Union Sq · 715 Broadway shuttle hub). Verdict: **8 St–NYU is the closest station for ~43% of the campus and the *only* ≤5-min stop for 36% of it**; an N rider who alights at 14 St instead of 8 St saves a **median 5.0 min** of walking for most of the campus (15.4% of it — the north half — is closer to 14 St and would lose). Not in these numbers: service frequency (Phase 4) — the shuttle wait/ride half is now answered by the side-quest (Session 11: **intervention E as-is is dominated for the core campus**).

**Done:**
1. ✅ **OSM data-source hardening** — every live OSM API was dead on 10-18/19 (Overpass instances 406/502 with *empty* 200 bodies the puller's retry loop read as success; OSM `/map` 0-element responses; NYC Open Data Tyler views empty — the whole saga in `osm/pull_log.txt`). Fallback: **Geofabrik static PBF** (NY-state 498 MB, MD5-verified) + a 21 MB **Bremen** city extract as a standing testbed.
2. ✅ **Hand-rolled pure-stdlib OSM PBF parser** (`src/ingest/pbfparse.py`, 635 lines) — protobuf wire format, zlib blocks, string tables, dense-node encoding, all from the spec with *no library* (no osmium, no protobuf). The verified format reference lives in the module docstring; two subtle bug classes that passed casual checks (the dense keys/vals stream position persists across nodes; dense groups carry group-kind `"dense"` but yield object-kind `"node"`) are documented in the dictionary. The biggest learning artifact of the project so far.
3. ✅ **CRS decision: UTM 18N (EPSG:32618)** — plain Web Mercator would bias every distance at 40.73°N by sec(φ) ≈ **1.32×** and corrupt the 5/10/15-min cutoffs; measured UTM-vs-geodesic deviation = **0.03%** (osmnx's own zone picker concurs).
4. ✅ **Bremen testbed as a standing smoke test** — the build + walkshed scripts had **never run** (their inputs couldn't exist while the APIs were dead). The 21 MB German city runs the *entire* pipeline in ~10 s and flushed **10 latent bugs** (5 per script, all fixed and re-verified: a closure shadowing, an edge-loop off-by-one, an undefined-in-branch variable, `None` in the graphml writer, the osmnx stringify contract; an empty-DataFrame crash, row-level GeoDataFrame ops, a missing scipy dep, a nonexistent method, a U1 string truncation, a `hypot(lat−lon)` sanity check, a 0-d genexpr array). New standing rule: **no long run without the 10-second smoke test.**
5. ✅ **NY walk network built** (122 s): 56.9M file nodes → 235,243 in the study bbox (4.15×4.37 km) → **31,029 nodes / 72,818 edges** (13,407 walkable ways, 88% footway; median travel_time/length 0.7463 s/m ≡ 1.34 m/s). The graphml round-trips through `ox.load_graphml` after mirroring osmnx 2.x's exact stringify contract.
6. ✅ **Walkshed + access gap** (`src/geo/walkshed_nyu.py` → `walkshed_report.txt` + 2 maps): 5 Dijkstras over 5,112 grid cells @ 50 m + 7,133 building centroids; 12 isochrones. **Final numbers (share of campus area):**

   | access point | ≤5 min | ≤10 min | ≤15 min | campus mean |
   |---|---|---|---|---|
   | **8 St–NYU** | **43.9%** | **97.9%** | 99.5% | **5.2 min** |
   | W 4 St | 36.5% | 95.2% | 99.5% | 6.0 min |
   | 14 St–Union Sq | 8.5% | 59.3% | 99.5% | 8.9 min |
   | 715 Broadway hub | 37.6% | 92.1% | 99.5% | 6.0 min |

   Closest station: **8 St 42.9%** of campus vs W 4 St 43.4% vs 14 St 13.2% (a ~50/50 split — 8 St's edge is small but real). **Gap class A = 36.0%** of campus: 8 St is the *only* ≤5-min stop there. **N-rider walk saved** (14 St alight − 8 St): campus median **5.0 min** (p25 2.1 / p75 5.1); 79.8% saves >1 min; 73.4% saves >3 min; **15.4% is worse off** (the north half sits closer to 14 St — the gap map shows the split). Named landmarks: **Tisch 0.2 min**, Meyer Hall 1.1, Weinstein 1.9, **Silver 2.8** — closest to 8 St for all of them; the park's west-edge **Bobst 5.7 / Kimmel 5.7** tip marginally toward W 4 St (5.3/4.9).
7. ✅ **Dictionary updated** — OSM raw rows (the PBF is the source of record), processed/viz rows, known-good Phase-1 numbers, and a 13-item OSM/PBF/osmnx gotchas section.
8. ✅ **NYU shuttle side-quest (intervention-E baseline)** — the owner's own "is a ~10-min shuttle wait viable?" question, answered with the **published AY 2026-27 schedules** (the live map's Firebase backend is dead since Session 8, so the 4 public Google Sheets are the source of record; unauth `/export?format=csv`; `pull_nyu_shuttle.py` + `shuttle_nyu.py`). Findings: **the ~10-min wait is the best-case median of the best day class** — 715B hub: M-Thu median **10** / p90 23 / max 38 · Fri 10 / 26 / 40 · weekend **17 / 50 / 89** · summer **27 / 212 / 290** — and the **season is the killer**: no weekend morning service (first bus 10:30), a ~5.8 h summer no-service hole (11:50 → 4:41), and **zero service in winter break** while the N runs through the break (it just skips 8 St). Silver Center door-to-door (3.4 walk + wait + 5 ride): **14-27 min** vs a 7.8-min walk to 14 St / 2.8 min to 8 St. **Verdict: intervention E, as it exists, is DOMINATED for the core campus** — Route E serves the north campus (Langone/Gramercy/dorms), not quick 14 St hops; it stays on the Phase-4 menu only as the "massively re-serviced" variant (10-15 min headways + extended season = a service expansion). This **strengthens the N-stop case**: the gap is not filled by the shuttle, and the shuttle is the seasonally least-reliable asset. First run also flushed a real parser bug (3 sheets end in a `*Internal Use Only` column → full-loop counts silently zeroed; fix + 6-item gotchas section in the dictionary).

**Caveats carried into Phase 4:** building centroids, not doors (±20–40 s); campus boundary ≈ feature hull; uniform 1.34 m/s (no crossing/park differentiation); the "14 St alight" source set = the whole complex (BMT R20 + adjacent IND 635 entrances) so the savings is, if anything, a slight under-estimate; **shuttle wait/ride NOT modeled in Phase 1** (answered in the side-quest, Session 11); geometry is semester-identical — *demand* is the seasonality question; service frequency not in this phase (Phase 4).

**Next (in order):**
1. **Phase 4 simulation** (SimPy/Mesa) — scenarios A–F net welfare. The Phase-1 numbers feed in as the *access* terms (median 5-min N-rider walk save; the 36% class-A campus; the 15.4% who lose) and the side-quest feeds in as the *intervention-E* term (dominated as-is → only the "massively re-serviced" variant is a live candidate, alongside the N-stop and express/local reconfiguration levers).
2. **Carried over from §8, still open:** daily ridership `vxuj-8kew` pull (independent steady-state cross-check) + pin down the Canal-2026 MetroCard-phase-out timeline (locks the **2025 baseline-year rule** for the simulation's seasonality).
3. **Optional:** 2023 sched `7pnn-mafy` (4-yr steady state); the July-2026 Schedule-File-22 re-plan contents; a live shuttle-positions collector (the dead Firebase backend means it would need a new source).

*Learning thread (Sessions 8–11):* hand-rolled protobuf parsing from the spec; pyproj/GeoPandas/osmnx contract reverse-engineering (the graphml stringify gotcha); GeoPandas row-level + numpy string-dtype traps; matplotlib basemaps; the **smoke-test-on-a-small-city** practice that flushed 10 never-run-code bugs before a single long run; and (Session 11) defensive parsing of *human-maintained* schedules — unauth Google-Sheets CSV export, per-sheet column drift (11/13/17), half-loops, out-of-order rows — plus the **last-column-vs-last-*hub*-column** trap (a `*Internal Use Only` column silently zeroed the loop counts on 3 of 4 sheets; the one consistent sheet is what flagged it).

---

## 8.6 Status & Next Steps (as of 2026-11-01, Sessions 12–23)

**Headline:** the Phase-4 simulation engine is **built and validated end-to-end** — a fully **measured service world** (corridor v2, from the MTA's published planning timetables; GTFS demoted to provenance), a **982,968-cell** demand model, and the Wolk-style choice engine. The showcase numbers are in hand: **14 St→8 St at 8 am = 10.7 min door-to-door (direct R, the best option)** and **Silver Center→8 St = 17.9 min (direct R)** — with the 8 am lever comparison now measurable (R 8 St headway 7.2 min vs limited-N 14 St 6.5–7.5 min vs shuttle median 10). What remains is running the A–F scenario menu through it and letting the data pick the winner.

**Done:**
1. ✅ **GTFS v1 world + the corruption finding** (Sessions 15–16) — first corridor world from the Oct-2026 GTFS feeds; the feed diagnostics (`analysis/feed_corruption_*.py`) show the GTFS BMT-local running times **padded ~1.6–2.5×** (14 St→8 St: plan 1.5 min vs GTFS 3.0–3.5; headways were fine) + a stop-list-injection corruption (33% of trips with implied inter-stop speed >55 km/h; zero time corruption) → **decision (Session 17): the planning files ARE the time layer** — the published timetable is the world riders experience.
2. ✅ **Planning-file pulls** (Sessions 16–19) — the 2025 Socrata file in full (11.34M rows: N/Q/R/W × USE_STOPS, 26.7 min OData) → 9.99M after version+row dedup; the 18 non-Broadway lines extracted from the 8.4 GB 2026 file (31.77M → 27.05M after the 3-pass dedup); the **470-stop USE_STOPS universe** (`analysis/use_stops.py` — the 32-stop node slice left 95.8% of demand cells un-servable); `dedup_versions.py` (re-issue rule + the 05/12 call-doubling — dictionary gotchas #8–9).
3. ✅ **Planning-file audits** (Session 18, `analysis/planning_audit.py`): pattern census + headways + running-time anchors (14st↔8st = 90 s dep→dep for every BMT line, p10=p90) + dwells + monthly calls, both files. Findings: 2025 limited N = times/34/14 **+ the Canal limited platform Q01** (the Q01 platform-ID correction — gotcha #12, which rewrites the old "mid-2026 Canal stop" claim), Q shares the limited pattern, R/W always local, weekend N 100% local, F/L/7 in-year variability.
4. ✅ **The dwell chain, measured** (Session 21, `analysis/dwell_measure.py`): arr/dep fill shares (7.5/96.9% · 8.5/96.8%), per-line/node/stop medians on BOTH full files, rep-day dep→dep anchors → locked the synthesis chain in corridor v2 (per-(line,stop,dir) → per-node → per-line → Wolk 50 s; trip-origin rows excluded — quantized planned holds; measured-stop medians cap 2 min, extrapolating levels cap 50 s; physical floors `karr ≤ prev dep`, `kdep ≥ karr`).
5. ✅ **Corridor v2 FINAL** (Sessions 22–23, `src/simulation/corridor.py`, 1,228 lines) — the measured service world: representative days Wed + Sat + Sun mid-March (2025 BMT file + 2026 non-BMT file; weekend pooled), 22 routes, full build **139.5 s** → `corridor_meta.json`. **Two MTA source defects found and fixed in the consumer** (not in the data): midnight-wrap typos (+1440; 135 + 1,250 full-file rows — gotcha #10) and blank-dep-at-terminus (5,947/27,638 rep-day rows → dep = arr + dwell + floor; eliminated v1's 210 negative dwells — gotcha #11).
6. ✅ **Choice + demand** — `src/simulation/choice.py` (561 lines; Wolk-style expected door-to-door cost: walk-penalty × walks + E[H]/2 waits + empirical runs, Monte-Carlo for distributions) and `src/simulation/riders.py` (982,968 cells; target + through streams; 4 archetypes; student shares; latent S1–S3shaped; silver anchor = complex 10 "49 St", hours 8–18).
7. ✅ **Smoke tests all green** — slice smoke (~7 s: trip counts, pattern census, zero negative dwells/runs, 14st→8st 0.67-min-flat anchors, headways) + full choice smoke: 14st→8 St 8 am **direct R 10.72 min** (wait 3.90 + ride 0.67 + walk 3.08; MC p50 11.2 / p90 15.1; runner-up W 11.74) · Silver 49st→8 St **direct R 17.88** vs direct-N-via-14 St 25.49 · w4 correctly unserved.
8. ✅ **Docs** (Session 23) — dictionary updated (5 new raw rows, gotchas #8–12, 5 processed rows, the corridor-v2 known-good section, 3 Q01 corrections, the 2025-full-pull line) + this section; commit follows.

**Corridor v2 key numbers** (full tables in the dictionary known-good section): rep-day trip counts weekday N 222 / Q 315 / R 238 / W 182 / L 466 / 6 439 · weekend N 426 / Q 478 / R 426 / W 124 / L 892. Patterns: limited N `1100100100` (Q identical; R/W `1111111111`; weekend N 100% call 8 St). 8 am headways: **R 8 St 7.2** (all-day 8.0; min gap 3.0) · W 8 St 10.5 · limited N 14 St 6.5–7.5 · Q 14 St 6.0–7.2. Running: 14st→8st 0.67 flat (v1 GTFS: 3.45). Dwells: per-line N 120/120 · Q 120/120 · R 90/90 · W 60/90 (s); the bimodal R north @ 34 St 300 s planned hold.

**Caveats carried into scenarios:** all times are PUBLISHED (planned) — no delays/crowding/bunching; legs into zero-arr stops (8st/14st/49st) = dep→dep − 50 s (a constant 0–20 s bias — identical in every scenario, **cancels in scenario deltas**); day-level expected waits (hour filtering only in the MC pass, ~10–20% coarseness); through-stream seasonality = the coarse 2025-target index proxy; the cost model is Wolk-style (1 min walk = 2 min riding, wait = E[H]/2) — all of these become swept levers, not fixed truths.

**Next (in order):**
1. **`src/simulation/scenarios.py` + `run_scenarios.py`** (the locked Session-15/17 design) — the A–F menu: **A** status quo · **B** N stops at 8 St (limited pattern gains the 8 St bit, incl. the sliver) · **C** N lower-local (local through the whole lower section) · **D** R/W headway ×0.5 (more local frequency — the Wolk-inverse of Wolk) · **E** the existing shuttle as-is (Session-11 headways/season) vs "massively re-serviced" · **F** Wolk-style kill (which nearby stops, if any, are not worth keeping). Engine: **ONE heavy pass per (scenario class, day type)** → per-cell cost-component vectors (wait/ride/walk per option) → cheap **vectorized sweeps** over the assumption space (dwell {20,50,90 s}, walk penalty {1,2,3}, latent S1/S3/S3shaped, through scale 0.8–1.2, p_campus, equity weights, VoT). Under B/C the scenario layer must **augment route labels** for the cells it newly serves (8st/prince/canal/campus endpoints; complexes 10/16/602/623) so their through-riders see the N as an option.
2. **Owner message** — the GTFS-drop confirmation, the two MTA source defects, the limited-N/Q pattern finding (Q shares the limited pattern; the Q01 Canal correction), the 8 am lever comparison — and the question: **which lever do we take to NYU/MTA** (N-stops-at-8 St pilot vs R/W frequency vs re-serviced shuttle). Still open: the owner's actual Brooklyn complex (v1 default = 49 St; Silver Center is the *Manhattan* building).
3. **Welfare + equity aggregation** → Phase-6 CBA inputs (VoT by population, student weighting, seasonality).

*Learning thread (Sessions 12–23):* streaming multi-GB text processing (3-pass dedup over a 27M-row file in ~60 s); Socrata OData at 11M-row scale; pandas 3.0.6 internals (Arrow strings, MultiIndex reindex, `int(nan)`); one loader over two incompatible calendar formats (ISO vs `MM/DD/YYYY` + `date_difference`); root-causing a **publisher-side** data defect (the midnight wrap) in an 8.4 GB file and repairing it in the consumer; the slice-smoke discipline (a 194k-row slice catches what a 27M-row build hides); and the platform-vs-station ID trap (R23 vs Q01) that rewrote a "known" finding — stop IDs, not station names, are the unit of truth in transit data.

---

## 8.7 Phase 4 complete: the A–G run (Sessions 24–27, 2026-11-02)

**Headline:** the scenario run is done end-to-end (self-test green, 0 mismatches, ~8 min full) and the data has spoken: **at the measured 120-s dwell, B (N stops at 8 St) is a net LOSS (−$2.0k/day) — the 2-min through-cost on the 218 limited N outweighs the 8 St-dest gain — while G (the stop moves to the N: B + the Wolk-kill) is positive at every grid point at the measured dwell (+$15.5k/day), D (R/W frequency ×2) is the largest unconditional win (+$99.7k/day), F (Wolk-kill alone) is dominated, and E (the shuttle, either variant) is exactly zero.** The sign of B/C flips **purely on the new stop's dwell**: 100% positive ≤50 s, 0% ≥90 s on the sem_wd grid (the all-arch figure stays 25% at ≥90 s = the dwell-invariant weekend signage channel). Latent demand (upper bound, f_new 0.5) adds ~$37M/yr to each of B/C/G and dominates their annuals.

**The verdict** (canonical grid point: dwell 120 s = the measured N level, wp 2, p_campus ×1, through-scale 1, VoT $10; + = helps served riders; per day; full tables in `reports/scenarios_report.txt` + the dictionary's Phase-4 known-good section):

| scenario | Δmin/day (sem_wd) | $/day (sem_wd) | $/day (weekend) | positivity across the grid (vot $10) | scenario-level (annual-avg) | ≈ $M/yr |
|---|---|---|---|---|---|---|
| **B** N stops at 8 St | −12,155 | −$2,026 | +$1,310 | sem 100/100/0/0 by dw (20/50/90/120 s); all-arch 25% @ ≥90 s = the weekend channel | +$71.3k/day (latent-dominated) | +$26.0 |
| **C** N lower-local | −40,037 | −$6,673 | +$2,014 | same shape, 3× larger | +$68.6k/day | +$25.0 |
| **D** R/W headway ×0.5 | +598,026 | +$99,671 | +$32,921 | 100% positive, all 432 rows (vot-agnostic) | +$71.9k/day (direct only) | +$26.3 |
| **E_as / E_rs** shuttle | 0 | 0 | 0 | 0 at every point | 0 | 0 |
| **F** Wolk-kill | −66,090 | −$11,015 | −$62,552 | 0% ≤50 s · 25–33% ≥90 s | −$24.1k/day | −$8.8 |
| **G** stop moves to the N | +93,180 | +$15,530 | +$3,367 | sem 33/100/100/100 by dw; all-arch 25/75/100/100 | +$87.9k/day | +$32.1 |

(student $/day @ canonical: B +55 · C −259 · D +1,380 · F −1,865 · G +127; corners @ vot $10: B +13,160…−14,720 min · C +64,994…−48,852 · G +120,072 · D +729,156 · F −631,407 min worst [−$105k, weekend dw 20 wp 3]; the through-scale ±20% and wp 1–3 corners move levels but never the verdict signs above.)

**The four findings:**
1. **B's dwell threshold.** The new stop's dwell is the whole ballgame: at the measured 120 s (2 min/trip on every limited N through the Union Sq stretch) the through-cost outweighs the 8 St-dest gain; keep the stop fast (≤50 s) and B is 100% grid-positive (sem_wd 100/100/0/0 across the dwell sweep). The lever to press is "N stops at 8 St **and dwells fast**" — not just "N stops at 8 St".
2. **G is the clean "move the stop" package** (the owner's Q2 reconfiguration lever): B + the Wolk-kill. The 2 min saved per R/W through 8 St exceeds B's through-cost → 100% grid-positive at the measured 120-s dwell (sem 33/100/100/100 across the dwell sweep) and the biggest annual (+$32.1M incl. latent). Session-26's "the Q sliver survives F" story is **retracted** — under the label filter (the rider-knowledge structure) F kills ALL labeled 8 St-dest service; G's win comes from the through-savings + the 8 St N, not the Q sliver.
3. **E is exactly zero** — even the 5-min all-season re-serviced shuttle never beats the 14th&Irving→door walk for 8 St-dest campus riders (the swap only fires when shuttle < wp×door-walk) → the session-11 verdict stands on the full grid: the shuttle is not the answer; the 8 St gap is a subway problem.
4. **F is dominated** — negative at ~100% of the grid (worst corner −$105k/day; 8 St-dest student stream −$1,865/day) — removing a stop that the 8 St label promises costs more than it saves.

**Also in the run:** the 8am lever (N 7.08 → **4.26** under B/C/G · R 3.92 → 1.96 and W 4.93 → 2.47 under D · Q 9.08 untouched · shuttle 10.00 as-is / 2.50 re-serviced) · the owner's commute (A 23.5 → D 21.6 / F 41.2 / B,C,G 23.5; MC08h p50 53.7 → 36.9 under D) · the **weekend signage-revelation** (100% of the rep-day weekend N already stops at 8 St → B/C weekend = riders learning it from the label, +$1,310/day B, reported with that caveat) · the **coverage limit** (23.7%/25.6% of rides structurally unserved in every scenario — the Herald/Penn name conflation; cancels in deltas; C recovers 50 shapes) · latent = an **upper bound** (f_new 0.5; the benefit is linear in f_new and the pre-fix build triple-counted the sweep — bug #13, fixed; the "annual $" for B/C/G is latent-dominated and should be read at the upper-bound tier).

**Engineering:** 12 bugs flushed across the first runs of the never-run pipeline — 8 first-run (Sessions 25–26) + #9 the quick-run meta crash + #10–12 display (showcase label-orientation, stale headline header, min-corner selection) + #13 the f_new latent double-count — **all in `run_scenarios.py` (1,012 lines) / `scenarios.py` (752 lines)**; **choice.py + corridor.py byte-identical** to the session-23 build; the self-test (base anchors + scenario-vs-hooked option equivalence) is the fidelity gate and has been green since (ok=True, 0 mismatches). Full run 425–489 s — iterating is cheap; the dictionary's simulation-gotchas section records the label filter, the dual key, the dead rule, the headway-override contract, and the grid-corner/latent traps.

**Next (in order):**
1. **Owner message** — the lever table, the commute numbers, the dwell-threshold story, the coverage caveat, the latent upper-bound framing, and the stone-wall question: does the dwell-threshold change which lever you'd press (a slow-dwell N-stop at 8 St flips B from loss to win; or G as the clean "move the stop" package — or D as the no-capital fallback)? Plus the two open owner facts: the actual Brooklyn complex (v1 default = 49 St) and which line they board.
2. **Phase-6 CBA inputs** — VoT by population; a proper capture model for the latent (logit; today's is the f_new upper bound); the in-year 2026 re-issue check on the scenario year; a pilot-design memo for NYU/MTA (the G package at a fast dwell, with D as the no-capital fallback).

*Learning thread (Sessions 24–27):* never-run-code bugs surfacing only at first execution (the quick-run smoke as the flush); a **byte-identity contract** (choice.py frozen; the self-test as the fidelity gate with a normalization for a dead rule) instead of patching a working engine; label-vs-service **as a rider-knowledge model** (the entrance label is the information structure — the single most surprising finding of the run); a weekend pattern that turns an intervention into a **signaling** effect; and the aggregation trap (a share swept as if it were a partition → silent 3× double-count — `groupby` keys must be checked against the semantics of every swept dimension).

---

## 8.8 Session 29: the owner's REAL origin + the MC contract fix (2026-11-03/04)

**Headline:** the silver stream now models the owner's **actual** commute — home **18th Ave & 72nd St, New Utrecht/Bay Ridge** (ZIP 11204; the v1 49 St/'Coney Island' placeholder was a name-vs-ID lookup error and is RETIRED) — as **two origin branches** (D @ 71 St, complex 64/GTFS B17, connector 6.8 min + N @ 18 Av, complex 74/GTFS N05, connector 7.9 min; both real stops in the 470 universe), door-to-door = connector + transit + final walk to the Silver Center door (2x rule; the v1 wp² walk double-count fixed), BEST = min across branches, 'today' = the D branch the owner actually rides. **Every canonical system result is unchanged** (B −12,155/−$2,026 sem_wd · C −40,037 · G +93,180 · D +598,026/+$99,671 · E 0 · F −66,090; latent/levers/showcase identical; self-tests ok=True, anchors_ok=True, 0 mismatches, no warnings) — the session touched exactly the personal stream + the MC path, nowhere else.

**Done:**
1. ✅ **Origin confirmed & implemented** (owner-approved): `riders.py` SILVER spec = the two-branch New Utrecht origin (the session-28 correction stands — the "synthetic origin" premise was a name-vs-ID lookup error; `resolve("64","71 St")→("C","64")`, `resolve("74","18 Av")→("C","74")`); demand unchanged (982,968 cells) — only the stream shape changed.
2. ✅ **Five diagnostic corridor builds** (~5 min each) nailed the mechanism: dir0 = NORTHBOUND (the owner's direction; the anchors are correct-direction); the 4 local-sliver N dir-0 trips (106–109) = **late-night local runs (22:13–23:59)**, 3 of 4 with round-trip sequences; the new-stop 18Av→8st running borrow = **42.29 min** = the mean over those 4 night-local samples (their 18Av→canal span 38.5 vs the daytime limited pool 30.1 → the "limited counterfactual == local" assumption breaks by ~10 min; the true local canal→8st hop is 2.54 min, n=4 — session 28's "12.2 min" was a mislabeled run-time GAP). See dictionary gotcha #9.
3. ✅ **choice.py bug #14** (the one freeze-break; corridor.py stays frozen): the v1 `_segment_draws` wait form (`override if hooks else measured`) sent any hooked model with an UNOVERRIDDEN key straight to the 60-min uniform fallback → every silver MC wait inflated ~30 min (row A MC p50 119.3 vs analytic 65.9; zero-walk median 49.0 is the sane baseline). Fixed: measured sample first, override replaces only where present, fallback only for truly-unsampled keys. Analytic paths were never affected (the analytic `headway()` already had the right fallback).
4. ✅ **MC-describes-analytic-best** (`run_scenarios.py`): the silver MC block now feeds the LAYER's analytic-best option directly into `mref.mc_cost` instead of re-deriving via `mref.choose` — choice.py's same-route-transfer skip is dead code (gotcha #4), so the hooked model also offers **phantom same-route transfers** (N→N@canal under B, 4.5 min cheaper than the layer best) whose 2nd leg (the 4-trip night sliver) has zero 8am/5pm samples → MC None → **row B silently lost its MC line in run 6**; run 7 restores it (≈ row A).
5. ✅ **Anchors + self-test**: 49 St silver anchors (17.88/25.49) reproduced, then retired; new per-branch anchors **silverD_w4 53.21** (8st/14st UNSERVED for the D — the w4 node base stops exclude the 8/6 Av W4 platform stops, dictionary gotcha #7) · **silverN_8st 50.14** (xfer N→R@canal) · **silverN_14st 55.35** (direct); per-branch None-assertions + per-branch showcase cells.
6. ✅ **Docs** (dictionary: choice-smoke rewrite, owner-commute bullet, gotchas #7–9, bug #14; this section) + **run 7** full verification (~395 s): self-tests ok=True/anchors_ok=True/0 mismatches; row B's MC restored; all other rows + the canonical results identical.

**The owner's commute (run 7, 120 s dwell, wp 2, weekday 8am; door-to-door incl. connectors):**

| scen | D 71 St | N 18 Av | BEST | MC 8am (p50/p90) |
|---|---|---|---|---|
| A | 66.8 (w4 direct) | 65.9 (8st, xfer N→R@canal) | **N 65.9** | 64.8 / 70.8 |
| B | 66.8 | 65.9 (xfer; direct 68.0) | **N 65.9** | ≈64.8 / 70.8 (restored by #4) |
| C | 66.8 | 68.0 (direct) | **D 66.8** | 68.3 / 73.5 |
| D | 66.8 | 64.0 (xfer) | **N 64.0** | 63.0 / 67.6 |
| E_as / E_rs | = A | = A | **N 65.9** | 64.8 / 70.8 |
| F | 66.8 | 71.1 (14st direct) | **D 66.8** | 68.3 / 73.5 |
| G | 66.8 | 68.0 (direct) | **D 66.8** | 68.3 / 73.5 |

**Caveats (locked for the report):** 1) C/G's "D is your best" and B's "transfer beats direct by 2 min" rest on the **n=4 late-night local pool** (gotcha #9) — under a daytime-pattern counterfactual (≈34.6 borrow) the direct N ≈ 60.4 and wins everything; present the canonical numbers WITH the sensitivity. 2) C's 18Av→canal +3.9 min is a round-trip-sequence artifact in `_span_newstops` (3 of 4 local trips) — documented, not code-fixed (the canonical A–G stand). 3) The D branch cannot express a W4→W/R transfer in any scenario (node base-stop pruning — gotcha #7); the owner walks from W 4 St, so it doesn't change his story. 4) choice.py is no longer byte-identical to the session-23 build (documented bug #14; the self-test is the contract gate).

**Next (in order):** 1) **Owner validation** — the model says even TODAY the N (18 Av → transfer R @ Canal, 65.9) is ~1 min faster than the D the owner actually rides (66.8), and D (R/W frequency ×2) widens that to ~3 min: does that match lived experience (do you ever actually take the N)? If not, that's a decision-friction signal the model doesn't capture (habit/comfort/fare) — the C/G story should then be locked to "you'd keep riding the D". 2) **The one data point that could flip the story**: daytime-pattern samples of a true local 18Av→8st run (the 2026 re-plan year, or the W as a local proxy) would replace the n=4 night pool in the counterfactual. 3) **Phase-6 CBA inputs** (carried from §8.7): VoT by population; a logit capture model for the latent (today's f_new is an upper bound); the in-year 2026 re-issue check; the pilot-design memo for NYU/MTA (G package at a fast dwell, D as the no-capital fallback).

*Learning thread (Session 29):* five fast diagnostic builds as instruments (each ~95 s — the mechanism was nailed without touching the canonical engine); the small-sample trap (an n=4 pool masquerading as a running-time model, and a run-time GAP mislabeled as a hop by a diagnostic); dead code resurfacing through the MC path (a never-firing skip rule becomes a phantom option that silently eats a whole report row); and the discipline of **documenting, not fixing** (the canonical numbers stand; the sensitivity goes in the report, the gotcha in the dictionary — the engine is not touched for a number you've already flagged as n=4).

---

## 8.9 Sessions 33–34: the night-bias re-baseline, a silent-no-op bug hunt, and the 33.9-min canonical (2026-11-16/17)

**Headline:** the owner-approved re-baseline of B/C/G's 8st rides is now **real and canonical** — `--n8st-variant ctf` prices the 18Av→8st direct N at **33.94 min** (≈ the owner's own ~33-min estimate; the measured all-day counterfactual, not the 4-trip 10pm sliver's 42.29), with the measured weekend local (36.35) as the sensitivity variant. The session-33 build turned out to be a **silent no-op** (two direction bugs + a units misread); session 34 found, fixed, and verified it — **204 weekday-dir0 segments re-baselined, zero residuals, A/D/E/F bit-identical, all anchors hold, three full runs green** (ctf 388 s · weekend 414 s · raw 438 s; self-tests ok=True, anchors_ok=True, 0 mismatches on all). **The sliver is pair-specific, not uniform**: slower on long Brooklyn→8st runs (−8.35) but faster on adjacent 8st/prince blocks and the through-blocks (+0.5–1.4) — so the re-baseline moves B/C/G welfare in BOTH directions, and the verdicts survived it: **G still wins (≈$31.0M/yr ctf incl. latent upper bound, 100% grid-positive at the measured dwell), B/C still net captured losses, D still the largest unconditional lever, F still dominated.** The owner's personal story got stronger: direct N **49.0 min door-to-door** (was 53.7 with the canal transfer) vs today 54.2 — **5.2 min better** (2.8 min even on the conservative weekend variant).

**Done:**
1. ✅ **Session 33 (owner green light):** `--n8st-variant {ctf, weekend, raw}` in `run_scenarios.py` + `_rebaseline_night_bias`/`_ctf_source`/`_canal_dwell` in `scenarios.py`; the silver stream switched to **wp=1 clock-time** (door-to-door at face value; the 2× rule is system-welfare valuation, not a personal clock) and is kept **separate** from the wp-2 welfare grid (owner rule); meta records every replacement (`n8_rebaseline: a/b/far/near/n/old/new/src`).
2. ✅ **Session 34 — the bug (found, root-caused, fixed):** (a) the session-33 local-sample check hardcoded the pattern station as the DESTINATION → the far→8st segments (120 of them) silently failed the pos-gate and were never even WARNed; (b) `_ctf_source(far, near)` queried the REVERSE direction → 84 WARNs; (c) a session-32 probe's `/60` printed HOURS that were misread as a ~0-min canal "pass-through" — the planning file publishes a full 1–2 min N canal dwell, so the composite's dwell term = the LOCAL-population median (1.0 min) — that moved the headline from 33.0 to **33.94**. Fix: every step uses the segment's OWN travel order (a before b, the `_build_n_segments` invariant); the composite is gated to 8st/prince destinations (8st→far-north never runs through canal — the R/W chain is its only source). Verification probe: **204 segments replaced on weekday dir0** (206 pools − 2 same-station hops), 0 elsewhere, **zero WARNs**, source mix R-weekday n=119/118/117 · W-weekday n=88 · composite n=102/limited + 1.0 + R n=119.
3. ✅ **Three full runs + safety discipline:** ctf (canonical, now in `reports/` + `data/processed/`), weekend (sensitivity), raw (the exact pre-S33 world — its report diffs from the 2026-11-02 backup ONLY in the header, the wp-1 silver section, and the caveats: all welfare identical). The weekend-archetype rows are bit-identical across variants (the re-baseline is a no-op on the weekend layer by construction: n_loc=213 > 12).
4. ✅ **The OD-level decomposition (the new verification instrument):** a per-shape diff of the full ctf vs raw best-cost surfaces (12 option passes, 48,624 weekday shapes) — B/C/G's headline deltas reproduce to **0.1 min** (B: 6,398.9 vs the report's 6,399.0). Top movers: 8st/PRINCE-ORIGIN → north-dest direct-N shapes (8st→times 934 riders, +0.57 min each; times→8st 828; prince→times 469…) + Manhattan-adjacent 8st-dest shapes (C:9→8st 333, C:3/4/C:2/C:1→8st…) + the N through-shapes whose route crosses the re-priced 8st→far blocks; offset by the Brooklyn alighters (C:71/72→8st, −6 to −7 min each, ~30 riders). A/D/F: max |Δ| = 0.000000 per shape.
5. ✅ **The 10pm 0.92-min mystery resolved (one probe, trip-by-trip):** the 4 10pm locals publish a **0.83-min prince dwell** (vs the R's bimodal 1.17/1.67) + a 0.67–1.17 run — a real night-schedule value, NOT GTFS corruption; the ctf re-baseline to the R's all-day 1.53 is the correct response (dictionary gotchas #10–#13, incl. the C:602/607 structure collision — complex 602 is named "34 St-Herald Sq" in the entrances file, "14 St-Union Sq" in the OD datasets, and is never emitted).
6. ✅ **Docs + caveat:** `DATA_DICTIONARY.md` (new Phase-4 session-33/34 canonical section; gotchas #10–#17; the 2026-11-02 section marked superseded-for-B/C/G) + `run_scenarios.py` caveat updated (33.9, pair-specific, 204 segments). This section.

**The numbers (canonical = ctf; dw 120 s, wp 2, p_campus ×1, scale 1, VoT $10; sem_wd; + = helps served riders):**

| scenario | min/day raw (pre-S33) | $/day raw | min/day **ctf** | $/day **ctf** | min/day weekend | $/day weekend | annual $ (ctf, incl. latent upper bound) |
|---|---|---|---|---|---|---|---|
| **B** N stops at 8 St | −12,155 | −$2,026 | **−18,554** | **−$3,092** | −12,921 | −$2,154 | ≈ +$25.4M (latent-only carrier) |
| **C** N lower-local | −40,037 | −$6,673 | **−51,468** | **−$8,578** | −39,476 | −$6,579 | ≈ +$24.2M (latent-only carrier) |
| **D** R/W headway ×0.5 | +598,026 | +$99,671 | unchanged | unchanged | unchanged | unchanged | ≈ +$26.3M (direct only) |
| **E_as / E_rs** shuttle | 0 | 0 | unchanged | 0 | unchanged | 0 | 0 |
| **F** Wolk-kill | −66,090 | −$11,015 | unchanged | unchanged | unchanged | unchanged | ≈ −$8.8M |
| **G** stop moves to the N | +93,180 | +$15,530 | **+79,485** | **+$13,248** | +92,804 | +$15,467 | **≈ +$31.0M (weekend ≈ $32.1M; captured-only +$3.4M)** |

The 18Av→8st ride: **42.29 (raw) → 33.94 (ctf) → 36.35 (weekend)**. Dwell-sweep positivity (vot $10, all corners; by dw 20/50/90/120): B sem **100/0/0/0** (raw 100/100/0/0) · C 100/100/0/0 (invariant) · G sem **0/100/100/100** (raw 33/100/100/100) · B/C weekend 100×4 (invariant) · G weekend 0/0/100/100 (invariant) — the ctf-vs-weekend spread moves G's total by ~$1.1M/yr (~3.5%): **variant-robust verdicts**. Owner door-to-door (wp=1, weekday): A 53.7 best / 54.2 today (MC08h p50 52.6, p90 58.6) · **B/C/G 49.0 direct** (5.2 min better than today; weekend 51.4) · D 51.8 · F 54.2. Model 54.2 vs observed ~60: identified (his ≥8-min walks vs 6.8/7.9 modeled; observed day ≈ MC p90; published-service optimism), **not force-matched**.

**Next (in order):** 1) **Owner-facing report** — the calibration verdict, the 33.94-vs-36.35 story, the pair-specific bias (cutting both ways), the new B/C/G + annuals, what's unchanged, and the sharp question (candidates: winter B8 personal variant · Act Two latent-ML · system-wide express/local reconfiguration · the L-train-X-post analogue). 2) Carried: Phase-6 CBA inputs (VoT by population; logit capture for the latent; in-year 2026 re-issue check; pilot-design memo — G at a fast dwell, D as the no-capital fallback).

*Learning thread (Sessions 33–34):* the **silent no-op** as the most expensive failure mode (a `continue`-heavy rebaseline loop that "ran fine" with 84 WARNs that everyone assumed meant "no night slivers here" — the fix demanded a direction audit of every index, not a value audit); **units as a hidden state** (minutes-of-day matrices; a /60 that printed hours that *looked* plausible); the small-sample bias as a **vector, not a scalar** (one n=4 sliver biased two ways across segment pairs — re-baseline per segment, then prove the aggregate delta decomposes exactly, which became the new verification habit: no headline number ships without a per-shape decomposition that reproduces it); and the **variant as an uncertainty quantifier** (ctf vs weekend vs raw as a 3-point spread instead of one point estimate — the cheapest honest confidence interval the measured world offers).

---

## 8.10 Sessions 36–39: Act Two, Part One — the L mirror (Wolk reproduction through the 8st machine; 2026-11-21..26)

**Headline (a sign-flipped negative finding):** we reproduced Wolk's stopthestop.com **3rd-Ave L case** through our own measured-data machine — the 2026 L service world (466 wd / 892 we rep-day trips; 4.0-min headways; the planning file's own published dwells), the 2026 L OD (70 dates, 267,646 L riders/day), a 24-station walk matrix, and the Wolk-style expected-cost engine (A/B/C1/2/3/5/D/G × 4 archetypes × wp 1/2/3 × dwell 20/50/90/120 s). **At the MTA's own published 50 s dwell, removing 3 Av is a NET LOSS: through riders (32,937/day) save 50 s each = +457 h/day, but displaced 3av-endpoint riders (5,290/day) add ~8.8 min each (4.4 min real — matching Wolk's own 4.5) = −774 h/day → net −317 h/day = −$3,167/day sem_wd ≈ −$1.05M/yr all-arch, negative in all 4 archetypes.** The sign flips to a gain only at assumed dwell ≥ ~80 s (wp 2) or wp ≤ ~1.4 — the region Wolk's 39/40 win depends on, and which the MTA's published file does not support. Wolk's headline gain stands on his **full-network population** (177k through / 11k displaced vs our 32.9k / 5.3k single-line lower bound); the per-rider mechanics match within ~8%. **On the 24-stop sweep, NONE of the 24 L removals is net-positive at the measured dwell** (most costly: bedford −$71,043/day; least: grand −$878; bdjunction $0.00 = the defect-#3 data-gap artifact, not a proof) — the L is a healthy 4-min-headway / 50-s-dwell line where Wolk-style surgery mostly hurts. Engineering: **MTA source defect #3** (the 2026 planning file contains ZERO L22/Broadway-Junction rows for the L → ghost-station semantics, documented as an upper-bound bias) + a **session-39 sign-convention inversion** (the session-38 build emitted the opposite welfare sign; the handoff's "+$1.05M/yr gain" was a misread — see gotchas).

**Done:**
1. ✅ **OD pull + the complex-id trap (sessions 36–37):** `od_2026_l_oadata.csv` (13.72M rows; the star-slice over the 24 L complexes + 5 pre-correction BMT-adjacent ids — every L↔L flow present) + `od_2026_l_supp_oadata.csv` (1.75M; the 618/629-anchored non-L partner flows the star-slice missed; 136,646-key overlap bit-identical; 900/4 internal dup rows = puller resume artifacts, deduped). Discovered the **complex-id trap**: the OD dataset and the entrances dataset use DIFFERENT complex numbering that diverges at shared stations (602/607 swapped; 26/71/99 are BMT, not the L's) — the L's real OD complexes are 618/601/602/629/630/621 + the 18 L-only ids (source of truth: `L_NODE_COMPLEX` in corridor_l.py + the module docstring).
2. ✅ **Corridor + walk + demand (session 37):** `corridor_l.py` (CorridorL: 24 nodes L01..L29 — the 5 removed station codes absent from Oct-2026 GTFS — rep days Wed 03/04 + Sat 03/07 + Sun 03/08; pattern census = 100% all-call both day types; keymats; dwells incl. the `wolk_dwell_test` block: 3av has NO published dwell → line-level 60/90 s median capped at the Wolk 50 s standard) + `build_walk_graph_l.py` (the 24×24 OSM walk matrix, fully finite after the island repair: 14st/lorimer/bdjunction each +10 street nodes) + `riders_l.py` (the demand surface: **measured 2026 months as archetypes** — sem_wd 2026-09 / break 2026-01 / summer 2026-07 / all-20 weekend dates — no seasonality proxy; kind L/ctx; super_bound flag on the 6 merged complexes). Demand: 2,152 (pair,archetype) cells / 267,646 riders/day; **3av = 11,890 sem_wd ≈ Wolk's 11k ✓**; 14st super 162,045 (all-line upper bound).
3. ✅ **The engine + first green run (session 38):** `scenarios_l.py` — vectorized Wolk-style option accounting (direct / alight-x / board-x over 24 stations; killed endpoints forced onto the walk bridge; through vs displaced decomposition; the 8st welfare rule; the 24-stop removal sweep). 5 first-run bugs flushed (a /60 dwell unit bug that shrank syntheses 60×; three numpy-broadcast shape traps; a node↔complex iteration swap that zeroed all usages; a dict-vs-array dwell read). **MTA defect #3 found**: the 2026 planning file has ZERO L22 rows for L (L05 = 90,846; the 23 present stops match the Oct-2026 renumbering) → bdjunction is a **ghost station** (inf rides/headways, 0 dwell, walk-bridge service for 42 cells / 2,012 riders/day ≈ 2.7%; its removal = exactly $0.00 = a data-gap artifact, documented upper-bound direction).
4. ✅ **Session-39 — self-check, meta, and the sign inversion:** the self-check (under A, direct must be best) masks the 42 no-direct ghost cells and now reads **OK on both day types** (max violation 0.0000 min over 496 checked cells); meta carries the 4 provenance notes (sign convention, b_unserved_62, defect #3, the measured≡50s grid note) + the all-archetype annualized B per dwell point. **The sign convention was inverted to the 8st rule** (delta = best(A) − best(scen); positive = helps): the session-38 build emitted scen − A, and the session-38 handoff's "removing 3 Av is a net gain of ~$1.05M/yr at the measured 50 s dwell" is **wrong** — it is a loss (see the gotchas). `wolk_repro`'s net_hours is now the signed sum (through +, displaced −). All results re-verified; the pre-inversion session-38 run is preserved in the log.
5. ✅ **The Wolk gap, decomposed:** his 177k through / 11k displaced / net +1,824 h/day (≈ $18.2k/day) vs our 32,937 / 5,290 / net −317 h/day. Per rider: his through-save 0.90 min vs ours 0.83 (at 50 s); his displaced-walk 4.5 min real vs ours 4.39 — **mechanics match within ~8%; the gap is the population** (his full-network RAPTOR includes multi-line origins/destinations; ours is the single-line lower bound, with super-complex cells inflating toward his). The displaced/through ratio is his 0.062 vs ours 0.16 — the L's 3av sits between two ~400-m station hops, so its endpoint population is a larger share of its through population than Wolk's 3rd Ave.
6. ✅ **Docs + commit** (this session): DATA_DICTIONARY L sections (raw/processed/known-good/gotchas) + this section; `choice.py` parameterization stays byte-identity-verified against the frozen 8st build (session 38); `logs/` untracked per convention.

**The numbers (8st sign: positive = helps riders; wp 2, VoT $10, sem_wd $/day):**

| B (skip 3 Av) | 20 s | **50 s (measured)** | 90 s | 120 s |
|---|---|---|---|---|
| sem_wd | −$6,307 | **−$3,167 (a loss)** | +$1,019 | +$4,159 |
| all-arch annual | −$2.04M/yr | **−$1.05M/yr** | +$0.26M/yr | +$1.25M/yr |

Zero-crossings: **dw ≈ 80 s @ wp 2** · ≈ 42 s @ wp 1 (small gain +$752 at 50 s) · just above 120 s @ wp 3. The through-save is linear in dwell (32,937 riders × dw); the displaced cost is walk-dominated (wp-scaled; it shrinks slightly with dw because some displaced riders optimally ride past the killed stop and walk back — an expected-cost artifact, documented). **C-sweeps** (skip the k least-used stops, measured dwell): C1 −$3.4k → C5 −$40k (the least-used stops are the small ones — their removal costs the displaced riders, never the through savings). **D (headway ×2)** −$25,097 (149k min/day of added waiting) · **G (B+D)** −$20.9k at 120 s. **24-stop removal ranking (ascending cost):** bedford −$71,043 (most-used, 20,352/day) · 1av −25,081 · myrtle −23,407 · 6av −20,454 · 14st −20,299 · 8av −20,083 · canarsie −15,143 · … · **3av −3,167** · … · grand −878 · bdjunction **$0.00** (defect-#3 artifact).

**Next (in order):** 1) **Act Two, Part Two — latent-ML** (owner-approved): DID per OD cell on the 3-year targets panel (od_2025 84 d + od_2026 56→70 d × 424 complexes; v1 treatment = the July-2026 W-monster re-plan, sought in the FULL panel — dictionary gotcha #17, not the 4 8st complexes); features = current best cost (the choice model on the pre-change world), Δcost, distance, hour, day class, archetype, pre-ridership; linear → gradient boosting → hierarchical Bayes; temporal holdout; ranges, not points. This is the "does service change actually move measured ridership" test that the A–G simulation assumes away. 2) The owner-facing report (8st Act One + the L mirror together: the stop that should exist vs the stops that should not — the Wolk case, honestly killed).

*Learning thread (Sessions 36–39):* the **sign convention as hidden state** — the most expensive bug in this act was not in the code but in the HANDOFF: a vectorized engine that silently emits the opposite welfare sign from the project convention, and a summary doc that read its "+$1.05M" as a gain (the same bug class as the /60 units trap: a number that looks plausible, with the direction wrong — the fix was to make the convention explicit in the meta + the dict, not to re-check by hand). Then **ghost-station semantics** (inf/0 primitives + a fully-finite walk matrix = a station that exists on paper but not in the service world; its removal ranks $0 and must never be read as "free"), **the complex-id trap** (two MTA files, one physical station, two numbers — 602 means different things in each), **single-line vs full-network OD** (Wolk's case wins on a population ours cannot see — a reproduction that matches per-rider mechanics while flipping the verdict is a finding, not a failure), and **the numpy broadcast traps** (1-D fancy indices only; shape asserts in every vectorized engine — the 5 bugs of session 38 all came from this family).

---

## 8.11 Act Two, Part Two — latent-ML: measuring the mid-2026 re-plan's ridership response (2026-11-27/28)

> ⚠️ **Superseded by §8.12** — the "re-plan" treated here was not a service change; the estimates in this section are placebo comparisons.

**Headline (an honest bound, not a pin):** v1 of the latent-ML step — the owner-green-litted "L mirror then latent-ML" — is built and run. It measures the MTA's **mid-2026 Broadway re-plan** (the only genuine service change inside our 3-year OD window) via a difference-in-differences on **3 years of measured origin-destination data** (34 weekly chunks, 3,370 station-pair cells, 114,278 cell-weeks; the full 424-complex partner universe), across a 3-family model ladder (TWFE-OLS → gradient-boosting counterfactual → hierarchical Bayes). **The re-plan shows a small NEGATIVE-TO-NEUTRAL ridership response at 8 St / 14 St / Canal vs the untouched 6-line W 4 St control (−2% to −5% vs the control, depending on spec), and that effect CANNOT be attributed to the re-plan with confidence** — the 2024 placebo year (no re-plan) shows a point estimate of the same magnitude (the differential NYU-semester seasonality confound survives). The weekday/weekend split (stage 2) adds: a +13.8% weekend 2026 TE that is **also unattributable** (the 2025 Sep/Oct weekend placebo is +10.7% with no re-plan; the two placebo years disagree with each other = chunk-luck in the 2-day weekend sample). **What v1 CAN do: bound the seconder-order effect (it never exceeds the placebo magnitudes in either day class). What v1 CANNOT do: pin it — because by construction it is seconder-order** (the W was already all-local at 8 St/14 St/Canal pre-re-plan; what changed at those stops is trip times, the express 23/28/34 Herald-Sq detour, and the terminus mix — not the stop itself). That is exactly why the approved v2 star-slice exists: it measures the re-plan's **first-order add-service** response at the stops the re-plan actually changed (Court St, the 3rd Av/Sea Beach tail, the 5 Av/LEX corridor, the new Astoria arm) — the real-world empirical anchor for the 8st sim's assumed `f_new = 0.5`.

**The dataset mechanism discovered (read before planning ANY future OD window):** the MTA OD datasets (28vm-gjqr + siblings) publish **ONE 7-day window per calendar month** — specifically the **first full Monday-anchored week** of the month — with a **~8-week publication lag**. A pull on 2026-10-17 sees data only through 08/03–09 (why the 2026 file ended 08/09 and why the 05/17 OD check was unrunnable); on 2026-11-28 the 09/07–13 + 10/05–11 chunks ARE published. Consequences: the "current month" is never in OD for ~2 months; a 3-year panel = 12+12+10 = **34 chunks**; the 2024/2025/2026 OD are **separate per-year dataset editions** (`jsu2-fbtj` / `y2qv-fytt` / `28vm-gjqr`) with independent publication schedules. The live probe 2026-11-27 found 2026-09 + 2026-10 chunks published → the extension pull (`od_2026_targets_ext_oadata.csv`, 761,354 rows / 14 dates, 50–59k rows/day — steady vs earlier months) completed and is in the v1 panel.

**The monster, decoded from the Oct-2026 live GTFS** (`gtfs_supplemented/` + `gtfs_subway/`, route-variant census over every trip's stop sequence): the dictionary's "44-stop monster W" label was imprecise — **97.2% of the W's 1,423 feed trips are a 23-stop Whitehall↔Astoria-Ditmars route** (via 8 St/14 St/Canal all-local + express 23/28/34–Herald Sq + Times Sq + the 5 Av/59 → 5 Av-LEX corridor + QP + the 39 Av/36 Av/Broadway/30 Av east-Astoria arm), with 16× 35-stop (extended to Bay Pkwy) and only 23× the full 86 St–Murdock/Sea-Beach 44-stop monster. Pre-re-plan W was the 24-stop **west** Astoria-Arm↔Whitehall route (the re-plan swaps the arm, adds the LEX/5Av corridor + express 23/28/34, keeps all Broadway locals). The Socrata 2026 file's ver-22 re-issue (06/22–07/10) was the SAME 24-stop route (100% 8 St calls, same paths) — **not** the monster; the monster is a post-07/16 event confirmed only in the Oct-2026 live GTFS. **R: 80% of 3,284 feed trips = a 45-stop Forest Hills↔Bay Ridge-95 route via 3rd Av/Court St/Sea Beach** (the 4th Av R path is gone); 6% are 17-stop Whitehall↔86 St short-turns; **no pure Whitehall-terminus R remains**. All anchor complexes resolved GTFS stop → entrances `Complex ID` → OD complex (the full table is in DATA_DICTIONARY §"Act Two latent-ML"), including the documented **602-vs-607 14 St–Union Sq conflict** (OD file = 602; the entrances resolver maps R20→607 — OD wins for OD pulls; the star jobs carry BOTH ids to be safe) and the **86 St six-way split** (79/38/158/311/397/476 by line — never use "86 St" as a single unit).

**v1 (built + run, `src/analysis/latent_ml_v1.py`):** treatment = cell with ≥1 endpoint in {16 8 St, 602 14 St, 623 Canal} (2,532 cells; the W-served Broadway complexes whose service changed); control = cells whose only anchor is 167 W 4 St (6-line, untouched — the W's change is west of it). Post = Sep+Oct 2026 chunks (the monster certainly in effect); Aug 2026 = sensitivity (the effective date is unknown, 07/16–08/03). Placebos = 2024/2025 Sep+Oct (same months, pre-re-plan). Results (log-riders, v1 report):

| spec | TE | 95% range | read |
|---|---|---|---|
| TWFE, Sep+Oct 2026 | −0.021 | −0.078 … +0.036 | ns |
| TWFE, Aug+Sep+Oct | −0.051 | −0.098 … −0.003 | sig (negative) |
| placebo 2024 Sep/Oct | −0.035 | −0.095 … +0.026 | ns — **same magnitude as the 2026 est.** ⚠️ |
| placebo 2025 Sep/Oct | +0.019 | −0.042 … +0.079 | ≈0 ✓ |
| GBM counterfactual (sklearn HGB) | −0.024 | −0.032 … −0.015 (bootstrap) | sig, tight |

Residual R² ≈ 0.98 (cell FEs absorb levels; the TE is the within-cell residual gap). **Honest read:** a small negative-to-neutral response, consistent with the design expectation (W already served those stops; ridership roughly held, edging down), NOT attributable to the re-plan (the 2024 placebo twin). Bounds only.

**Stage 2 (built 2026-11-27/28, `src/analysis/latent_ml_hier.py`; dow split DONE, hierarchical DONE — run 3, arviz-verified):**
- **(A) weekday/weekend split** (re-aggregated raw with a `day_of_week` filter — the v1 panel had dropped it): weekday main −0.039 [−0.096, +0.018] ns, 2024 placebo −0.041 (same magnitude → unattributable); **weekend main +0.138 [+0.081, +0.195] strongly positive — but the 2025 weekend placebo is +0.107 [+0.046, +0.168] with NO re-plan**, and the 2024 weekend placebo is −0.021. The placebos disagree with each other: the 2-day weekend chunk is chunk-lucky/unstable. **Verdict: the N-weekend 87%→100%-local hypothesis does not show up as an attributable ridership change in the measured OD** — the positive weekend 2026 TE is most parsimoniously the same differential fall-semester/weekend seasonality (NYU's term + the autumn travel peak) that the placebos exhibit. The dow split fails to rescue attribution in either day class.
- **(B) hierarchical Bayes (pymc 5.28.5, non-centered; run 3 = canonical trace, arviz-verified):** partially-pooled treatment effects by partner-borough family (the treated cell's non-anchor endpoint's borough: Brooklyn 31.8k / Manhattan 24.1k / Queens 15.9k / Bronx 13.9k cell-weeks + midtown 204); random cell (3,370-d) + week (34-d) FEs; outcome = log1p on the v1 scale so the TE stays comparable across the ladder. Run 3 (2×500 draws, 791 s; divergences unrecorded — `compute_stats=False`): **pooled τ₀ = −0.0222 [−0.046, +0.0025]** — lands ~0.1pp from the v1 TWFE −0.021 (the two ML families agree); family τ: B −0.0139 · Bx −0.0353 (most negative = far-Brooklyn partners) · M −0.0220 · Q −0.0196 · midtown −0.0167 (all within v1's ranges); tausig 0.0171 (weak pooling). **Convergence verified with arviz rank-rhat (the authority — pymc's own in-sample method): τ₀ = 0.9994, max family τ = 1.0073, both < 1.01 → the posterior is VALID; no resample.** The first script version's hand-rolled rhat had an axis/denominator bug (reported 22.3 for this same posterior and wrongly gated it behind the fallback — gotchas #11/#12); the report was regenerated via `--from-trace` in 168 s. The per-family fixed-TE run is now ALWAYS reported as the no-pooling ladder cross-check (B −0.0124 · Bx −0.0414 · M −0.0231 · Q −0.0189 · midtown +0.0364 — all consistent with v1).

**v2 (fired this session, data IN FLIGHT):** two star-slice pulls around the re-plan's changed service — `od_2026_star_w` (27 unique anchors: 13 W-new {Ditmars, Astoria Blvd, Broadway(7Av), 36 Av, 39 Av-DK, 5 Av/59, 57-7Av, 49 St, 28 St, 23 St, 34 St-Herald(607), Times Sq(611), Lex-59(613)} + the removed west-Arm 86 St(79) + 16 controls {30 Av, 8 St, 17, 20, 22, W 4 St(167), 34 St-Penn(318), Rector(329), QP(461), 14 St(602), Chambers(624), Whitehall(635)} — 607/611/613 sit in BOTH the W-new and control lists; classification happens in v2, not the pull) and `od_2026_star_r` (35 anchors: the 16 R-new 3rd Av/Sea Beach tail {DeKalb … Bay Ridge-95, 4 Av-9, Atlantic Av, Borough Hall/Court St, Jay St} + 6 R-Queens controls + 13 controls incl. the 86 St splits + 16/17/20/22/602/167/623/635/79), 2026 months 1–10, one 7-day chunk each. When the data lands: dedupe the W/R overlap on (date, hour, origin, dest) keep-first, then the SAME 3-family ladder + placebo years + Aug sensitivity + dow split, with **first-order** treatment sets (new-service complexes = treated; unchanged Broadway-local + R-Queens + W4 = control). **Deliverable: a measured add-service elasticity to put against the 8st sim's f_new = 0.5 assumption** — the "does service change actually move measured ridership" test the A–G simulation assumes away.

**v2 design (locked 2026-11-29; `src/analysis/latent_ml_v2.py`):** DID on the star-slice panel — cell = (origin complex, dest complex) × 10 monthly 7-day chunks (the dataset mechanism) × year; outcome = log1p(Σ riders); FEs = cell + chunk (Frisch-Waugh alternating demeaning; naive + cell-cluster-robust SEs) + an HGB counterfactual (fit pre, predict post, cell bootstrap). Classification per side: **W-treated** 13 {1, 2, 4, 5, 6, 8, 9, 10, 13, 14, 607 34 St-Herald, 611 Times Sq, 613 Lex-59} · **W-removed** {79 86 St(N)} as its own consistency arm · **W-control** 13 {3, 16, 17, 20, 22, 167, 318, 329, 461, 602, 623, 624, 635} · **R-treated** the 16 R-new tail · **R-control** 19 {6 Queens, 8 Manhattan, 86 St splits incl. 79}; 607/611/613 exist only in the W file. **Owner-rule buckets**: B1 = {607, 611, 613} "extra line pattern at an already-served mid-corridor stop" = THE 8st analog (primary for the rule) · B2 = the W corridor adds {8, 9, 10, 13, 14, 4, 5, 6} · B3 = the east-arm ends {1, 2} · B4 = the R tail (16) · B5 = the pure add {620 Borough Hall} · pooled treated (secondary headline) · cross-side pooled W+R (dedupe keep-first on the shared control complexes). **Spec set**: main post = {Sep, Oct} (safe under every candidate effective date) · sensitivities {Aug, Sep, Oct} + {Jul–Oct} (the Jul/Aug chunks straddle the unknown eff. date) · fake-post = {May, Jun} vs {Jan–Apr} restricted sample · **fake-treatment = the control cells SPLIT into two pseudo-arms within the control-only sample** (a control-vs-all-others run would merely be the sign-flipped main estimate — its implicit comparator IS the treated arm) · weekday-only 5-day chunks (the fall-semester robustness row) · the **2025 twins** carry all specs (no re-plan in 2025 → must land ≈0). **The owner's 3-band decision rule (2026-11-29, verbatim)**: ≤10% → drop the ~$31M G bound (the case = time savings only) · 10–25% → f_new = 0.5 is an aggressive ceiling, scale G down, combine modest induced demand + time savings · ≥25% → G stands, latent-demand = clear "yes" (owner intuition: "riders there already have alternatives, so I'd expect more mode-shifting than massive net-new demand"). Absent/incomplete source files render their sections PENDING; the script is re-runnable as each lands.

**The stack (owner left the ML choice to the agent; decided by constraint, reported as RANGES not points):** ① TWFE-OLS via numpy LSDV (zero deps; cell + week FEs exact) ② sklearn `HistGradientBoostingRegressor` counterfactual (fit on pre-period, TE = treated−control residual gap, 400-iter cell bootstrap — **xgboost/LightGBM are uninstallable here**: they need Homebrew's libomp and brew is absent) ③ pymc 5.28.5 hierarchical Bayes (non-centered; health gate = arviz rank-rhat on the DECISION quantities only — τ₀ + family τ ≤ 1.01; the 3,370-d cell FE's per-element rhat is reported as a caveat, never a fail trigger; the per-family fixed-TE run is always reported as the no-pooling cross-check and is the fallback if the gate trips). All three report 95% ranges; the headline is the BAND, never a point.

**Status (2026-11-29 17:45):** stage 2 DONE (11-28). **star_w: COMPLETE + VERIFIED** — 18,119,756 rows, 10/10 months exact-to-API, no date cliff, 355 bit-identical dups (0.0020%) → FROZEN (gotchas #14–16: the state file's `done` values are last-segment counts, the puller marks done on any short page, and string-concat keys collide — the verification protocol is now standing procedure). **star_r: ~85%** (months 1–8 landed, 1.86 GB, month 9 in flight — should complete tonight; file-level verification queued). **2025 star twins: FIRED 17:21** (separate retry loop; the clean no-re-plan attribution control; expect ~1–2 days). The v2 W-side run (TWFE battery + HGB + the owner-rule verdict on B1) executes this session; the R side + pooled + 2025 placebo sections auto-land as those files verify (the script renders PENDING until then).

**Next (in order):** 1) v2 W-side DID + the owner-rule verdict on B1 (this session, in flight). 2) star_r file-level verification (per-month vs API + cliff + dup sniff) → the R side + cross-side pooled + the 3-band verdict on B1 + pooled. 3) The 2025 twins land → the attribution test (the 2025 B1/pooled must be ≈0 for the 2026 elasticity to be re-plan-attributable). 4) Merge the measured elasticity into the 8st sim's f_new/G discussion (the latent upper bound sits at f_new = 0.5; the v2 measurement tells us which band the real world is in). 5) The owner-facing report (Act One + the L mirror + the latent-ML act, together) + docs §8.11b + commit.

*Learning thread (Act Two Part Two):* the **dataset-mechanism discovery** (one 7-day window per calendar month, ~8-week lag — the single most reusable fact of the act; every OD plan now orbits it); **seconder-order vs first-order identification** (the v1 treatment was the wrong order by construction — the re-plan's change at 8 St/14 St/Canal was a corridor change, not a stop change; the placebos are the instrument that exposes the order, and they failed the attribution test); **the placebo-year discipline** (2024/2025 same-month runs cost ~10 lines of code and bought the honesty of "unattributable"; without them the −5% would have shipped as a re-plan finding); **chunk-luck as a first-class error source** (a 2-day weekend sample makes the placebos disagree with EACH OTHER — instability across the controls is the signature of a too-thin sample, not of an effect); **the toolchain tax** (uv-python's CA store, pytensor's bare `-ld64` linker flag on macOS 15+, sklearn 1.9's HGB kwarg drift, the state-file `done(0 rows)` resume trap, the U2 string-truncation in `assign_family` — five environment traps in one session, all now documented with their error signatures so the next session doesn't re-learn them); and **the honest bound as a deliverable** (v1's finding IS "small negative-to-neutral, unattributable, bounded by the placebos" — a null-with-range is a result, and it is what makes v2's first-order measurement the act's real payload); **and trusting the library over both the hand-rolled and the reviewer** (the convergence gate's full history: my `_rhat` had an axis/denominator bug, the auto-reviewer blocked the corrected textbook probe twice claiming a different standard coefficient, and the arviz source code settled both — from now on convergence diagnostics come from arviz/pymc built-ins, full stop); **and verification as a first-class pipeline step** (the star files proved the discipline pays: the state file's scary done-values, the short-page truncation trap, and the 650k-vs-345 string-concat key collision were all caught by the per-month count-vs-API + cliff + dup-sniff protocol BEFORE any analysis ran — the 2025 twins get the same gate); **and the placebo-construction trap** (a "controls-as-treated" DID is not a placebo when the panel is fully partitioned — its implicit comparator IS the treated arm, so it returns the sign-flipped main estimate; the smoke test with a synthetic true effect caught it in 2 seconds: the honest fake-treatment is the control cells split into two pseudo-arms within the control-only sample).

## 8.11b Sessions 44–45 (2026-11-30/12-01) — v2 FINAL: every file verified + frozen, the 2025 twins land, Band 1 locked

> ⚠️ **Withdrawn by §8.12** — no W/R service changed at the B1–B5 stations, so the Band-1 verdict, the "detector validated" reading and "removals bite ~3× harder" do not hold. The data verification below stands.

**Everything landed and verified.** (1) **star_r-2026 VERIFIED → FROZEN**: 20,617,104 rows, in-file month sums = deduped load (⇒ 0 exact dups), 10/10 months × 7 dates, no cliff; the file runs 314/47/64/106/83/96 rows short of the API `count(1)` in months 5–10 (Σ 710 = **0.0034%**) — read as Socrata **republish drift** (file frozen 11-29, probes 11-30). (2) **2025 twins COMPLETE + VERIFIED → FROZEN**: W 17,730,526 raw → **17,724,158** deduped (6,368 resume dups = 0.0359%); R 19,964,498 → **19,954,591** (9,907 = 0.0496%); **20/20 month-counts EXACT-to-API (0 rows / 0.0000% drift)**, 7 dates/month, no cliff; probes in `logs/count_check_{w,r}2025.out`. The state files' `done` values are again resume-remainders (gotcha #14 — the FILE is truth). R month-8 = exactly 1,999,000 in BOTH file and API — a verified coincidence, not truncation. (3) **v2 FINAL run** (12-01 13:43, 385 s): the 2025 sections filled, every spec converged (rounds 4/4; 2025 5/5), zero CONV-FLAGs → `data/processed/latent_ml_v2_report.txt` (the 2026-only report archived as `latent_ml_v2_report_2026only.txt`) + `latent_panel_v2_{w,r,pooled}.csv`. Probe environment note: under the bash sandbox the venv needed `SSL_CERT_FILE=$(certifi.where())` to satisfy TLS — venv python throughout (dictionary gotcha #17).

**2026 vs 2025 side-by-side** (pct = expm1(TE), cell-cluster 95%; Δ = 2026 − 2025 in pp):

| spec | 2026 (re-plan) | 2025 (no re-plan) | Δ |
|---|---|---|---|
| B1 W (main) | −1.5% [−2.0..−1.0] | −2.5% [−3.2..−1.9] | +1.0 |
| B1 pooled W+R (main) | −1.0% [−1.5..−0.5] | −2.0% [−2.5..−1.4] | +1.0 |
| B4 R tail (main) | +0.0% ns [−0.5..+0.5] | −2.0% [−2.6..−1.5] | +2.0 |
| **B5 Borough Hall pure add (main)** | **+4.4% [+3.4..+5.3]** | **−1.4% [−2.5..−0.4]** | **+5.8** |
| (B5 in pooled section) | +4.9% [+3.8..+5.7] | −1.3% [−2.4..−0.3] | +6.2 |
| B1 W sens_aug | +1.1% [+0.6..+1.6] | −2.9% [−3.6..−2.3] | +4.0 |
| B1 pooled sens_aug | +1.2% [+0.7..+1.7] | −1.4% [−2.1..−0.8] | +2.6 |
| B1 W sens_jul | +1.2% [+0.6..+1.7] | −2.3% [−3.1..−1.5] | +3.5 |
| B1 pooled sens_jul | +2.0% [+1.4..+2.5] | −0.3% ns [−1.0..+0.5] | +2.3 |
| B4 sens_aug | −1.1% [−1.6..−0.7] | −3.6% [−4.2..−3.1] | +2.5 |
| B4 sens_jul | −2.2% [−2.7..−1.7] | −4.4% [−5.1..−3.9] | +2.2 |

**The Δ column is descriptive point-estimate arithmetic ONLY** — the 2026 and 2025 estimates come from separate-sample models on separate panels; no formal triple-diff (year×treat) CI is computed, CI overlaps are eyeballed. Δ is an attribution aid in this section, never a tested interaction.

**The planned "2025 ≈ 0" attribution branch did NOT fire.** The twins land at −2.5% (B1 W) / −2.0% (pooled B1), far from ≈0: **a persistent FALL SEASONAL DIP at the midtown B1 stops exists in 2025 with no re-plan at all** (the 2025 sens_jul B1 pooled is only −0.3% ns → the 2025 dip is Aug-concentrated). So the small positive 2026 B1 values under the Aug/Jul sensitivities are NOT automatically re-plan-attributable, and the clean reading is the year-over-year Δ, not the 2026 level.

**The two sharpest takeaways:**
1. **Detector validation — pure adds respond, already-served adds don't.** Borough Hall (B5) is the ONLY signal that clears the twin baseline across years with CI room to spare: +4.4% vs −1.4%, **Δ +5.8 pp** (pooled +4.9 vs −1.3, **Δ +6.2 pp**; 2026 CIs [+3.4..+5.3]/[+3.8..+5.7] vs 2025 [−2.5..−0.4]/[−2.4..−0.3] — far apart). The v2 DID machine therefore HAS the power to see a real add-service demand response — and that response at an ALREADY-SERVED stop (B1) is ≈ 0. This confirms the owner's "mode-shifting, not massive net-new demand" intuition from both directions: even the pure add is < 10%, and removals bite ≈3× harder (79 arm −12.8%) — riders are loss-averse to service.
2. **The 8 St analog (B1) stays locked in Band 1.** The main-spec B1 Δ is +1.0 pp — and it is IDENTICAL to the `fake_post` B1 pooled year-over-year gap (+2.6% vs +1.6% = +1.0 pp): the B1 2026-vs-2025 difference is indistinguishable from background year-over-year drift. Even the largest B1 sensitivities (+1.1%..+2.0% in 2026; Δ +2.3..+4.0 pp) sit FAR below the 10% band boundary — every B1/pooled reading lands Band 1 under the owner rule. **Consequence:** drop G's ~$31M latent bound → **G captured-only ≈ +$3.4M/yr** (G = N stops at 8st AND R/W drop it); **D stands intact at +$26.3M** (headway lever, no f_new); **B/C remain served-only losses** (daily ctf −$3,092 / −$8,578 — exact annuals per the §8.9 CTF report, do NOT hand-derive ×365); F unchanged at −$8.8M.

**Delivered:** owner-facing report (Band-1 verdict first, G remap, detector framing, sharp question). Committed: `latent_ml_v2.py` + `od_2025_star_{w,r}.json` jobs + PLAN §8.11b + dictionary (all four star rows → VERIFIED + FROZEN, v2 FINAL known-good, gotcha #17).

---

## 8.12 Session 47 (2026-12-04) — Correction: the mid-2026 "re-plan" was a misidentification; the Band-1 verdict is withdrawn

**Headline:** a review checked Act Two's premise in one consistent source and it fails. The W and R served every "treated" station in every month of 2025 and 2026 (through August, the last full month published); the W's rush-hour Brooklyn trips (the "44-stop monster") ran all along; the 45-stop R is the regular R. Act Two's v1, stage-2 and v2 estimates are therefore comparisons between stations whose W/R service did not change — placebo results. The Band-1 verdict (§8.11b) is withdrawn, and induced demand at 8 St is unmeasured.

**The evidence** (`analysis/service_continuity.py`; snapshot `analysis/service_continuity_snapshot.csv`, retrieved 2026-12-04 from `q9nv-uegs` + `g8es-h7gb`; scheduled stops per day = monthly calls ÷ days in month):

| station (v2 bucket) | route | 2025 | 2026 Jan–Jun | Jul 2026 | Aug 2026 |
|---|---|---|---|---|---|
| Times Sq-42 St (B1) | W | 130.1 | 127.9 | 132.7 | 88.5 |
| 34 St-Herald Sq (B1) | W | 130.1 | 127.9 | 132.7 | 88.5 |
| Lexington Av/59 St (B1) | W | 129.2 | 127.2 | 132.7 | 87.4 |
| 57 St-7 Av (B2) | W | 130.1 | 127.9 | 132.7 | 88.5 |
| Astoria-Ditmars Blvd (B3) | W | 129.1 | 127.2 | 132.7 | 86.9 |
| 86 St, Sea Beach / Gravesend ("removed") | W | 2.8 | 2.0 | 2.1 | 1.8 |
| Court St (B5) | R | 244.7 | 259.2 | 276.3 | 256.6 |
| 4 Av-9 St (B4) | R | 249.0 | 259.7 | 261.4 | 259.2 |
| 36 St (B4) | R | 263.8 | 267.9 | 277.7 | 265.0 |
| Bay Ridge-95 St (B4) | R | 270.0 | 268.4 | 275.6 | 263.1 |

Every station has service in all 20 full months; August 2026 has fewer W trips (a reduction, not an addition). The project's own Oct-2026 regular GTFS puts every weekday W/R trip on ONE `Weekday` calendar valid 2026-05-26 → 2026-10-31: W 187 trips = 182 × 23-stop Ditmars↔Whitehall + 2 × 35-stop (Bay Pkwy) + 3 × 44-stop (Gravesend–86 St); R 303 trips, 99% to Bay Ridge–95 St via Court St. The MTA entrances file pulled in Session 8 already listed "W" among the daytime routes of every B1/B2/B3 station and "R" at every B4/B5 station.

**Root cause** (the same failure class as gotcha #12, the Q01 "Canal stop" once called a re-plan event): (1) the 2024–2026 Socrata pulls were summarized by dominant path (~98% of W trips Astoria↔Whitehall) while the Oct-2026 GTFS got a full route-variant census, so the W's ~3–5 daily Brooklyn trips looked new; (2) label errors filled the gap — there is one Astoria line (no east/west "arms"), the R's Brooklyn route is the 4th Av line, not Sea Beach (complex 38 = 86 St on the 4th Av line; 79 = 86 St on the Sea Beach line), and the R in the Borough Hall label (latent-ML gotcha #3) was always there; (3) the pre-period R was described two incompatible ways (§2: Forest Hills↔Bay Ridge; the `latent_ml_v2.py` docstring: "30-stop Forest Hills↔Whitehall") and never re-checked month by month in one source.

**Also corrected — what an OD row is.** The MTA publishes each OD value as the estimated riders for that (origin, destination, hour, day of week) **averaged over the calendar month**; the seven "dates" per month are labels for the seven day-of-week averages, not a sampled week. "Chunk luck" was a misreading (weekend rows average all of the month's weekend days), and holidays and planned work are averaged into every month (e.g. the R's weekday suspension of Aug 24–28, 2026, reported in the news, sits inside the August averages the sens_aug spec used). Per-day sums and the weekday/weekend splits are numerically unaffected.

**Placebo-in-space** (`analysis/placebo_in_space.py`; reuses `latent_ml_v2.twfe_fwl` and reproduces B1 pooled −1.00%, B5 pooled +4.88%, pooled W+R −0.73% exactly): with each of the 53 star-slice stations as a one-station fake treatment, the no-treatment "effects" have SD 5.0 pp (−12.3% … +12.5%; middle 95% −8.2% … +11.2%); the cell-clustered 95% CIs (median half-width ±1.4 pp) exclude zero for 81% of them, where a valid test would flag ~5%. Borough Hall ranks 11th of 53; 86 St Sea Beach is the lowest (−12.3% — a station-specific shock, not a W removal); random three-station groups span −5.2% … +6.5%, with B1's −1.0% inside. (§8.11b's "B5 pooled [+3.8..+5.7]" was the report's log-scale bounds written as percent; in percent the interval is +3.9% .. +5.9%.)

**Withdrawn:** the Band-1 verdict and the "drop the latent bound because of a measurement" step; "detector validated" (Borough Hall); "already-served adds ≈ 0"; "removals bite ~3× harder" (86 St); the v1 / stage-2 "re-plan" readings. `latent_ml_v2.py` now reports the owner rule as not applicable (`TREATMENT_IS_SERVICE_CHANGE = False`) and flags its report as placebo comparisons; `src/viz/final_charts.py` relabels `viz/v2_did_forest.png` and draws the welfare ledger for existing riders only. The earlier latent bound itself (+6k boardings/day at f_new = 0.5) multiplied added N calls by per-call boardings — it is not a credible bound either; induced demand needs its own estimate.

**Still stands:** the v2 code and the verification protocol (reusable for a real experiment, with station-level inference); Act One's walksheds and shuttle analysis; the L mirror (independent of the re-plan). The welfare ledger is provisional pending the fixes below.

**Next (in order):** (1) ✅ simulation fixes from the review — done in §8.13 (stop penalty, first-train waits, operating cost + capacity; waits at 2× as a sensitivity). (2) Induced demand — an elasticity range applied to the modeled generalized-cost change, and/or a real natural experiment such as the permanent weekday F/M swap of 2025-12-08 (8 stations), with placebo-in-space inference; or a short NYU rider survey.

*Learning thread:* check a claimed service change month by month in ONE source before building on it; a DID with a handful of treated stations needs station-level inference (placebo-in-space), not pair-clustered SEs; read the publisher's description of a dataset before inferring its sampling mechanism.

---

## 8.13 Session 48 (2026-12-04) — Simulation review fixes: one measured stop penalty, first-train waits, operating cost

**Headline:** with the stop cost measured from the timetable, waits that let riders take whichever train comes first, and operating cost in the ledger, **no 8 St scenario clearly beats today's service.** Net of operating cost (existing riders, VoT $10/h): B −$1.6M/yr, C −$3.0M, D −$458.6M, F −$7.8M, G +$1.5M (E 0). B, C and G move riders by about ±$1M/yr and their signs flip inside the stop-penalty sweep; D's rider benefit ($16.0M/yr) is ~3% of its operating cost ($474.5M/yr); F loses clearly.

**The fixes** (`src/simulation/scenarios.py`, `run_scenarios.py`, `corridor.py`; `run_scenarios.py --waits single` keeps the old wait rule for comparison):
1. **Stop penalty.** `measure_stop_penalty()`: (R/W local − N/Q express) dep→dep ÷ local stops between, weekday rep day, departures 06–22 h, mean of the two directions. 34 St↔14 St (28/23 St): dir0 4.35 (n=197) vs 3.04 (n=226) → 39 s; dir1 4.15 (n=213) vs 2.56 (n=239) → 48 s; **p = 43.4 s**. Cross-check 14 St↔Canal (8 St/Prince): 46.3 s. One value prices an added N stop (B/C/G: `ins = len(span) × p`) and a removed R/W stop (F/G: `base − p`); swept {30, 43.4, 60, 90, 120} s (headline = measured). Replaces dwell + `_slowdown`, where the dwell was the N's 120-s timepoint median (dictionary gotcha #18) and `_slowdown` compared the local a→s half-leg with the limited a→b leg and added minutes ÷ 60 (≈ −3 s).
2. **First-train waits.** `best_costs` (vectorized) / `ScenarioLayer.strategy_cost` (reference): the common-lines optimal strategy at the origin and at the transfer node; one platform = the same GTFS base stop id at the key per direction (`Corridor.route_key_stops`, the rep day's most-called stop; trunk-mate inheritance for routes the world never shows at a key). Lines sorted by onward cost c; attractive set = the prefix minimizing (1 + Σc/w)/Σ1/w with w = E[H]/2; one route gives w + c exactly. Self-test: vectorized vs reference on 1,500 weekday shapes × A/B/D/F, max |Δ| 2.0e-6 min (float32 option matrix), never above the best single option.
3. **Operating cost + capacity.** `operating_ledger()`: car-hours × $295.07 (NTD 2024 Annual Agency Profile, MTA NYCT ID 20008, heavy rail: OE $6,500,549,691 / 22,030,472 vehicle revenue hours; fully allocated), 10-car trains. D runs every R/W trip twice (R 238 × ~90 min, W 182 × ~44 min per weekday → +4,900 car-h/weekday, +3,170/weekend day); B/C/G +p per new N call (B 218, C 436 per weekday; weekend N is already local); F/G −p per R/W 8 St call (420 weekday, 238 weekend). `rw_peak_tph()`: R+W past 14 St at 8 am = 15/16 trains/hour by direction → 30/32 under D. Capital (extra trainsets) not counted. Report: NET OF OPERATING COST table with the break-even value of time.
4. **Sensitivity: waiting at 2× riding** (USDOT 2025 BCA guidance values walking/waiting at $38.80/h vs $19.40/h personal, 2023 $): riders B +1.3, C +3.3, D +33.5, F −12.8, G −2.6 $M/yr — same conclusions.

**Decomposition** ($M/yr, existing riders, headline grid point wp 2 / p_campus ×1 / scale 1 / VoT $10; each column adds one change):

| scen | Nov-20 run | slowdown bug removed (120 s) | measured p (43.4 s) | + first-train waits | operating cost | net | net at $19.40/h | break-even VoT |
|---|---|---|---|---|---|---|---|---|
| B | −0.58 | −0.58 | +0.09 | +0.40 | 2.02 | −1.62 | −1.24 | $50/h |
| C | −1.79 | −1.81 | +0.75 | +1.03 | 4.04 | −3.01 | −2.05 | $39/h |
| D | +26.25 | +26.25 | +26.25 | +15.96 | 474.54 | −458.58 | −443.58 | $297/h |
| E | 0 | 0 | 0 | 0 | — | 0 | 0 | — |
| F | −8.81 | −8.78 | −12.73 | −12.54 | −4.78 | −7.76 | −19.55 | $3.8/h (saving wins below) |
| G | +3.42 | +3.47 | +0.11 | −1.23 | −2.76 | +1.53 | +0.37 | $22/h (saving wins below) |

Stop-penalty sweep (final model, riders $M/yr, VoT $10; 30 / 43.4 / 60 / 90 / 120 s): B +0.56 / +0.40 / +0.21 / −0.13 / −0.47 · C +1.60 / +1.03 / +0.35 / −0.72 / −1.50 · F −13.15 / −12.54 / −11.77 / −10.26 / −8.57 · G −1.68 / −1.23 / −0.65 / +0.60 / +2.01. Per day (sem_wd, min): B +2,950 (was −18,554), C +15,477 (−51,468), D +358,439 (+598,026), F −163,776 (−66,090), G −22,372 (+79,485); weekend B +18,355, C +27,449, D +132,733, F −375,003, G −24,281.

Why the signs moved: the measured stop costs 43 s, not 120 s, so the N's through riders lose less in B/C/G and the R/W's through riders gain less in F/G; first-train waits make the R|W pair at 8 St a ~2.2-min wait (not the R's 3.9), so dropping it (F/G) costs more, adding the N to it (B) helps, and doubling both (D) saves ~1.1 min per rider instead of ~2.

**Verification — the run was reproduced before it was changed.** The Mac VM (3.9 GB, no networkx/osmnx/pyproj) cannot run the pipeline, and the cloud container (8 GB) cannot read the 2.5 GB 2026 schedule file in pandas. Only one statistic needs the full files — the corridor dwell table (per-(line, stop, dir) medians over every service day) — and trips never cross a service date. So: (a) the schedule files were split by half-month on the VM (`awk`, 9,990,528 + 27,048,679 rows, all accounted for) and the original `_parse_planning_file` → `_split_trips` → dwell-row code ran per chunk (pandas 2.3 with `future.infer_string` + copy-on-write, emulating pandas 3); (b) in the cloud the original `_planning_world` ran on rep-day slices with only its seven dwell-row lines swapped for the full-file rows (asserted equal to the slice's own rows on the rep days, row for row); (c) osmnx/pyproj were replaced by a GraphML loader, a Krüger-series UTM 18N projection (max 4e-9 m from the graph's own x/y) and a cKDTree snap, feeding the original Dijkstra. Result: `corridor_meta.json` identical on trip counts, pattern stats, both dwell tables, anchors, walk matrix and AP points; all 8,640 Nov-20 result rows reproduced (max |Δ| 1.2e-10 min/day); report identical but the build line. Outputs: the new run is in `data/processed/scenarios_results.csv` (10,368 rows) / `scenarios_meta.json` / `reports/scenarios_report.txt` (git tip blank — built outside the repo; rerunning on the Mac reproduces it); the Nov-20 files are kept as `*_pre_2026-12-04.*`.

**Still open (not changed here):** (1) induced demand (§8.12 Next 2); (2) the ctf counterfactual prices an 8 St↔Times Sq N ride with the R's local running (it calls 28/23 St), but a limited N stopping at 8 St would run express north of 14 St — ~1.4 min too slow for those riders, i.e. conservative against B/G; (3) same base stop id ≠ always cross-platform (59 St–Columbus Circle stacks A/D over B/C), scenario-invariant away from the corridor; (4) the fully allocated $/car-hour overstates the marginal cost of a few seconds of running time, which matters for B/C/G's small nets.

*Learning thread:* reproduce a model exactly before changing it — the harness turned "is it the data or the code?" into a diff of zero; check that a parameter measures the thing it prices (a timepoint hold is not a local stop); a min-over-options model silently assumes riders never take the first train that comes; and a welfare table without costs will rank the most expensive lever first.

---

## 9. References / Links

- Josh Wolk — "Stop the Stop": **stopthestop.com** · his X post (Oct 1 2026) · Curbed: "Meet the Guy Who Wants to Close the Third Avenue L Station"
- MTA Open Data: **mta.info/open-data** · NYS Open Data: **data.ny.gov** · Metrics: **metrics.mta.info**
- MTA Subway OD Estimate: **data.ny.gov/d/28vm-gjqr** (intro: "Introducing the Subway Origin-Destination Ridership dataset")
- MTA Subway Hourly Ridership: **data.ny.gov/d/5wq4-mkjj** (2025+; pulled) · **data.ny.gov/d/wujg-7c2s** (2020–2024)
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
