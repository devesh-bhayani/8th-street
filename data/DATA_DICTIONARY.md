# Data Dictionary

Every asset on disk, what it contains, how it was pulled, and the gotchas.
Updated 2026-10-24 (Session 10).

## Raw data (`data/raw/` — gitignored)

| File | Contents | Provenance / status |
|---|---|---|
| `gtfs_subway.zip` (5.6 MB) + `gtfs_subway/` | MTA regular subway GTFS: 10 CSVs. **Calendar window 2026-05-26 → 2026-10-31** (20,621 trips, 565,093 stop-times). This is the **post-May-17-change** feed. | `rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip`. ⚠️ `agency.txt` lacks `dist_unit` → **gtfs-kit `Feed()` raises**; parse with pandas. ⚠️ Regular feed has **no pure-weekend service rows** (weekends are in the supplemented feed). |
| `gtfs_supplemented.zip` (20.7 MB) + `gtfs_supplemented/` | Live 7-day supplemented GTFS (pulled 2026-10-16). Contains weekend + late-night service. **In this feed the W is the 44-stop monster route** (86 St → West End → 4th/3rd Av → BMT Broadway all-local → Times Sq → Broadway-7th Av → Astoria). | Same S3 host. |
| `station_entrances.csv` (280 KB) | MTA entrance-level dataset: exact entrance lat/lon, **Daytime Routes**, Complex ID, Constituent Station, Station ID, GTFS Stop ID. | `data.ny.gov` `i9wp-a4ja` (full-file download; worked fine). 8 St–NYU = complex **16**, constituent station 16, GTFS stop **R21**, Daytime Routes **"R W"** (pre-May labeling — possibly stale vs the May change). |
| `subway_od.csv` (1.29 GB) | MTA **Subway Origin–Destination Estimate** (`28vm-gjqr`), streamed via `accessType=DOWNLOAD`. **Contains Jan 2026 ONLY** — 6,544,831 rows (file ends mid-download; a Socrata HTTP-500 JSON blob is appended at EOF but all data rows are intact — see `od_meta_jan2026.json`). | Streamed at ~7 MB/hr and **died after January**. **Superseded** by `od_2026_targets_oadata.csv` (OData filtered pull); kept for provenance. |
| `mta_schedules_2026.csv` (8.4 GB) | `g8es-h7gb` "MTA Subway Schedules: 2026" — **every scheduled stop of every trip** (23 quoted cols: Service Date, Service Code, Train ID, Line, **Trip Line**, Direction, Stop Order, GTFS Stop ID, Arrival/Departure Time, …). MTA updated it 2026-10-13. **Sorted by Service Date.** Download stalled (07/16/2026 is the last complete row; a 500 JSON blob sits at EOF, all rows before it intact). **PRE-change window 01/01–05/16 is complete; post-change = 05/17–07/16.** | Full-file stream; stalled, **kept as-is** (~470 GB free). GTFS Stop IDs are **station-level** (R21, A32, D20, 635, L03, …). See ⚠️ Schedule-file gotchas below. |
| `sched_2025_broadway_seg.csv` (325 MB, 3,255,289 rows) | **2025 full year** (01/01–12/31) — every scheduled call of any **N/Q/R/W** trip at the BMT Broadway-line segment **R14 (57 St) … R29 (Jay St)**, both directions. 14 cols (lowercase, ISO datetimes; see below). Pulled 2026-10-17 via OData from `q9nv-uegs` (84.4M-row dataset; file last updated 2026-02-28, so 2025 changes are baked in). | `pull_oadata.py` + job `src/ingest/jobs/sched_2025_broadway_seg.json` (66 pages @ 50k). ⚠️ **Repairs the null-key bug** (Socrata omits null JSON keys → the written header was 13 cols; 109,957 rows carrying a non-null `arrival_time` were 14-wide). File was rebuilt single-pass with the canonical 14-col header: `service_date, train_id, line, trip_line, direction, stop_order, gtfs_stop_id, arrival_time, departure_time, date_difference, revenue_service, path_id, origin_gtfs_stop_id, destination_gtfs_stop_id`. ⚠️ **~1.4% exact-dup rows** (2026 full file similar: N 0.5%, W 0.75%) — a small fraction of rows is duplicated, **not** a systematic double-listing (earlier sessions misread this; refuted by W: median 24 stops/trip and 8 St calls ≡ trip count) — still `drop_duplicates()` to be safe. ⚠️ Segment-scoped: trips that never reach R14..R29 are absent (weekend West-End-only W short-turns — fine for the 8 St question). |
| `sched_2024_broadway_seg.csv` (331 MB, 3,289,098 rows, all 14-col, verified) | Same slice for **2024** from `ebrw-j62c` (84.0M rows; dataset snapshot published **2025-07-22**, verified via `api/views/{id}`): 3,289,098 rows → 3,213,940 after de-dup. | `pull_oadata.py` + job `sched_2024_broadway_seg.json`. **Result: no transition existed** — N = Astoria↔Coney Island and W = Astoria↔Whitehall all 12 months of 2024 (the "when did it change" question is closed: the steady state predates 2024; 2024 ≈ 2025 on every metric). |
| `hourly_ridership_2025_2026_targets_oadata.csv` (522,098 rows, 11 cols) | 2025–2026 **hourly** entries for the 4 target complexes (16/167/602/623) from `5wq4-mkjj` ("MTA Subway Hourly Ridership: Beginning 2025" — the *newer* edition; `wujg-7c2s` is the 2020–2024 one). Cols: transit_timestamp, transit_mode, station_complex_id, station_complex, borough, payment_method, fare_class_category, ridership, transfers, latitude, longitude. Fare classes: OMNY {Full, **Students**, Seniors&Disability, Fair Fare, Other} + MetroCard {Other, 30-Day, Full, 7-Day, Seniors&Disability, Fair Fare}. | OData full pull (SoQL rejects date filters on `calendar_date` cols — see gotcha #7), job `hourly_ridership_2025_2026.json`, pulled 2026-10-17 (440 s). Coverage: **full daily** (2025: 362–365 dates/complex, no gaps >3 days; 2026: through 2026-10-08) — unlike the OD 7-day chunks. ⚠️ `station_complex_id` is an **int** in the CSV (string literal in SoQL; `astype(str)` in pandas). ⚠️ complex 16 (8 St) 2026 is missing **61 of 281** dates — check for holes before heavy use. |
| `mta_schedules_2025.csv` | ❌ **DELETED** — the first 2025 full-file download was truncated at exactly 1,000 rows (one service day; the `DONE` marker was a lie — the curl stream died, log 0 bytes). Do not trust truncated `accessType=DOWNLOAD` outputs without verifying row counts. | — |
| `od_2026_targets_oadata.csv` (296 MB, 2,987,796 rows) | 2026 OD for the 4 target complexes (16/167/602/623) from `28vm-gjqr` (the 2026 edition of the main OD dataset). **8 weekly 7-day chunks** (01/05–09 … 08/03–09; 56 dates; **no rows 05/11–05/31** — the May 17 OD check was unrunnable). | OData `$where` complex-id filter, hour-scoped pages (`pull_oadata.py`). |
| `od_2025_targets_oadata.csv` (437 MB, 4,408,805 rows) | Same 4 complexes, 2025, from `y2qv-fytt`. **12 chunks** (01/06 → 12/14). | Same puller. |
| `od_2024_targets_oadata.csv` (429 MB, 4,329,180 rows) | Same 4 complexes, 2024, from `jsu2-fbtj`. **12 chunks** (01/08 → 12/08). **Noisiest** (±30–40% MoM chunk luck). | Same puller. |
| `*.state.json` (beside OD files + seg files) | Page-completion state for resumable pulls (`done`/`partial` offsets). | — |
| `osm/ny-261018.osm.pbf` (498 MB) | **Static Geofabrik NY-state extract** (osmium 1.16.0, 2026-10-18; 56.9M nodes / 7.3M ways / 77.5k relations; MD5-verified). All live OSM APIs were dead 10-18/19 (see gotchas) — **this is the Phase-1 data source of record**. | geofabrik.org (curl, MD5 checked). Read by `src/ingest/pbfparse.py` (pure-stdlib; no osmium/protobuf needed). |
| `osm/bremen-261018.osm.pbf` (21 MB) | **Smoke-test testbed** — same schema, a small German city (1.67M nodes / 329k ways / 6k relations). Validates parser → build → walkshed end-to-end in seconds before spending a long run on NY. | geofabrik.org. |
| `osm/pull_log.txt` | Session-8 FATAL history: the live-API failures that forced the PBF path (Overpass 406/502 with EMPTY 200 bodies the retry logic read as success; OSM `/map` 0-element responses; NYC Open Data empty Tyler rows). | — |
| `osm/walk_network.graphml` (30.9 MB) + `walk_network.meta.json` | **The Phase-1 walk network**: 31,029 nodes / 72,818 edges (both directed arcs per undirected street segment so `ox.load_graphml`'s MultiDiGraph is fully traversable), UTM 18N x/y, `travel_time = length/1.34` (NYC planning standard 4.824 km/h). Graph-level attrs carry `crs` (required downstream). 13,407 walkable ways (88% footway). Built in 122 s by `src/geo/build_walk_graph_pbf.py` (the PBF-side twin of `pull_osm_nyu.py`; same output contract, so the pipeline is path-agnostic). | Geofabrik PBF + `data/processed/entrances_4ap.csv` (the study-bbox driver). |
| `osm/area_features_buildings.geojson` (7,133) · `area_features_pois.geojson` (478) · `nyu_named.geojson` (32) · `nyu_context.geojson` (158) | OSM way/relation features over the campus rect + 0.008° fringe, replicating the puller's Overpass tag-sets: building footprints; amenity/leisure POIs; NYU-named features (incl. 2 multipolygon relations with stitched-ring geometry); context streets (Washington Sq Park, W 4th, 6th Ave, Broadway, 8th St…). EPSG:4326. | same build |

## ⚠️ The OD 7-day-chunk reality (Session 3 discovery — read before touching any OD)

The data.ny.gov OD datasets are **not full daily coverage**: each month contains **one ~7-day snapshot** (verified: 2024 = 12 chunks, 2025 = 12, 2026 = 8; ~50–57k rows/day, no missing dates within a chunk).

Consequences:
- Per-day averages **within a chunk** are valid.
- A **month-over-month snapshot series** is the effective temporal resolution (smooth seasonality, not a daily trend).
- **Pair every OD sum with its own day count** (the 2026 OD file has 56 dates; the 2026 schedule file has 196; normalize each to per-day BEFORE taking ratios — this bug cost one full latent-demand re-run).

## Socrata dataset lineage (subway schedules + OD)

| Year | Schedules dataset | rows | OD dataset |
|---|---|---|---|
| 2026 | `g8es-h7gb` ✅ 8.4 GB local (01/01–07/16) | 46.3M | `28vm-gjqr` (2026 edition) ✅ |
| 2025 | `q9nv-uegs` (updated 2026-02-28; full year) | 84.4M | `y2qv-fytt` ✅ |
| 2024 | `ebrw-j62c` (published 2025-07-22; ✅ segment pulled) | 84.0M | `jsu2-fbtj` ✅ |
| 2025+ | — | — | hourly ridership `5wq4-mkjj` ✅ (4 complexes; `wujg-7c2s` = 2020–2024 edition, not needed) |
| 2023 | `7pnn-mafy` | — | (not pulled) |
| 2022 | `rq86-r8pt` | — | — |
| 2021 | `y63v-kht3` | — | — |

Header/format differences: **2026 file** = quoted PascalCase header, dates `01/01/2026`, times `01/01/2026 12:31:30 AM`. **2025/2024 files** = lowercase header, **ISO** datetimes (`2025-01-01T00:00:00.000`). Stop-ID schemes are the same across years (R21 = 8 St–NYU confirmed in all).

## ⚠️ Schedule-file gotchas (do not re-learn)

1. **`Trip Line` is the route; `Line` is the physical line.** The W is logged `Line='N'` (West End line; 641,824 rows in 2026); J+Z and 5+2 likewise share a physical line. **Always filter by `Trip Line`** — the first route-calls run filtered `Line` and silently dropped the entire W.
2. **A small fraction of stop rows are exact duplicates** (2026 full file: N 0.5%, W 0.75%; 2025 seg pull: 1.4%) — probably MTA republish/correction artifacts. An earlier session's "the 2026 file double-lists every stop row" was a misread (if every row were listed twice, de-dup would remove ~50%; it removes <1%, W median stays 24 stops/trip, and 8 St calls ≡ trip count). → always `drop_duplicates()` regardless (cheap; keeps call counts exact).
3. **Trip identity** = (service date, train id, direction) + `trip_idx = cumsum(stop_order == 1)`. Trains call each segment stop at most once per trip (verified 2025: max 1 call at R21, 0 doubles over 177,043 trips) → call counts ≈ passings.
4. **BMT 14 St–Union Sq = `R20` in the schedule file, not `635`** (635/635N/635S = the IND structure in the GTFS feed; L03 = the L). The "14 St anomaly" is a cross-structure ID collision, not a data error.
5. **GTFS stop IDs are per-division:** B-division (BMT) stops use letter prefixes (R21, D43, Q05, N10, B21, F…); A-division (IRT) stops use numerics (117, 635, 132, A32 is… letter!). Filter by the full ID set for a station, never a single id.
6. **Socrata JSON omits null-valued keys.** A CSV written from `rows[0].keys()` corrupts whenever row 0 has a null in a column that later rows fill (bit the 2025 seg pull: `arrival_time` — 3.4% of rows). `pull_oadata.py` now projects every row onto the canonical select column list.
7. **`accessType=DOWNLOAD` + `$where` is REJECTED** by data.ny.gov ("Unrecognized arguments [accessType]") — for filtered pulls use the JSON/OData endpoint with paging; `accessType=DOWNLOAD` is only for full-file streams (which run ~7 MB/hr and die mid-file with an HTTP-500 blob).

## Station / complex ID key (the 4 targets)

| Station | GTFS stop_id | OD complex ID | OD complex name (as labeled) |
|---|---|---|---|
| 8 St–NYU | **R21** (platforms R21N/R21S) | **16** | `8 St-NYU (R,W)` — **byte-identical in all 2024/2025/2026 files** (the name was never a reconfiguration marker; possibly stale in all years) |
| W 4 St–Wash Sq | **A32, D20** (+N/S) | **167** | `W 4 St-Wash Sq (A,C,E,B,D,F,M)` |
| 14 St–Union Sq | **R20** (BMT), **635** (IND), **L03** (L) | **602** | `14 St-Union Sq (4,5,6,L,N,Q,R,W)` |
| Canal St | **R23** (BMT), A34 (IRT), 135 (IRT) | **623** | 6-dominated — the complex OD aggregates all lines, so 623 reflects the IRT 6 more than BMT Canal; interpret with care |

The same station name appears under multiple stop_ids (R20 vs 635 at 14 St; R23 vs A34 vs 135 at Canal). Always filter by the full ID set.

## Processed (`data/processed/` — gitignored)

| File | Made by | Contents |
|---|---|---|
| `trip_patterns_regular.txt` / `_supplemented.txt` | `src/geo/trip_patterns.py` | Stop-share of every route by day-type from the GTFS feeds; N hour-bucket stop-share at 8 St–NYU; termini. **The authoritative GTFS pattern facts** (N: 0% of weekday-day trips stop 8 St–NYU; 100% weekend; 75.9% night bucket; W 100%; R 86% weekday). |
| `patterns_summary.json`, `target_stops.csv`, `callers.csv`, `headways.csv`, `headways_any_train.csv`, `sequences_*.csv` | `src/geo/extract_patterns.py` | Pattern-level aggregates, headways per station/hour, example stop sequences (gtfs-kit based). |
| `od_targets_jan2026.csv` / `od_meta_jan2026.json` | `src/ingest/extract_big_csvs.py` | All Jan 2026 OD rows touching the 3 target complexes (171,559 rows) + metadata. |
| `sched_targets_2026.csv`, `sched_N_2026.csv`, `sched_firststop_2026.csv`, `sched_meta_2026.json` | same | 2026 schedule extracts (N = full file rows, 1.95M). |
| `schedule_pre_post_report.txt`, `n_pattern_segments_report.txt`, `n_sequence_diff_report.txt`, `n_trips_true.csv`, `terminus_timeline_report.txt`, `brooklyn_tail_report.txt` | `src/geo/{schedule_pre_post,n_pattern_segments,n_sequence_diff,terminus_timeline,brooklyn_tail_test}.py` | Session 1–2: the May 17, 2026 forensics (NULL result on the 8 St pattern) + N true-trip table (S-bound x2; basis of latent-demand). |
| `route_calls_8st.csv` (99,425 rows) + `route_calls_R21_table.csv` | `src/geo/route_calls_8st.py` | **2026** de-duped calls at 8 St–NYU (R21) for N/Q/R/W, 01/01–07/16 (196 days): R 45,884 / W 25,015 / N 19,187 / Q 9,339. All rows are the base `R21` id (no N/S variants in this file). The 635 (14 St) section came up **empty** (gotcha #4). |
| `od_2026_report.txt`, `od_2025_report.txt`, `od_2024_report.txt` | `src/demand/od_2026_analysis.py` (run per year: `--file`) | Monthly per-day tables, **7-day-snapshot MoM % with big-jump flagger**, top partners, hourly profile + night/weekend splits, for the 4 complexes. The 3-year steady-state evidence. |
| `complex_name_timeline_report.txt` | `src/demand/complex_name_timeline.py` | Negative result: `8 St-NYU (R,W)` byte-identical across all 3 years — the complex name was never a reconfiguration marker. |
| `latent_demand_report.txt` | `src/demand/latent_demand.py` | **The crown jewel v1** — per-call ridership of the N where it is already local (night/weekend), projected onto weekday trips; scenarios S1/S2/S3 (+peak-weighted S3shaped). |
| `route_calls_8st_2025_report.txt` + `route_calls_R20_2025_table.csv` + `calls_8st_2025_monthly.csv` + `n_trips_2025.csv` (96,308 trips) + `w_trips_2025.csv` (47,494 trips) | `src/geo/route_calls_8st_2025.py` | **2025 full-year twin** of the 2026 forensics: call census at 8 St/14 St, monthly per-day calls, N trip-level local share by month×daytype×hour-bucket, and **route identity (path_id, origin→dest) by month** — the definitive 2025 pattern proof. |
| `route_calls_8st_2024_report.txt` + `route_calls_R20_2024_table.csv` + `route_calls_R21_2024_table.csv` + `calls_8st_2024_monthly.csv` + `n_trips_2024.csv` (96,558 trips) + `w_trips_2024.csv` (48,111 trips) | `src/geo/route_calls_8st_2025.py --file sched_2024_broadway_seg.csv --year 2024` (now parameterized) | **2024 full-year twin** — the third year of steady-state proof (N R01↔D43 + W R01↔R27 all 12 months; 2024 ≈ 2025 on every metric). `n_trips_2024.csv` carries `calls_R16..R24` per trip = the full BMT Broadway limited-stop table. |
| `n_trips_2026_report.txt` + `n_trips_2026_seg.csv` (54,427 trips) | `src/geo/n_trips_2026.py` | **2026 N-pattern twin** (full 8.4 GB file, 01/01–07/16): trip-level share of N trips calling R16..R24 (Times Sq..City Hall) by daytype×hour-bucket + by month + terminus census + schedule-file-number by month. Reproduces the known-good table below (wd-day: 8 St 2.3–2.9%, Canal 0.0–0.2%; night 8 St 69.3%; weekend 8 St 87.4–87.6%). Each (date,train,dir) group calls every stop ≤1x (max=1, 0 doubles) ⇒ group == trip. |
| `hourly_ridership_report.txt` + `hourly_daily_fare.csv` | `src/demand/hourly_ridership_analysis.py` | **Hourly-ridership 2025–26 analysis**: coverage per complex×year, sanity vs refs, student-fare share, Sept-semester jump, monthly YoY, hourly profiles. See the ⚠️ OMNY-transition note below. |
| `w_trips_2026_report.txt` + `w_trips_2026.csv` | `src/geo/w_trips_2026.py` | **2026 W forensics** (full 8.4 GB file, month by month): W = Astoria↔Whitehall (~98% of trips, paths N..S72R/N..N72R) for the entire span 2026-01-02..07-16, **100% of trips call 8 St every month, median 24 stops, p90 24**. Only change: Schedule File 1 → 22 in July. **Corrects the "monster from 2026-01-01" claim** — the monster is a post-07/16 re-plan event (Oct-2026 GTFS). |
| `entrances_4ap.csv` (27 rows) | MTA `i9wp-a4ja` (Session 8) | Entrance-level points for the 4 access points: **u14 12** (complex 607 + 602; `is_n_stop_entrance`=True on all u14 rows = the "N alight at 14 St" source set: R20 BMT + the adjacent 635 IND entrances — a strict BMT-only set would shorten the alight walk a bit more, so the reported N-rider savings is slightly conservative), **8st 8** (complex 16), **w4 6** (complex 167), **hub 1** (715 Broadway, geocoded). Drives both the OSM build's study bbox and the walkshed's Dijkstra sources. |
| `walkshed_grid.csv/.geojson` (5,112 cells @ 50 m) · `walkshed_buildings.csv/.geojson` (7,133 centroids) | `src/geo/walkshed_nyu.py` | Per-target walk minutes to all 4 APs (`t_8st/t_w4/t_u14/t_14n_alight/t_hub`), `alt_best`, `delta_N_walk` (= t_14n_alight − t_8st, the walk component of scenario B), `closest_subway`, `gap_class` (A/B/C/D on the 5-min rule), `snap_dist_m`, `in_campus`. Grid spans campus + 1.3 km ring around each AP. |
| `walkshed_isochrones.geojson` (12 polygons) + 12 `_iso_{ap}_{min}.geojson` | same | 5/10/15-min isochrone per AP = union of in-reach 50 m grid cells (own implementation — osmnx 2.x removed `isochrone`). |
| `walkshed_report.txt` (439 lines) | same | The written Phase-1 report (method, sanity checks, coverage, gap classes, N-rider savings, named-building table, caveats). |
| `viz/maps/walkshed_isochrone_map.png` · `walkshed_gap_map.png` | same | Fig 1: isochrones + campus + buildings; Fig 2: walk-time SAVED for an N rider per grid cell (RdYlGn, 0–12 min). |

## Known-good analysis numbers

### 2026 world (GTFS-verified, Sessions 1–2)
- **N** Astoria–Coney Island (post May 17): weekday daytime = **limited through BMT Broadway** (stops 14 St–Union Sq + Canal only; **0% of day-bucket trips stop 8 St–NYU** per GTFS feed — the 8 St + Prince skip); night (22–06) ≈ **75.9%** stop 8 St; weekend = **100%** stop 8 St in this live feed (vs 87% in the Socrata Jan–Jul file — the mid-2026 re-plan may have made the weekend N fully local at 8 St; small-sample feed, watch it).
- **W** (current, Oct 2026 GTFS): **44-stop monster** (86 St → West End → 4th Av → 3rd Av (Court) → BMT Broadway **all-local** → Times Sq → Broadway-7th Av → Astoria); logged `Line='N'`. ⚠️ **A mid-2026 change** — `w_trips_2026_report.txt` shows W was Astoria↔Whitehall (100% local at 8 St) for all of Jan–Jul 2026 in the Socrata file; the monster first appears in the live feed (Schedule File 22 re-plan, July).
- **R**: ~86% weekday at 8 St (all-day local on Broadway; the "all-Q/B termini" are short-turns, it transits the Broadway Line).
- **D**: 100% at W 4 St (owner's main train). **M**: 77% weekday at W 4 St.
- Scheduled headway at 8 St–NYU: ≈2.2–6 min daytime (any train), 13–20 min overnight.

### 2026 schedule file (Session 3, 01/01–07/16, 196 days)
- Calls per day at 8 St (both dirs): **N 50.7 wd (46.4 night / ~6 day) · Q 43.1 (all-but-none at night — Q is a NIGHT-LOCAL route at 8 St) · R 258 · W 185.3; weekend: N 216 · Q 63.5 · R 174.4 · W 0** (W weekend = West-End short-turns that never reach 8 St). W absent on 5 holiday weekdays (185.3 = 25,015/135).
- 8 St OD per service day (2026, 56 od-days): wd **12,435 board / 12,988 alight**; we 10,260 / 10,865.

### 2025 schedule file (Session 3+, full year 2025 — the definitive pattern proof)
- **N = Astoria (R01) ↔ Coney Island (D43) all 12 months** (dominant paths N..S34R / N..N33R; small short-turns to 63 St (N10), 96/86 St, Times Sq).
- **W = Astoria (R01) ↔ Whitehall (R27) all 12 months** (paths N..S72R / N..N72R; weekend W is mostly West-End short-turns → only 992 weekend calls at 8 St).
- N trip-level 8 St local share: **weekday day ≈ 1.5–2.6% · night 73.9% · weekend 90.4%**; monthly R21 share 0.195–0.417 (seasonal only, **no structural break in any month**).
- 8 St calls/day at 8 St: **N 73–107 · Q 18–59.5 · R 218–240 · W 154–187** — smooth seasonality, no break.
- **N (2025) ≈ N (2026)** on every comparable metric (47 vs 52 wd calls/day; 195 vs 216 we) → **year-over-year steady state**.

### 2024 schedule file (Session 5 — the third year of steady-state proof)
- 3,289,098 rows → 3,213,940 after de-dup; 366 service days (01/01–12/31).
- **N = 96,558 trips (48,126 S / 48,432 N)** — R01↔D43 the dominant path **all 12 months** (2,063–2,354/mo per direction; small short-turns to 86 St (N10), 96 St (Q05), Times Sq).
- **W = 48,111 trips — R01↔R27 (Astoria↔Whitehall) all 12 months** (~1,800–2,064/mo per direction, paths N..S72R/N..N72R).
- 8 St calls: **N 11,929 wd (am 165 / day 388 / pm 330 / night 11,046) · 21,208 we** · Q 10,204 wd (all night) / 4,273 we · R 66,437 / 18,177 · W 46,871 / 372.
- N trip-level 8 St share: wd am 1.4% / day 1.5% / pm 1.6% / night 72.4%; weekend 95.1–95.2% (all buckets).
- **2024 ≈ 2025 on every comparable metric** (N trips 96,558 vs 96,308; 8 St N-wd calls 11,929 vs 12,323; local shares within 1–2 pts; W identical) → **the steady state predates 2024**.

### Hourly ridership 2025–2026 (Session 6) — and the OMNY transition ⚠️
- **Sanity passes**: 2025 totals match independent MTA daily-ridership refs ~100% (8 St 4,312,207 vs ~4.31M; W 4 St 11,333,756 vs 11.33M; 14 St 24,527,632 vs 24.5M; Canal 12,159,113 vs 12.16M).
- **OMNY transition (the big 2026 change in this dataset)**: OMNY share of boardings climbs smoothly from ~91–96% (2025-11) to **99.7–99.9% (2026-05 onward)** at all 4 complexes (MetroCard ~15–25% of 2025 volume → <1% by mid-2026) — the MetroCard phase-out. **Consequence: raw 2026-vs-2025 YoY on hourly totals is distorted.** 8 St looks +70–77% (Jun–Sep 2026) and Canal looks −60–73%; splitting by `payment_method` shows the 8 St growth is mostly in the OMNY row (and exceeds the MetroCard loss ⇒ a real growth component) while the Canal "collapse" is mostly the MetroCard rows vanishing. The independent OD shows the same direction, more muted (8 St 2026 +0–23% YoY; Canal stable) ⇒ **use 2025 as the baseline year for seasonality; read 2026 YoY through `payment_method` / the OD**.
- **Student lens**: OMNY-Students = 2.5–2.8% of 8 St boardings (2025/26) — comparable to W 4 St (2.7–2.9%) and Canal (3.2–3.5%); 14 St highest (5.1–5.6%). 8 St is *not* an outlier student-fare station by this metric.
- **Semester jump (hourly)**: Sept 1–14 vs Aug 18–31 per-day: 8 St +8.6% (2025) / −1.4% (2026, Aug-2026 base already elevated); 14 St +10.9% / +26.2%; Canal +4.6% / (n/a — the 2026 Aug anomaly above).
- **Coverage**: 8 St 2025 362/365 days; **8 St 2026 220/281 (61 missing, scattered)**; W 4 St 2025 341/365 (24 missing, incl. Nov–Dec); 14 St full; Canal 2026 ends 10/04.

### The N's limited-stop pattern on BMT Broadway (the "why" — trip-level % of N trips calling each stop, 2024 / 2025 / 2026 Jan–Jul)
| window | Times Sq | 34 St | 28 St | 23 St | 14 St | **8 St–NYU** | Prince | Canal | City Hall |
|---|---|---|---|---|---|---|---|---|---|
| wd am(07-10) | 98.2 / 98.6 / 100 | 98.2 / 98.6 / 100 | 1.4 / 1.5 / 2.3 | 1.4 / 1.5 / 2.3 | 98.2 / 98.6 / 100 | **1.4 / 1.5 / 2.3** | 1.4 / 1.5 / 2.3 | 0.0 / 0.1 / 0.0 | 0.0 / 0.1 / 0.0 |
| wd day | 98.2 / 98.6 / 100 | 98.2 / 98.6 / 100 | 1.5 / 2.6 / 2.5 | 1.5 / 2.6 / 2.5 | 98.2 / 98.6 / 100 | **1.5 / 2.6 / 2.5** | 1.5 / 2.6 / 2.5 | 0.0 / 2.1 / 0.0 | 0.0 / 2.1 / 0.0 |
| wd pm(16-22) | 98.0 / 98.4 / 100 | 98.0 / 98.4 / 100 | 1.6 / 1.7 / 2.9 | 1.6 / 1.7 / 2.9 | 98.0 / 98.4 / 100 | **1.6 / 1.7 / 2.9** | 1.6 / 1.7 / 2.9 | 0.0 / 0.2 / 0.2 | 0.0 / 0.2 / 0.2 |
| wd night(22-06) | 95.3 / 95.8 / 82.6 | 95.5 / 95.8 / 88.4 | 72.4 / 73.9 / 69.3 | 72.4 / 73.9 / 69.3 | 95.5 / 95.8 / 88.4 | **72.4 / 73.9 / 69.3** | 72.4 / 73.9 / 69.3 | 61.3 / 57.1 / 59.3 | 61.3 / 57.1 / 59.3 |
| weekend (day) | 98.0–98.1 / 98.0–98.1 / 84.3 | 100 / 98.1 / 87.4–87.6 | 95.1–95.2 / 90.3–90.5 / 87.4–87.6 | same | 100 / 98.0–98.1 / 87.4–87.6 | **95.1–95.2 / 90.3–90.5 / 87.4–87.6** | same | 4.8 / 3.9 / 3.1–4.2 | 4.8 / 3.9 / 3.1–4.2 |

**Reading:** in weekday day the N runs a **limited pattern** — express stations (Times Sq) + two transfer-hub exceptions (34 St, 14 St) — and skips **all** local-only stops below 14 St (8 St–NYU, Prince, Canal, City Hall; 28/23 St mostly). At night it flips to local through 8 St + Prince (69–74%); weekends local through 8 St + Prince (87–95%) but still skips Canal/City Hall on ~95% of weekend-day trips. **The mid-2026 re-plan added a weekday-day Canal stop (Oct GTFS: downtown pattern 14 St→Canal) without touching the 8 St + Prince skip.** Independent confirmation: MTA `station_entrances.csv` — 8 St–NYU "Daytime Routes" = **"R W"** only; 14 St = "4 5 6 L N Q R W".

### Q short-turns (2024 file, 105,217 Q segment trips)
- Q05 = **96 St** (IND Second Av, Brooklyn); D43 = Coney Island. Top origin/dest: D43↔Q05 (46,542/46,456); ~5k Brooklyn-only D40↔Q05; ~1.2k Q05→R31. Even short-turned, origin/dest fields still say Q05/D43.
- **Weekday day: 85.5% of S-bound trips end at 14 St** (last-3 = Times Sq/34 St/14 St) and **85.3% of N-bound end at 57 St** (last-3 = 34 St/Times Sq/57 St) → the daytime Q **never goes below 14 St** (8 St call share = 0.0% in all day buckets).
- Night: 65.4% of Q trips call 8 St (the full local runs; ~12% of S-day-bound also run local through 8 St→Prince at night); weekend: 4.3–5.0% (day) / 63.3% (night).

### The three-year steady state (the headline)
- 3 years of monthly 8 St / 14 St / Canal / W 4 St OD snapshots: smooth seasonality (winter low → spring up → summer low → **Sept +20–28% = NYU fall semester** → winter down). **No structural break in any month, in any complex, in any year** — while the MTA re-planned the Broadway Line in **mid-2026** (W → 44-stop monster + N gains the Canal stop; both after the 07/16 end of the 2026 file, first visible in the Oct-2026 live GTFS). **The N's limited-skip of 8 St is a 3+ year steady state, not a recent change** — the mid-2026 re-plan is the most recent Broadway-Line change and it left the 8 St skip untouched → this is a **policy-design question**, not a natural experiment.

### Latent demand v1 (2026; the Wolk mirror)
Per-call N+Q ridership where the N is already local: wd-night 9.7/5.9 (board/alight) · wd-day 26.9/29.2 (current R/W-scale reference) · weekend-day 25.3/30.0.
Projecting onto 268 weekday N trips (hours 06–22): **S1 +2,168 · S2 +5,655 · S3 +6,014 · S3shaped +6,293 new boardings/weekday day** (≈ +17% / +45% / +48% / +51% on top of the current 12,435 wd boardings; similar alightings). S3 "station-parity" is the defensible headline.

### Phase 1 walksheds (Session 10 — the PBF-built OSM walk network, 1.34 m/s uniform)
- **Network**: 56.9M file nodes → 235,243 in study bbox (4.15 × 4.37 km) → **31,029 graph nodes / 72,818 edges** (13,407 walkable ways; 88% footway); median travel_time/length = 0.7463 s/m (≡ 1/1.34); UTM 18N scale deviation 0.03%; AP nearest-node distances 4/11/19/21 m.
- **Campus** (hull of Washington Square Park + 32 NYU-named features, clipped to the rect; 189 grid cells): 0.47 km². Straight-line AP checks: 8st↔715B hub 0.16 km (adjacent) · 8st↔W4 0.70 · 8st↔14St 0.55. Grid snap p95 = 156 m (park-interior cells snap to the edge — expected).
- **Coverage (share of CAMPUS area)**: 8 St ≤5/10/15-min = **43.9 / 97.9 / 99.5%** (campus mean 5.2 min) · 14 St 8.5 / 59.3 / 99.5 (8.9) · W 4 St 36.5 / 95.2 / 99.5 (6.0) · 715B hub 37.6 / 92.1 / 99.5 (6.0). Isochrone areas km² (5/10/15): 8st 0.4/1.6/3.6 · u14 0.6/1.8/3.9 · w4 0.6/1.8/3.8 · hub 0.3/1.3/3.1.
- **The campus is split ~50/50 between 8 St and W 4 St** for closest station: 8st **42.9%** of campus (25.6% of all study area) vs w4 43.4% vs u14 13.2%. 8 St's edge is small but real (mean 5.2 vs 6.0 min; 43.9% vs 36.5% within 5 min).
- **Gap classes (5-min rule; share of campus)**: **A = 36.0%** (8 St is the ONLY convenient stop) · B 7.9% · C 37.0% · D 18.5%. Buildings (7,133): A 299 / B 105 / C 1,694 / D 4,941; in-campus-rect: A 111 / B 50 / C 301 / D 115.
- **N-rider walk saved** (t_14n_alight − t_8st): campus area median **5.0 min** (p25 2.1 / p75 5.1); 79.8% save >1 min; 73.4% save >3 min; 15.4% are worse off. Campus buildings median 3.7 min; 23.6% lose time (the north-campus half sits closer to 14 St). Named landmarks (report table, sorted by 8 St walk): **Tisch 0.2** · Meyer Hall 1.1 · Weinstein 1.9 · **Silver 2.8** — closest to 8 St for all of them; the park's west-edge **Bobst 5.7 / Kimmel 5.7** tip marginally toward W 4 St (5.3/4.9).
- **Caveats**: building centroids not doors (±20–40 s on big footprints); campus boundary = feature hull (approximate); uniform 1.34 m/s (no crossings/park-cut-through differentiation); the "14 St alight" source set = the whole complex (BMT R20 + adjacent IND 635 entrances) so the reported N-rider savings is slightly conservative; **shuttle wait/ride NOT modeled** (intervention E = the side quest); geometry is semester-identical but DEMAND is the seasonality question (Phase 3/4); service frequency not in these numbers (Phase 4).

## ⚠️ data.ny.gov Socrata API quirks (cost hours — do not re-learn)

1. **OData works with `$`-prefixed params only**: `https://data.ny.gov/resource/{id}.json?$where=…&$limit=N`. `$top` is **rejected**; `where=`/`limit=` (no `$`) are **silently accepted then ignored**. Paging via `$limit` + `$offset` (or `$skiptoken`). `$limit=50000` works.
2. **`api/views/{id}/rows.csv?where=…` SILENTLY IGNORES `where`** on data.ny.gov (proved: a `borough='Staten Island'` filter returned Manhattan/Brooklyn rows). Never trust unfiltered CSV probes.
3. **`accessType=DOWNLOAD` full-file streams** run ~7 MB/hr and die mid-file with an HTTP-500 JSON blob (OD file, 2026 schedules file). **`accessType=DOWNLOAD` + `$where` is rejected outright** ("Unrecognized arguments [accessType]") — filtered data comes via the JSON endpoint + paging. Keep partial files — rows before the blob are intact.
4. **Cold starts on big datasets take 45–90 s** (the 84M-row schedules datasets time out on small probes; budget for it, or use a count query as the warm-up).
5. **JSON omits null-valued keys** — write CSVs by projecting onto the canonical column list (fixed in `pull_oadata.py` 2026-10-17).
6. The OD dataset's `station_complex` strings include route letters (e.g. `8 St-NYU (R,W)`); hourly-ridership likewise. Filter with `contains()`.
7. **SoQL rejects date filters on `calendar_date`-type columns** — both `>=`/`<` date literals and `contains()` → HTTP 400 (`count(1)` and text-col filters work). When in doubt, pull everything and slice in pandas (522k rows took seconds to parse; the hourly pull was the move).
8. **Socrata catalog-v1 API shape:** `q=` search returns results under `results[].resource.id` (not `meta.id`); a direct id lookup returns the object WITHOUT `meta` timestamps. For publish dates use `data.ny.gov/api/views/{id}` (`createdAt`/`publicationDate` epoch seconds).
9. **pandas 3.0.6:** reindex a MultiIndex Series only onto the *identical* groupby-produced MultiIndex (reindex after `reset_index()` → `ValueError: Buffer dtype mismatch`, expected 'Python object' but got 'long'); use `include_groups=False` in `apply`/`agg`; no `.dt` on SeriesGroupBy. (Bit the 2026 W forensics once, and the 2026 N scan once.)
10. **pandas 3.0.6:** `pd.period_index` (lowercase) was **removed** → use `pd.PeriodIndex`. (Bit the hourly-ridership analysis once.)

## ⚠️ OSM / PBF / osmnx gotchas (Sessions 8–10 — do not re-learn)

1. **Every live OSM API was degraded/down on 2026-10-18/19** (Overpass instances 406/502 with EMPTY 200 bodies — the puller's retry loop read the empties as success and burned the whole budget; OSM `/map` 0-element responses; NYC Open Data Tyler views empty). The Geofabrik static PBF is the Phase-1 source. `src/ingest/pull_osm_nyu.py` (the Overpass path) is kept and can be re-tried later — it writes the SAME output files, so the rest of the pipeline is path-agnostic.
2. **2026 Geofabrik PBF format facts** (all in `pbfparse.py`'s module docstring — the verified reference): 2026 files **omit the `PBF\x01` magic** (reader accepts both); blob lengths are BIG-ENDIAN; zlib field 3 = stored blocks (stdlib `zlib` suffices); dense `keys_vals` are PLAIN varints in osmium 1.16 (`0` = node delimiter; classic files delta/zigzag'd them — the `dense_kv_plain=True` flag); ids/lat/lon/refs/memids are delta+zigzag; OSM node ids reach **~14.3B** in 2026 files (never sanity-check against pre-2025 priors); files are type-ordered nodes→ways→relations (`Sort.Type_then_ID` optional feature — both test files have it).
3. **Two parser bug-classes that passed casual checks**: (a) the dense `keys_vals` stream position **persists across nodes** (a per-node reset silently gave every node node #0's tags); (b) dense groups carry group-kind `"dense"` but yield objects of kind `"node"` — a kinds-filter on the raw group kind silently skips ALL nodes.
4. **pyproj 3.x: `Transformer.from_crs()` no longer takes `always=`** (removed in 3.0; `transform(x, y, radians=False)` is always-on). For EPSG:4326→32618 the axis order is (lat, lon).
5. **The osmnx 2.x graphml contract (bit us on round-trip)**: `ox.save_graphml` **stringifies every node/edge attribute value** before `nx.write_graphml`; the load side (`_convert_*_attr_types`) calls `.startswith()` on every value, then re-types the known ones (x/y/osmid → float/int; length/speed_kph/travel_time → float). A hand-rolled writer emitting natively-typed floats/ints produces a file `ox.load_graphml` **cannot read** (AttributeError: 'float' object has no attribute 'startswith'). Mirror save_graphml exactly: stringify everything, None → `""`. Also: the XML writer rejects `None` values outright (unnamed ways); and the graph-level **`crs` attribute must be present** (the walkshed reads `G.graph.get("crs")`). Verified: parallel edges survive as MultiDiGraph keys; both arcs written per undirected segment.
6. **`ox.nearest_nodes` on a projected graph requires scipy** — an OPTIONAL osmnx dependency; ImportError without it. Installed in `.venv` (1.17.1).
7. **networkx `G.nodes(data=True)` / `G.edges(data=True)` yield TUPLES** — `(node, datadict)` / `(u, v, datadict)`; subscripting the tuple with a string crashes ("tuple indices must be integers"). In a MultiDiGraph, `G.edges` yields 3-tuples — use `keys=False` where you want pairs.
8. **GeoPandas 1.2**: no `GeoSeries.sintersects` (use `.intersects` — vectorized via shapely ufuncs, fast for ~1e4 points vs one polygon); and `GeoDataFrame.buffer()`/`.union()` are **ROW-level** (DataFrame semantics — `gdf.buffer(1300)` returns a DataFrame; `.bounds` unpacks to column-NAME strings) — operate on `.geometry.iloc[0]` when you want a single shapely geometry. An empty feature file has no non-geometry columns, so `gdf.get("name", "")` returns the bare string default ("".str → AttributeError) — guard with `"name" in gdf.columns`.
9. **The numpy string-dtype trap (cost one wrong 0.0% report line)**: `np.full(n, "?")` makes a **U1** array — assigning `"8st"` silently **TRUNCATES** to `"8"`. Use `dtype=object` for label arrays. Related: `np.array([(genexpr)])` builds a 0-d object array wrapping the un-iterated generator — use a list comprehension.
10. **The closure-shadowing trap**: a module-level `def feature(...)` helper + a local `study, feature = ...` inside `main` → any nested callback resolves `feature` to the LOCAL (a bbox tuple) and `feature(geo, …)` explodes ("'tuple' object is not callable"). Rename the local, or the helper.
11. **Walk-filter parity**: the PBF build mirrors osmnx 2.1.1's `walk` Overpass filter (`.venv/.../osmnx/_overpass.py:101`) with **substring** checks, because Overpass `!~` is UNANCHORED substring match (`highway!~"no"` also matches `disused:footway`… no — it matches any value CONTAINING "no"; mirrored exactly). Odd 2026 values (`disused:footway`) pass identically on both paths — parity, not a bug.
12. **UTM 18N (EPSG:32618) is the right CRS** for this corner of Manhattan — osmnx's own `project_graph` picks it (`_determine_UTM_zone_epsg`). Plain Web-Mercator (EPSG:3857) would bias every distance by sec(40.73°) ≈ **1.32×** and corrupt the 5/10/15-min cutoffs. Measured UTM-vs-geodesic deviation over the AP pairs: 0.03% (NY). (For the Bremen testbed the same CRS is ~24.5% distorted — fine for a code-path smoke test, meaningless for real numbers.)
13. **The walkshed script had NEVER run** (its inputs never existed while the APIs were dead) — the full-pipeline bremen test flushed 5 latent bugs in its report/map code paths (U1 truncation, genexpr array, row-level gdf ops, string-wrapped GeoSeries bounds, missing-method guesses). **Always smoke-test on the bremen testbed before spending a long run.**

## Still to pull

> NOTE (Session 6): the 2026 hourly dataset shows the MetroCard phase-out (OMNY share ~95%→99.8% by mid-2026). Raw 2026-vs-2025 YoY on hourly totals is distorted; see the known-good hourly section.
- ~~**Hourly ridership**~~ — ✅ **DONE (Session 5)**: pulled from `5wq4-mkjj` (the 2025+ edition — the `wujg-7c2s` in the old item was the 2020–2024 dataset, the wrong one for 2025+), 4 complexes, 522,098 rows, full daily coverage → `hourly_ridership_2025_2026_targets_oadata.csv`. Scripted student-lens/semester analysis ✅ **DONE (Session 6)** → `hourly_ridership_analysis.py` + `hourly_ridership_report.txt` (incl. the OMNY-transition discovery, see the known-good section above).
- **Daily ridership `vxuj-8kew`** (2020–2025) — independent cross-check of the OD steady-state story.
- **NYU shuttle** (Passio Go) — Firebase backend is deactivated; the NYU page is JS-rendered; time-boxed side quest (intervention-E baseline only).
- ~~**2024 broadway seg**~~ — ✅ **DONE (Session 5)**: 3,289,098 rows verified; the 2024 N-pattern twin ran (no transition — the steady state predates 2024).
- Optional: full 2025/2024 schedule files (15–18 GB each) if later phases want any-stop coverage; the segment pulls answer the 8 St question and are far leaner.
- 2023/2022/2021 schedule datasets (`7pnn-mafy`/`rq86-r8pt`/`y63v-kht3`) only if the steady-state story needs to extend beyond 3 years.
- Optional: probe what the **July-2026 Schedule-File-22 re-plan** contained (the only 2026 event in the Socrata file — likely where the W monster + the N's weekday-day Canal stop were planned; the live GTFS shows the results).
