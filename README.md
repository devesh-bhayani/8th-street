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
- **The welfare ledger is provisional** and counts existing riders only; a review on
  2026-12-04 found model issues that are being fixed next (listed under the ledger).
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

## The welfare ledger (provisional — existing riders only)

| Scenario | Annual net welfare, existing riders (ctf, 120 s dwell, VoT $10/h) |
|---|---|
| **B** — N starts stopping at 8 St (R/W keep it) | ≈ −$0.6M/yr |
| **C** — N runs local to Whitehall (R/W keep 8 St) | ≈ −$1.8M/yr |
| **D** — R/W headways ×0.5 | ≈ +$26.3M/yr rider benefit — **operating cost not counted** |
| **E** — existing NYU shuttle, as-is or re-serviced | $0 |
| **F** — R/W stop at 8 St removed (Wolk-style) | ≈ −$8.8M/yr |
| **G** — N adds 8 St and R/W drop it | ≈ +$3.4M/yr |

![Scenario welfare, provisional](viz/scenarios_welfare.png)

Known issues to fix before these numbers can carry a recommendation (2026-12-04 review):

1. **Stop-cost bug** (`src/simulation/scenarios.py::_slowdown`): the accel/decel term uses the
   local a→s leg only and is added as `slow / 60.0` (minutes treated as seconds), so it
   contributes ≈ 0 — every scenario's stop cost is just the dwell assumption.
2. **Dwell.** The canonical 120 s is the N's line-wide median planned hold at timing points,
   not an 8 St value; the timetable's own 14 St → 8 St block is 90 s including running. B's
   sign and G's size both hinge on it.
3. **Waits.** Each route's wait is computed alone and the cheapest single route wins, so a rider
   who boards whichever train comes first is mis-costed — this understates B and overstates D
   and G. Waiting is also weighted the same as riding.
4. **D has no cost.** Doubling R and W service is roughly 20M extra car-miles a year — on the
   order of $400M/yr at NYC Transit's ~$18.6 operating cost per car revenue mile (2024 NTD) —
   before extra trains and crews, and it may exceed track capacity.

## What still stands

- **Walk times** (OSM walk network, UTM 18N): 8 St–NYU is the closest station for ~43% of
  campus and the only ≤ 5-minute stop for 36% of it; an N rider alighting at 8 St instead of
  14 St saves a median ~5 minutes of walking.
- **The NYU shuttle** doesn't close the gap: ~10-minute best-case median waits at the
  715 Broadway hub and no winter-break service.
- **Data engineering:** per-month count-vs-API verification of every OD pull, and the MTA source
  defects and gotchas documented in `data/DATA_DICTIONARY.md`.

## Repo map

- `PLAN.md` — research plan and session log (§8.12 = this correction)
- `data/DATA_DICTIONARY.md` — every dataset, provenance, verification stats, gotchas
- `src/` — ingest (Socrata/OData pullers), geo, demand, analysis (DID ladder), simulation (A–G), viz
- `analysis/service_continuity.py` — the re-plan check (MTA schedules + GTFS calendars) → `viz/service_continuity.png`
- `analysis/placebo_in_space.py` — no-treatment spread of the v2 estimator → `viz/placebo_in_space.png`
- `reports/scenarios_report.txt` · `data/processed/latent_ml_v2_report.txt` — local run outputs (gitignored)
- `viz/` — charts; `./.venv/bin/python src/viz/final_charts.py` regenerates `scenarios_welfare.png` and
  `v2_did_forest.png` (now labelled as placebo comparisons)
