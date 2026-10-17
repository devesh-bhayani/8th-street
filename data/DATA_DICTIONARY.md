# Data Dictionary

Every asset on disk, what it contains, how it was pulled, and the gotchas.
Updated 2026-10-17.

## Raw data (`data/raw/` — gitignored)

| File | Contents | Provenance / status |
|---|---|---|
| `gtfs_subway.zip` (5.6 MB) + `gtfs_subway/` | MTA regular subway GTFS: 10 CSVs. **Calendar window 2026-05-26 → 2026-10-31** (20,621 trips, 565,093 stop-times). This is the **post-May-17-change** feed. | `rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip`. ⚠️ `agency.txt` lacks `dist_unit` → **gtfs-kit `Feed()` raises**; parse with pandas. ⚠️ Regular feed has **no pure-weekend service rows** (weekends are in the supplemented feed). |
| `gtfs_supplemented.zip` (20.7 MB) + `gtfs_supplemented/` | Live 7-day supplemented GTFS. | Same S3 host. Contains weekend + late-night service. |
| `station_entrances.csv` (280 KB) | MTA entrance-level dataset: exact entrance lat/lon, **Daytime Routes**, Complex ID, Constituent Station, Station ID, GTFS Stop ID. | `data.ny.gov` `i9wp-a4ja` (full-file download; worked fine). 8 St–NYU = complex **16**, constituent station 16, GTFS stop **R21**, Daytime Routes **"R W"** (pre-May labeling — possibly stale vs the May change). |
| `subway_od.csv` (1.29 GB) | MTA **Subway Origin–Destination Estimate** (`28vm-gjqr`), streamed via `accessType=DOWNLOAD`. **Contains Jan 2026 ONLY** — 6,544,831 rows (file ends mid-download; a Socrata HTTP-500 JSON blob is appended at EOF but all data rows are intact — see `od_meta_jan2026.json`). Columns: `Year, Month, Day of Week, Hour of Day, Timestamp, Origin Station Complex ID/Name/Lat/Lon, Destination …, Estimated Average Ridership, Origin/Destination Point` (16 cols). Complex names carry route letters, e.g. `8 St-NYU (R,W)`. | Streamed at ~7 MB/hr and **died after January** (2026 edition appears to start Jan 2026). **Feb–Oct 2026 must be pulled via the OData API** (see quirk #1) — planned pull for the 3 target complexes keeps this tractable. |
| `mta_schedules_2026.csv` (8.4 GB) | `g8es-h7gb` "MTA Subway Schedules: 2026" — **every scheduled stop of every trip** (23 quoted cols: Service Date, Service Code, Train ID, Line, Trip Line, Direction, Stop Order, GTFS Stop ID, Arrival/Departure Time, Date Difference, Track, Division, Revenue Service, Timepoint, Trip Type, Path ID, Next Trip …, Supplement/Schedule File #, Origin/Destination GTFS Stop ID). MTA updated it 2026-10-13. **File is sorted by Service Date.** Download stalled (07/16/2026 is the last complete row; a 500 JSON blob sits at EOF, all rows complete up to that point). **The entire PRE-change window (01/01–05/16) is fully contained** (40% of file ≈ 03/20, 70% ≈ 05/19); post-change coverage = 05/17–07/16. GTFS Stop IDs here are **station-level** (R21, A32, D20, 635, L03, …). | Full-file stream; stalled, **kept as-is** (479 GB free disk). No re-download needed: pre-change window is complete, and post-change patterns are already covered by the GTFS feed (2026-05-26+). |
| `sched_download.log`, `subway_od_download.log` (0 B) | curl logs from the two full-file streams. | — |

## Station / complex ID key (the 3 targets)

| Station | GTFS stop_id (BMT/IND) | OD complex ID | OD complex name (as labeled) |
|---|---|---|---|
| 8 St–NYU | **R21** (platforms R21N/R21S) | **16** | `8 St-NYU (R,W)` |
| W 4 St–Wash Sq | **A32, D20** (+N/S) | **167** | `W 4 St-Wash Sq (A,C,E,B,D,F,M)` |
| 14 St–Union Sq | **R20** (BMT), **635** (IND), **L03** (L) | **602** | `14 St-Union Sq (4,5,6,L,N,Q,R,W)` |

Note the **same station name can appear under multiple stop_ids** (R20 vs 635 at 14 St; that's the "14 St anomaly": the N's daytime call is on the BMT id **R20**, while IND-based checks looked for 635/L03). Always filter by the full ID set, never a single id.

## Processed (`data/processed/` — gitignored)

| File | Made by | Contents |
|---|---|---|
| `trip_patterns_regular.txt` / `_supplemented.txt` | `src/geo/trip_patterns.py` | Stop-share of every route by day-type; N hour-bucket stop-share at 8 St–NYU; downtown segment patterns; termini. **The authoritative pattern facts** (N: 0% of weekday day trips stop 8 St–NYU; 100% weekend; 75.9% of night bucket; W 100%; R 86% weekday). |
| `patterns_summary.json`, `target_stops.csv`, `callers.csv`, `headways.csv`, `headways_any_train.csv`, `sequences_*.csv` | `src/geo/extract_patterns.py` | Pattern-level aggregates, headways per station/hour, example stop sequences. (gtfs-kit based — re-runnable but keep `trip_patterns.py` as the source of truth.) |
| `od_targets_jan2026.csv` | `src/ingest/extract_big_csvs.py` | All Jan 2026 OD rows touching the 3 target complexes (171,559 rows). |
| `od_meta_jan2026.json` | same | Row counts, year/month histogram (Jan 2026 only), complex id→name map, timestamp span. |
| `sched_targets_2026.csv` | same | Every scheduled stop of any train calling the 3 target stations (Jan → 07/16/2026). |
| `sched_N_2026.csv` | same | Every stop of every **N** trip (full sequences, Jan → 07/16/2026) — the before/after of the May 17 change in scheduled service. |
| `sched_meta_2026.json` | same | Date span, rows-per-line, counts. |

## Known-good analysis numbers so far (2026 world, GTFS-verified)

- **N** Astoria–Coney Island (post May 17): weekday **daytime = express through BMT Broadway** (stops 14 St–Union Sq then Canal St only; **0% of day-bucket trips stop 8 St–NYU**); night (22–06) ≈ **75.9% stop 8 St–NYU**; weekend = **100%**.
- **W** Astoria–Whitehall: **100% local at 8 St–NYU** (Manhattan-only service).
- **R** Forest Hills–Bay Ridge (+202 Whitehall↔Bay Ridge): **86%** of weekday trips stop 8 St–NYU.
- **D** Norwood–Coney Island: **100%** stop W 4 St (owner's main train; unchanged by the May change).
- **M**: 77% weekday at W 4 St; weekend M goes elsewhere.
- Scheduled headway at 8 St–NYU: ≈2.2–6 min daytime (any train), 13–20 min overnight.

## ⚠️ data.ny.gov Socrata API quirks (cost an hour — do not re-learn)

1. **OData works with `$`-prefixed params only**: `https://data.ny.gov/resource/{id}.json?$where=…&$limit=N`. `$top` is **rejected**; `where=`/`limit=` (no `$`) are **silently accepted then ignored**. Paging via `$limit` + `$offset` (or `$skiptoken`).
2. **`api/views/{id}/rows.csv?where=…` SILENTLY IGNORES `where`** on data.ny.gov (proved: a `borough='Staten Island'` filter returned Manhattan/Brooklyn rows). Never trust unfiltered CSV probes.
3. **`accessType=DOWNLOAD` full-file streams are slow (~7 MB/hr) and die mid-file with an HTTP-500 JSON blob** (happened to both the OD file and the schedules file). Use OData filtered pulls for anything big; keep the partial files — the data rows before the blob are intact.
4. The OD dataset's `station_complex` strings include route letters (e.g. `8 St-NYU (R,W)`); hourly-ridership likewise. Filter with `contains()`.

## Still to pull

- **OD Feb–Oct 2026** for complexes 16 / 167 / 602 (OData, month-scoped) — the natural-experiment payload.
- **Hourly ridership `wujg-7c2s`** for the 3 complexes, 2025–2026 (student fare class lens) — first confirm 2025/2026 presence + exact complex strings.
- **NYU shuttle** (Passio Go) — Firebase backend is deactivated; the NYU page is JS-rendered; time-boxed side quest (intervention-E baseline only).
