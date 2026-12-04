# 8th Street — should the N stop at 8 St–NYU?

An operations-research and data-analysis case for adding weekday N-train service at
8 St–NYU (the N currently skips it while the R/W stop). Two acts: a rider-welfare
simulation of seven service scenarios (Act One), and an attempt to measure, from real
OD data, how ridership responds to a service change like this (Act Two — **withdrawn**,
see below).

## Status (corrected 2026-12-04)

The verdict published on 2026-12-01 ("Band 1: latent-demand claims fall out of the case")
is **withdrawn**. It rested on a natural experiment — a "mid-2026 Broadway re-plan" of the
W and R — that did not happen: the MTA's published schedules show the same W and R service
at every "treated" station in every month from January 2025 through August 2026. Act Two
compared stations whose service never changed, so its numbers say nothing about how riders
respond to added service.

Where that leaves the project:

- **Induced demand at 8 St is unmeasured.** The DID did not measure it, and the earlier
  latent bound ($25–31M/yr at f_new = 0.5) multiplied added N stops by riders per stop,
  which treats trains as demand. Neither number should be quoted.
- **The welfare ledger counts existing riders only** and now includes operating cost. After
  the 2026-12-04 simulation fixes, no 8 St scenario clearly beats today's service: B, C and G
  are within ±$3M/yr of zero net, F loses, and D's rider benefit is ~3% of its operating cost.
- **Still standing:** the walk-time and shuttle analyses and the data-verification work.

## Correction: the mid-2026 "re-plan" was not a service change

Act Two's v2 DID treated the midtown W stops (Times Sq, 34 St–Herald Sq, Lexington Av/59 St —
"B1, the 8 St analog"), the W's Astoria and Broadway stops, and sixteen R stops in Brooklyn
(Court St, the 4th Av line, Bay Ridge) as having *gained* service in July 2026, and 86 St on
the Sea Beach line as having *lost* W service. Checked month by month in one source — the MTA
Subway Schedules datasets for 2025 (`q9nv-uegs`) and 2026 (`g8es-h7gb`, published through
2026-09-03):

- the W stops at Times Sq, 34 St, 57 St, Lexington Av/59 St and Astoria–Ditmars in every month
  of 2025 and 2026 (about 3,500–4,300 scheduled stops a month through July; fewer in August);
- the R stops at Court St, 4 Av–9 St, 36 St and Bay Ridge–95 St in every month
  (about 6,600–8,600 a month);
- W trips to 86 St (Gravesend) run in every month of both years — they are the W's long-standing
  rush-hour Brooklyn trips, i.e. the "44-stop monster";
- in our own October-2026 GTFS feed, every weekday W and R trip — including the Gravesend and
  Bay Pkwy W trips and the 45-stop R — sits on one weekday calendar valid
  **2026-05-26 → 2026-10-31**, which starts before the claimed mid-July change.

![Scheduled W/R stops at the "treated" stations, 2025–2026](viz/service_continuity.png)

`analysis/service_continuity.py` reproduces this (live from the API, or `--snapshot` offline
from `analysis/service_continuity_snapshot.csv`).

**How it happened.** Dominant-path summaries of the Socrata schedule pulls (~98% of W trips are
Astoria↔Whitehall) were compared against a full route-variant census of the Oct-2026 GTFS, so
the W's few daily Brooklyn trips looked new. Station labels compounded it (there is one Astoria
line, not "east/west arms"; the R's Brooklyn route is the 4th Av line, not Sea Beach), and the
pre-period R was described two incompatible ways without a same-source check. Related: OD rows
are not a sampled week — the MTA publishes each value as an average for that hour and day of
week across the calendar month — so the "one 7-day window per month / chunk luck" reading in
the data dictionary is corrected too.

**What the DID numbers are now: placebo comparisons.** Re-running the same estimator with each
of the 53 star-slice stations as a fake one-station treatment shows how much a station moves
with no service change: a standard deviation of 5 percentage points, from −12.3% to +12.5%.
Borough Hall's +4.9% (presented as proof the "detector works") ranks 11th of 53; the B1 midtown
trio's −1.0% sits inside the range of random three-station groups (−5.2% … +6.5%); and 86 St on
the Sea Beach line (−12.3%, the lowest of the 53) is a station-specific shock, not a W removal.
The cell-clustered 95% intervals v2 reported (about ±1–1.5 points) would call 81% of these
no-treatment stations "significant": treatment varies by station, but the errors were clustered
by station pair.

![One-station and three-station placebo estimates](viz/placebo_in_space.png)

`analysis/placebo_in_space.py` reproduces this (it needs the local v2 panel).

## The welfare ledger (existing riders, with operating cost — fixed 2026-12-04)

Riders' time valued at $10/h (the project's headline; USDOT's 2025 guidance uses $19.40/h for
personal travel), wp 2, one measured stop penalty of 43 s, waits for the first train among the
routes of one platform. Operating cost = car-hours added or saved × $295.07 (NTD 2024, NYC
Transit heavy rail, fully allocated — an upper bound on the marginal cost), 10-car trains.
Induced demand is not included (see Status).

| Scenario | Riders, $M/yr | Operating cost, $M/yr | Net, $M/yr | Break-even value of time |
|---|---|---|---|---|
| **B** — N starts stopping at 8 St (R/W keep it) | +0.4 | 2.0 | −1.6 | $50/h |
| **C** — N runs local to Whitehall (R/W keep 8 St) | +1.0 | 4.0 | −3.0 | $39/h |
| **D** — R/W trains twice as often | +16.0 | 474.5 | −458.6 | $297/h |
| **E** — NYU shuttle, as-is or every 5 min | 0 | not costed | 0 | — |
| **F** — R/W stop at 8 St removed (Wolk-style) | −12.5 | −4.8 (saved) | −7.8 | $4/h (below this, the saving wins) |
| **G** — N adds 8 St and R/W drop it | −1.2 | −2.8 (saved) | +1.5 | $22/h (below this, the saving wins) |

![Scenario welfare and net of operating cost](viz/scenarios_welfare.png)

What this says, within the model:

- **No 8 St scenario is a clear win once costs are counted.** B, C and G each move existing
  riders by about ±$1M/yr, less than the cost or saving of the running time they change. Their
  signs flip within the stop-penalty sweep (B: +$0.6M at 30 s, −$0.5M at 120 s; G: −$1.7M at
  30 s, +$2.0M at 120 s) and with how running time is costed. Treat them as close to zero.
- **D is not a contender.** Its rider benefit ($16M/yr) is about 3% of its operating cost; it
  would pay only if an hour were worth ~$300. It would also need ~30–32 R+W trains an hour on
  the Broadway local track in the 8 am peak (15–16 today).
- **Removing the R/W stop (F) clearly hurts:** −$12.5M/yr for riders against a $4.8M/yr saving.
- If waiting is valued at twice riding (the USDOT rule for out-of-vehicle time), riders' values
  become B +1.3, C +3.3, D +33.5, F −12.8, G −2.6 ($M/yr): the conclusions above don't change.

How the numbers moved from the Nov-20 run ($M/yr, existing riders, VoT $10/h; each step adds one
fix — PLAN §8.13 has the full table):

| | Nov-20 run | slowdown bug removed | measured stop penalty (43 s) | first-train waits | net of operating cost |
|---|---|---|---|---|---|
| B | −0.6 | −0.6 | +0.1 | +0.4 | −1.6 |
| C | −1.8 | −1.8 | +0.8 | +1.0 | −3.0 |
| D | +26.3 | +26.3 | +26.3 | +16.0 | −458.6 |
| F | −8.8 | −8.8 | −12.7 | −12.5 | −7.8 |
| G | +3.4 | +3.5 | +0.1 | −1.2 | +1.5 |

What was fixed (2026-12-04 review; `src/simulation/`):

1. **Stop cost.** The old cost of a stop was the N's 120-s planned dwell at major timetable
   stations (Canal, 34 St, terminals: often schedule holds), plus a slowdown term that compared
   half a trip leg with a whole one and divided minutes by 60, so it added ≈ −3 s. Now one
   penalty is measured from the published timetable: the R/W take 43 s longer per local stop
   than the N/Q between 34 St and 14 St (46 s on 14 St–Canal as a cross-check). The same value
   prices a stop the N gains (B/C/G) and one the R/W lose (F/G), swept 30–120 s.
2. **Waits.** A rider who can take the R or the W used to be charged the wait for one of them.
   Riders now board the first train among the routes serving their platform (the standard
   common-lines strategy, at the origin and at a transfer); `--waits single` restores the old
   rule.
3. **Operating cost** for every scenario, plus a peak-hour capacity check for D.

The model was re-run off the Mac with a harness that reproduces the Nov-20 run on all 8,640
result rows (to 1e-10 min/day) before any fix was applied (PLAN §8.13).

## What still stands

- **Walk times** (OSM walk network, UTM 18N): 8 St–NYU is the closest station for ~43% of
  campus and the only ≤ 5-minute stop for 36% of it; an N rider alighting at 8 St instead of
  14 St saves a median ~5 minutes of walking.
- **The NYU shuttle** doesn't close the gap: ~10-minute best-case median waits at the
  715 Broadway hub and no winter-break service.
- **Data engineering:** per-month count-vs-API verification of every OD pull, and the MTA source
  defects and gotchas documented in `data/DATA_DICTIONARY.md`.

## Repo map

- `PLAN.md` — research plan and session log (§8.12 = the Act Two correction, §8.13 = the simulation fixes)
- `data/DATA_DICTIONARY.md` — every dataset, provenance, verification stats, gotchas
- `src/` — ingest (Socrata/OData pullers), geo, demand, analysis (DID ladder), simulation (A–G), viz
- `analysis/service_continuity.py` — the re-plan check (MTA schedules + GTFS calendars) → `viz/service_continuity.png`
- `analysis/placebo_in_space.py` — no-treatment spread of the v2 estimator → `viz/placebo_in_space.png`
- `reports/scenarios_report.txt` · `data/processed/latent_ml_v2_report.txt` — local run outputs (gitignored)
- `viz/` — charts; `./.venv/bin/python src/viz/final_charts.py` regenerates `scenarios_welfare.png` and
  `v2_did_forest.png` (now labelled as placebo comparisons)
