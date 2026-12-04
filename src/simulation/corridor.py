#!/usr/bin/env python
"""
Phase 4 — the corridor v2: the fully-measured service world, built from the
MTA's official PUBLISHED planning timetables instead of the Oct-2026 GTFS
feeds (v1).

Why v2 (sessions 16-19)
------------------------
The GTFS feeds' running times are machine-generated and padded
~1.6-2.5x on BMT local segments (14 St->8 St: plan 1.5 min vs GTFS 3.0-3.5).
The planning files ARE the MTA's published timetable — the world riders
experience. v2 also widens the stop universe from the 32-stop node slice to
the full-route USE_STOPS (470 base ids = 32 node/range stops ∪ every stop
of the 424 demand-referenced complexes ∪ Q01), because the node slice
left 95.8% of sim_demand's 982,968 cells un-servable (session 18).

Time-layer sources (locked)
---------------------------
BMT Broadway/Astoria (N/Q/R/W):
    data/raw/sched_2025_full_dedup.csv
    Socrata q9nv-uegs "MTA Subway Schedules: 2025", full year 2025
    (the BASELINE year), USE_STOPS filter, version deduped
    (11.34M rows -> 9.99M; 746 multi-version (line,date) pairs removed).
    WHY 2025 NOT 2026: the 2026 file's BMT rows are POST the mid-2026
    re-plan — its ~130 schedule_file_number re-issues overlap dates, and
    its limited N calls the Canal limited platform Q01 on January-2026
    dates (session-18 trace: 0N 0545 DIT/STL on 01/15/2026). The owner's
    baseline is 2025.
Non-Broadway 18 lines (1..6X, 7, 7X, A..M, FX, L):
    data/raw/sched_2026_full_dedup.csv
    extracted from the 8.4 GB official 2026 file (01/01..07/16/2026),
    18 lines x USE_STOPS, version deduped (31.77M -> 27.17M). 3-yr steady
    state (sessions 5-6 twins) => 2026 H1 == 2025 service for these lines.
GTFS is DEMOTED to provenance: stops.txt (station names — choice.py reads
it directly), station_entrances.csv (complex map), OSM walk graph. Never
for times.

Conventions & caveats (measured, do not re-learn)
-------------------------------------------------
* Planning files return BASE stop ids (Socrata convention — verified zero
  suffixed ids in every pull), so no N/S expansion for the world.
* `Line` mislabels (W as N in 2025; 6 as 6X, 7 as 7X, F as FX, 2 as 5,
  5 as 2 in 2026) — line attribution = `trip_line` ONLY.
* direction column is "N"/"S"; dir 1 = "S" (v1 GTFS convention: 1=south).
* times: 2025 ISO "2025-01-01T00:22:00.000"; 2026 MTA
  "01/01/2026 09:58:30 AM" + date_difference (0/1; 99 rows carry -1).
  Absolute minutes from service_date, past-midnight safe.
* arr is measured on only ~7-8% of rows and STOP-DEPENDENT (MTA
  timepoints: 8st/14st/49st = 0.000%, Canal local R23 = 26.8%, Q01 =
  7.6%); dep measured ~97%. karr := measured arr, else dep - dwell_synth,
  with dwell_synth = per-(line,stop,dir) median [n>=30], else
  per-(line,node,dir) [n>=30], else per-(line,dir) [n>=30], else 50 s
  (Wolk) — CAPPED (session 21): the dwell table excludes trip-ORIGIN rows
  (planned turnaround holds are quantized-long, e.g. R north @ 34 St
  p50=p90=300 s); measured-stop medians cap at 2 min; the extrapolating
  node/line levels (busy-timepoint averages, 90-120 s Canal-centric)
  cap at the Wolk 50 s, because the 90 s dep->dep block 14st<->8st has
  no room for them (uncapped they collapsed that leg to 0.0/0.5 min);
  the synthesized arr is finally clamped to the previous in-trip dep
  (physical floor; guards the file's tight blocks, e.g. 28st->34st =
  60 s). Consequence: legs into the zero-arr stops read dep->dep - 50 s
  (~40 s on the 8st<->14st block — the anchor 1.5 min minus the implied
  50 s planning dwell); legs into busy measured stops carry
  (dwell_true - dwell_used) ±20-40 s noise, unbiased in the sample
  mean. Headway gaps at zero-arr stops are exact (all trips syn from the
  same median) and carry ±1 dwell-sigma at partial-arr stops.
* The 2026 file's 05/12/2026 re-issues contain every call twice (MTA file
  generator artifact; rows/call = 2.00 in every version of every line,
  1.00 on 05/11) — the dedup file has the exact duplicates removed
  (session 21); 05/12 is the only affected date and the rep-day (March)
  world is unaffected either way.
* Session-22 source defects (measured in the rep-day slices, root-caused in
  the 8.4 GB file): (1) a past-midnight call is occasionally published with
  the PRE-midnight date + date_difference = 0 on one timestamp (dep
  03/07 12:01 AM dd=0 against arr 03/07 11:58 PM dd=0; neighbors 03/08
  dd=1; the 02/21 + 04/25 re-issues of the same row read 11:58 PM dd=0) —
  the dep parses ~24 h early; repaired +1440 in _split_trips (dep < arr
  within a call, or dep < prev(dep) - 5 min; 31 + 36 rows in the 2026
  slice, 0 in 2025). (2) dep is BLANK exactly at terminus / one-stop calls
  (5,947 / 27,638 rep-day rows in 2025 / 2026; zero mid-trip) — synthesized
  dep = arr + dwell (the same capped chain as karr) instead of the v1
  backfill from the previous stop (which sat before the measured arr — the
  -2.0-min dwell cluster at the W/R Whitehall termini), then a physical
  floor kdep >= karr. Effect: one-stop terminus calls v1 dropped are
  recovered, so world trip counts drift by a few trips vs the pre-fix
  build.
* trips = (date, train_id, direction), split on a stop double-call or a
  >180-min gap (the audit's rule); trips calling zero corridor nodes are
  excluded (v1 parity). Range stops R14/R15/R28/R29 are complex keys, not
  transfer nodes (v1 parity: 10 BMT nodes + w4 only).
* world rows keep the v1 shape EXACTLY (choice.py stays byte-identical):
  trip_id, dir, hour, nodes, dwells, runs, keys, karr, kdep.
  hour = first dep hour (arr fallback) — v1 used first arr; dep is 97%
  filled so this is the more honest clock.

Representative days (locked session 18; mid-March, no holidays,
season-invariant — seasonality lives in the demand layer):
  2025 BMT file:  Wed 2025-03-05 (weekday) + Sat 03-08 + Sun 03-09
  2026 other file: Wed 2026-03-04 (weekday) + Sat 03-07 + Sun 03-08
  weekend world = Sat + Sun pooled (v1 convention).

Output: data/processed/corridor_meta.json (v2 provenance + anchors).
"""
from __future__ import annotations

import gc
import json
import os
import re
import time

import networkx as nx
import numpy as np
import pandas as pd
import osmnx as ox

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCHED_2025 = os.path.join(PROJECT, "data", "raw", "sched_2025_full_dedup.csv")
SCHED_2026 = os.path.join(PROJECT, "data", "raw", "sched_2026_full_dedup.csv")
WALK_GRAPH = os.path.join(PROJECT, "data", "raw", "osm", "walk_network.graphml")
ENTRANCES_4AP = os.path.join(PROJECT, "data", "processed", "entrances_4ap.csv")
ENTRANCES_ALL = os.path.join(PROJECT, "data", "raw", "station_entrances.csv")
BUILDINGS_GEOJSON = os.path.join(PROJECT, "data", "raw", "osm", "area_features_buildings.geojson")
META_OUT = os.path.join(PROJECT, "data", "processed", "corridor_meta.json")

# --------------------------------------------------------------------------- #
# Logical nodes                                                                #
# --------------------------------------------------------------------------- #

NODE_BASE_STOPS = {
    "times":     ["R16", "127", "725", "A27"],
    "34st":      ["R17", "D17", "128"],
    "28st":      ["R18", "129", "633"],
    "23st":      ["R19", "130", "634", "D18"],
    "14st":      ["R20", "635", "132", "A31", "D19", "L03"],
    "8st":       ["R21"],
    "prince":    ["R22"],
    "canal":     ["R23", "Q01"],
    "hall":      ["R24"],
    "whitehall": ["R27"],
    "w4":        ["A32", "D20"],
}
NODE_ORDER = list(NODE_BASE_STOPS)
BMT_NODES = ["times", "34st", "28st", "23st", "14st", "8st", "prince",
             "canal", "hall", "whitehall"]
WALK_APS = ["8st", "w4", "14st", "hub", "campus"]
AP_LABEL = {"8st": "8 St-NYU", "w4": "W 4 St-Wash Sq", "14st": "14 St-Union Sq",
            "hub": "715 Broadway hub", "campus": "Silver Center door"}

# Lines modeled = every route that calls any node stop (S excluded: artifact).
ROUTES = ["N", "Q", "R", "W", "1", "2", "3", "4", "5", "6", "6X",
          "7", "7X", "A", "C", "E", "B", "D", "F", "M", "FX", "L"]
BMT_LINES = ["N", "Q", "R", "W"]
NONBMT_LINES = [r for r in ROUTES if r not in BMT_LINES]

# Data-quality override: Q01 (the BMT Canal limited/express platform, 110 m
# from local R23) has ZERO entrance rows, yet complex 623 = "Canal St" — the
# N/Q limited boardings physically happen at Q01. (Q01 is also in USE_STOPS;
# the override keeps the 623 complex key honest.)
COMPLEX_STOP_OVERRIDES = {"623": ("Q01",)}

# representative service days per file (session-18 lock)
REP_DAYS = {
    "2025": {"2025-03-05": "weekday", "2025-03-08": "weekend",
             "2025-03-09": "weekend"},
    "2026": {"2026-03-04": "weekday", "2026-03-07": "weekend",
             "2026-03-08": "weekend"},
}

WOLK_DWELL_S = 50.0              # fallback synthetic dwell (Wolk)
DWELL_MAX_MEASURED_S = 120.0     # sanity cap on measured/planned dwells
DWELL_MIN_N = 30                 # min measured dwells for a per-cell median
SPLIT_GAP_MIN = 180.0            # train re-assignment gap (the audit's rule)

# the 16-column normalized planning schema (both pulls share it)
PLANNING_COLS = ["service_date", "service_code", "train_id", "line",
                 "trip_line", "direction", "stop_order", "gtfs_stop_id",
                 "arrival_time", "departure_time", "date_difference",
                 "revenue_service", "path_id", "schedule_file_number",
                 "origin_gtfs_stop_id", "destination_gtfs_stop_id"]

# time formats per file (main, fallback-infer)
TIME_FMT = {
    "2025": ("%Y-%m-%dT%H:%M:%S.%f", None),
    "2026": ("%m/%d/%Y %I:%M:%S %p", None),
}
SDATE_FMT = {
    "2025": "%Y-%m-%dT%H:%M:%S.%f",   # service_date is a midnight ISO stamp
    "2026": "%m/%d/%Y",
}


def _expand(base_ids):
    """GTFS platform ids (base + N + S). v2's world does NOT use this
    (planning files return base ids); kept for GTFS-side tools."""
    out = set()
    for b in base_ids:
        out.add(b)
        out.add(b + "N")
        out.add(b + "S")
    return out


def _split_stops(values):
    """The entrances file sometimes stores SEVERAL stops in one cell,
    semicolon-joined ('A32; D20' for W 4 St) — split into base ids."""
    out = set()
    for s in values:
        for t in str(s).split(";"):
            t = t.strip()
            if t:
                out.add(t)
    return out


def t_to_min(s) -> float | None:
    """'HH:MM:SS' (MTA GTFS feeds let the clock pass 24h) -> minutes, else
    None. GTFS-side helper; v2's world uses _abs_minutes instead."""
    if not isinstance(s, str):
        return None
    m = re.match(r"^(\d{1,3}):(\d{2}):(\d{2})$", s)
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 60.0


def load_gtfs(folder: str) -> dict:
    """GTFS loader — kept for provenance cross-checks (v1's world source)."""
    return {
        "stops": pd.read_csv(os.path.join(folder, "stops.txt"), dtype=str),
        "trips": pd.read_csv(os.path.join(folder, "trips.txt"), dtype=str),
        "stop_times": pd.read_csv(os.path.join(folder, "stop_times.txt"),
                                  dtype={"trip_id": str, "stop_id": str}),
        "routes": pd.read_csv(os.path.join(folder, "routes.txt"), dtype=str),
        "calendar": pd.read_csv(os.path.join(folder, "calendar.txt"), dtype=str),
        "calendar_dates": pd.read_csv(os.path.join(folder, "calendar_dates.txt"),
                                      dtype=str),
    }


def _load_centroid(geojson_path: str, osm_id: int):
    """(lat, lon) centroid of one OSM feature by id."""
    with open(geojson_path) as f:
        gj = json.load(f)
    for feat in gj["features"]:
        fid = feat.get("id")
        if fid is None:
            fid = feat.get("properties", {}).get("id")
        if str(fid) == str(osm_id):
            coords = list(_iter_coords(feat["geometry"]))  # materialize: generator is single-pass
            if not coords:
                raise ValueError(f"feature {osm_id} has empty geometry")
            xs = np.array([c[0] for c in coords])
            ys = np.array([c[1] for c in coords])
            return (float(ys.mean()), float(xs.mean()))
    raise ValueError(f"feature {osm_id} not found in {geojson_path}")


def _iter_coords(geom):
    t, g = geom["type"], geom["coordinates"]
    if t == "Point":
        yield g
    elif t == "MultiPoint":
        yield from g
    elif t == "LineString":
        yield from g
    elif t == "MultiLineString":
        for ring in g:
            yield from ring
    elif t == "Polygon":
        yield from g[0]
    elif t == "MultiPolygon":
        for poly in g:
            yield from poly[0]


# --------------------------------------------------------------------------- #
# Planning-file time parsing (vectorized)                                       #
# --------------------------------------------------------------------------- #

def _parse_dt(times: pd.Series, sdate: pd.Series, dd: np.ndarray,
              fmt: str | None) -> np.ndarray:
    """Absolute minutes from service_date, past-midnight safe (the audit's
    _abs_minutes, vectorized). The planning files embed the calendar date
    INSIDE each time string, so:
      base = (time_date - service_date).days
      if dd >= 1: base = max(base, 1)      (past-midnight rows)
      if base < 0: base += 1               (the 99 dd = -1 rows)
      minutes = base*1440 + clock
    NaN where the time string is blank or unparseable. fmt=None lets
    pandas infer (used only for the small retry subset).
    """
    tt = pd.to_datetime(times, format=fmt, errors="coerce")
    days = (tt - sdate).dt.days.to_numpy(dtype=float)  # NaT -> NaN
    days = np.where(dd >= 1, np.maximum(days, 1), days)
    days = np.where((days < 0) & np.isfinite(days), days + 1, days)
    clock = (tt.dt.hour * 60 + tt.dt.minute + tt.dt.second / 60.0
             ).to_numpy(dtype=float)
    out = days * 1440.0 + clock
    return np.where(tt.isna().to_numpy(), np.nan, out)


def _parse_times(times: pd.Series, sdate: pd.Series, dd: np.ndarray,
                 year: str) -> np.ndarray:
    """Parse a time column, retrying unparseable-but-present values with
    format inference (defensive: single-format files, near-zero retries)."""
    fmt_main, _ = TIME_FMT[year]
    raw = times.to_numpy()
    out = _parse_dt(times, sdate, dd, fmt_main)
    bad = np.isnan(out) & ~pd.isna(raw) & \
        (pd.Series(raw).str.strip().fillna("").ne(""))
    if bad.any():
        s = sdate[bad.to_numpy()]
        out2 = _parse_dt(pd.Series(raw[bad.to_numpy()]), s, dd[bad.to_numpy()],
                         None)
        out = out.copy()
        out[bad.to_numpy()] = out2
    return out


def _repair_midnight(df: pd.DataFrame, verbose=True) -> tuple[np.ndarray,
                                                             np.ndarray]:
    """Midnight-wrap repair (session 22) — returns repaired (dep, arr).

    The MTA planning files occasionally publish a past-midnight call with
    the PRE-midnight calendar date and date_difference = 0 on ONE of the
    two timestamps (measured in the 2026 file: dep "03/07 12:01 AM" dd=0
    against arr "03/07 11:58 PM" dd=0 on the same call, while every
    neighboring call is "03/08 ... AM" dd=1; the 02/21 and 04/25 re-
    issues of the same row carry dep "11:58 PM" dd=0 — the rollover was
    simply never written). The dep then parses ~24 h earlier than its own
    arr and ~24 h before the previous stop's dep.

    Enforce the two physical invariants, vectorized per
    (sdate10, train_id, dir) block (df must be sorted; blocks are
    contiguous after the sort in _split_trips):
      * dep < arr within a call          -> dep += 1440  (a train cannot
                                             depart before it arrives)
      * dep < previous dep - 5 min       -> dep += 1440  (a train cannot
                                             depart a stop before it left
                                             the prior one)
    Iterate (at most twice — a two-day typo is beyond what the file shows).
    Measured in the rep-day slices: 31 + 36 rows (2026 file), 0 (2025).
    """
    dep = df["dep_min"].to_numpy()
    arr = df["arr_min"].to_numpy()
    # the reduced frame carries (sdate10, train_id, dir) — the same key the
    # rest of _split_trips groups on
    g = df.groupby(["sdate10", "train_id", "dir"],
                   sort=False).ngroup().to_numpy()
    bound = np.r_[True, g[1:] != g[:-1]]
    prev = np.roll(dep, 1)
    prev[0] = np.nan
    prev[bound] = np.nan
    n = 0
    for _ in range(2):
        fix = ((np.isfinite(dep) & np.isfinite(arr) & (dep < arr))
               | (np.isfinite(dep) & np.isfinite(prev) & (dep < prev - 5.0)))
        if not fix.any():
            break
        dep = np.where(fix, dep + 1440.0, dep)
        prev = np.roll(dep, 1)
        prev[0] = np.nan
        prev[bound] = np.nan
        n += int(fix.sum())
    if n and verbose:
        print(f"[corridor] midnight-wrap repair: {n} dep timestamps "
              f"(+1440 min)", flush=True)
    return dep, arr


# --------------------------------------------------------------------------- #
# The corridor                                                                 #
# --------------------------------------------------------------------------- #

class Corridor:
    """The measured service world (planning-file v2). All times in minutes."""

    def __init__(self, routes=None, feeds=("weekday", "weekend"),
                 referenced=None, verbose=True):
        """
        routes: route short names to model (default ROUTES, 22 lines).
        feeds: which service worlds to build ("weekday"/"weekend").
        referenced: optional set of complex ids whose stops count as demand
            keys (from riders.py); None = all mapped complexes.
        """
        self.verbose = verbose
        self.routes = list(routes) if routes else list(ROUTES)
        # base ids only (planning files return base ids; no N/S expansion)
        self.node_stops = {k: set(v) for k, v in NODE_BASE_STOPS.items()}
        self.stop2node = {s: k for k, v in self.node_stops.items() for s in v}
        self.referenced = set(referenced) if referenced is not None else None
        self.worlds = {dt: {} for dt in feeds}
        self.complex_stops = {}   # complex_id -> set of BASE GTFS stop ids
        self.complex_name = {}
        self.stop2complex = {}
        self.pattern_stats = {}   # day_type -> route -> DataFrame(dir, pattern, trips)
        self.walk_matrix = None
        self.ap_points = {}
        self._cache = {}
        self._dwell_meta = {}
        self._dwell_meta_line = {}
        self._dedup_meta = {}
        # (day_type, route, encoded key) -> {BASE stop id: calls} on the rep
        # days (filled by _extract_planning). Tells the scenario layer which
        # routes board from the SAME platform at a key (the first-train /
        # common-lines wait). No world value depends on it.
        self.route_key_stops = {}

        t0 = time.time()
        self._log("building corridor v2 (planning files) ...")
        self._load_complex_map()
        lines = [r for r in self.routes if r in BMT_LINES]
        self._planning_world(SCHED_2025, lines, "2025", feeds)
        del lines
        gc.collect()
        lines = [r for r in self.routes if r in NONBMT_LINES]
        self._planning_world(SCHED_2026, lines, "2026", feeds)
        del lines
        gc.collect()
        for dt in feeds:
            self._pattern_stats(dt)
            self._log(f"world {dt}: " + ", ".join(
                f"{r}={len(t)}" for r, t in self.worlds[dt].items()))
        self._build_walk_matrix()
        self._write_meta()
        self._log(f"done in {time.time() - t0:.1f}s")

    def _log(self, msg):
        if self.verbose:
            print(f"[corridor] {msg}", flush=True)

    # ------------------------------------------------------------- complex map
    def _load_complex_map(self):
        en = pd.read_csv(ENTRANCES_ALL, dtype=str)
        en = en[en["Complex ID"].notna() & en["GTFS Stop ID"].notna()]
        # BASE ids only — the planning files return base ids (v1 expanded to
        # N/S for GTFS stop_times; that expansion is GTFS-side and would only
        # bloat the complex keys here).
        self.complex_stops = {cid: _split_stops(g["GTFS Stop ID"].unique())
                              for cid, g in en.groupby("Complex ID")}
        for cid, extra in COMPLEX_STOP_OVERRIDES.items():
            if cid in self.complex_stops:
                self.complex_stops[cid] |= set(extra)
        # the entrances file stores BASE stop ids — 12/445 complexes span two
        # physical stations (L-line rows, the 602/607 14 St/34 St pair, Port
        # Authority) — for those, a trip's complex key sits at the
        # first-encountered of its stops; the 4 TARGETS bypass the entrances
        # file entirely (they map to corridor nodes in choice.py).
        self.complex_name = en.groupby("Complex ID")["Stop Name"].first().to_dict()
        self.stop2complex = {s: cid for cid, ss in self.complex_stops.items() for s in ss}
        if self.referenced is not None:
            missing = self.referenced - set(self.complex_stops)
            if missing:
                self._log(f"WARNING: {len(missing)} referenced complexes absent from entrances file")
            self.complex_stops = {c: v for c, v in self.complex_stops.items()
                                  if c in self.referenced}
            self.stop2complex = {s: cid for cid, ss in self.complex_stops.items() for s in ss}
        self._log(f"complex map: {len(self.complex_stops)} complexes, "
                  f"{len(self.stop2complex)} base stops")

    # --------------------------------------------------------- file -> frame
    @staticmethod
    def _parse_planning_file(path: str, lines: list, year: str,
                             verbose=True) -> pd.DataFrame:
        """Load one deduped planning pull -> typed frame with dep_min/arr_min.

        Categorical dtypes on the low-cardinality columns keep the multi-GB
        files at a few GB of RAM; the two time columns stay object (high
        cardinality). Returns: sdate10, sdate, train_id, line, dir,
        stop_order, stop, dep_min, arr_min.
        """
        t0 = time.time()
        cats = {c: "category" for c in PLANNING_COLS
                if c not in ("arrival_time", "departure_time")}
        df = pd.read_csv(path, dtype=cats, low_memory=False)
        n_raw = len(df)
        df = df[df["trip_line"].isin(set(lines))]
        df = df.reset_index(drop=True)
        # Line mislabels (W as N; 6 as 6X, 7 as 7X, F as FX, 2 as 5, 5 as 2)
        # — trip_line is the true service.
        df["line"] = df["trip_line"].astype(str)
        sdate = pd.to_datetime(df["service_date"].astype(str),
                               format=SDATE_FMT[year], errors="coerce")
        dd = pd.to_numeric(df["date_difference"].astype(str), errors="coerce") \
            .fillna(0).to_numpy()
        dep = _parse_times(df["departure_time"].astype(str), sdate, dd, year)
        arr = _parse_times(df["arrival_time"].astype(str), sdate, dd, year)
        df = pd.DataFrame({
            "sdate10": sdate.dt.strftime("%Y-%m-%d"),
            "train_id": df["train_id"].astype(str),
            "line": df["line"],
            "dir": (df["direction"].astype(str).str.upper() == "S")
                   .astype(int).to_numpy(),
            "stop_order": pd.to_numeric(df["stop_order"].astype(str),
                                        errors="coerce"),
            "stop": df["gtfs_stop_id"].astype(str),
            "dep_min": dep, "arr_min": arr,
        })
        df = df[df["sdate10"].notna() & df["stop_order"].notna()].copy()
        df["stop_order"] = df["stop_order"].astype(int)
        if verbose:
            print(f"[corridor] {os.path.basename(path)}: {n_raw:,} rows -> "
                  f"{len(df):,} ({df['line'].nunique()} lines); "
                  f"dep filled {df['dep_min'].notna().mean():.2%}, "
                  f"arr filled {df['arr_min'].notna().mean():.2%} "
                  f"({time.time() - t0:.0f}s)", flush=True)
        return df

    # ------------------------------------------------------------- trip split
    @staticmethod
    def _split_trips(df: pd.DataFrame, verbose=True) -> pd.DataFrame:
        """trips = (sdate, train_id, dir); split a group on a stop
        double-call or a >SPLIT_GAP_MIN-min gap between consecutive rows
        (train re-assignment) — the audit's rule, vectorized where safe.

        The frame must be sorted (sdate10, train_id, dir, stop_order): after
        the sort, groups are CONTIGUOUS blocks, so the row-by-row scan (the
        only stateful part: the seen-stop set resets on each split) runs
        only on blocks the vectorized pre-checks flag; clean blocks get
        their trip id assigned in one vectorized pass.

        First runs the midnight-wrap time repair (session 22) — it MUST
        precede the gap scan, which reads dep_min: an unrepaired 24 h-back
        dep would look like a >180-min re-assignment gap and split the trip
        (the 23:10 F 179/CHU case from the slice smoke).
        """
        df = df.sort_values(["sdate10", "train_id", "dir", "stop_order"],
                            kind="mergesort").reset_index(drop=True)
        dep_min, arr_min = _repair_midnight(df, verbose=verbose)
        df["dep_min"], df["arr_min"] = dep_min, arr_min
        stops = df["stop"].to_numpy()
        deps = df["dep_min"].to_numpy()
        s10 = df["sdate10"].to_numpy()
        tids = df["train_id"].to_numpy()
        dirs = df["dir"].to_numpy()
        g = df.groupby(["sdate10", "train_id", "dir"], sort=False)
        gkeys = g.ngroup().to_numpy()
        n = len(df)
        # contiguous blocks (sorted frame):
        change = np.r_[True, gkeys[1:] != gkeys[:-1]]
        starts = np.flatnonzero(change)
        ends = np.r_[starts[1:], n]
        sizes = (ends - starts)
        # vectorized pre-checks within blocks. The planning files interleave
        # a train's rows across other trains (layout ~ (date, path, stop)),
        # so after the sort a stop re-entry is NOT guaranteed adjacent —
        # cumcount catches adjacent AND non-adjacent repeats:
        dup = (pd.DataFrame({"g": gkeys, "s": stops})
               .groupby(["g", "s"]).cumcount().to_numpy())
        prev_dep = np.roll(deps, 1)
        prev_dep[0] = np.nan
        bound = np.r_[True, gkeys[1:] != gkeys[:-1]]
        repeat = (~bound) & (dup > 0)
        gap = np.abs(deps - prev_dep)
        big_gap = (~bound) & np.isfinite(deps) & np.isfinite(prev_dep) \
            & (gap > SPLIT_GAP_MIN)
        suspect_rows = repeat | big_gap
        suspect_gi = np.unique(gkeys[suspect_rows]) if suspect_rows.any() \
            else np.array([], dtype=int)
        # base trip id for every row = first row of its block
        base = np.char.add(np.char.add(s10, "|"), tids)
        base = np.char.add(base, np.char.add("|", dirs.astype(str)))
        base_first = base[starts]
        trip_t = np.zeros(len(starts), dtype=np.int32)
        # suspect blocks: the audit's exact sequential scan
        n_split = 0
        for k in suspect_gi:
            lo, hi = starts[int(k)], ends[int(k)]
            sg_stops = stops[lo:hi]
            sg_deps = deps[lo:hi]
            seen = set()
            t = 0
            prev_dep = np.nan
            vals = np.empty(hi - lo, dtype=np.int32)
            for i in range(hi - lo):
                s = sg_stops[i]
                dpm = sg_deps[i]
                if s in seen or (np.isfinite(dpm) and np.isfinite(prev_dep)
                                 and abs(dpm - prev_dep) > SPLIT_GAP_MIN):
                    t += 1
                    seen = set()
                seen.add(s)
                if np.isfinite(dpm):
                    prev_dep = dpm
                vals[i] = t
            trip_t[int(k)] = t
            if t > 0:
                n_split += 1
            # per-row t values (not just the final) for the id strings:
            df.loc[lo:hi - 1, "_t"] = vals
        if not suspect_rows.any():
            df["_t"] = 0
        ids = np.char.add(np.repeat(base_first, sizes),
                          np.char.add("|", np.repeat(trip_t.astype(str), sizes)))
        # the scan above stamped per-row t for suspect blocks; the id uses the
        # FINAL t of each block, which is wrong for rows BEFORE a split in a
        # multi-leg block — rebuild per-row ids for suspect blocks:
        for k in suspect_gi:
            lo, hi = starts[int(k)], ends[int(k)]
            ids[lo:hi] = np.char.add(
                np.char.add(s10[lo:hi], tids[lo:hi]),
                np.char.add("|", np.char.add(dirs[lo:hi].astype(str),
                                              np.char.add("|",
                                                          df.loc[lo:hi - 1, "_t"]
                                                          .astype(str).to_numpy()))))
        if verbose:
            print(f"[corridor] trips: {n:,} rows in {len(starts):,} "
                  f"(sdate,train,dir) groups; {len(suspect_gi):,} suspect "
                  f"scanned, {n_split:,} split into multi-leg "
                  f"(sample id: {ids[min(len(suspect_gi), 0)] if len(suspect_gi) else ids[0]!s})", flush=True)
        df["trip_id"] = ids
        df = df.drop(columns=["_t"])
        return df

    # ---------------------------------------------------- dwell synth + world
    def _planning_world(self, path: str, lines: list, year: str, feeds):
        t0 = time.time()
        df = self._parse_planning_file(path, lines, year, verbose=self.verbose)
        df = self._split_trips(df, verbose=self.verbose)

        # ---- measured dwell table (full file): dep - arr where both present.
        # The planning file's arr/dep are the MTA's PUBLISHED times, so a
        # "measured" dwell is a PLANNED dwell. Trip-ORIGIN rows (first row of
        # the trip) are excluded: origin/turnaround dwells are planned long
        # (R northbound at 34 St: p50=p90=300 s — a single quantized planned
        # value, i.e. turnaround holds) and would otherwise contaminate the
        # median that the synthesis applies to the ~98% unmeasured rows.
        tg = df.groupby("trip_id", sort=False).ngroup().to_numpy()
        first_row = np.r_[True, tg[1:] != tg[:-1]]
        dw = df.dropna(subset=["arr_min", "dep_min"]).copy()
        d = (dw["dep_min"] - dw["arr_min"]).to_numpy()
        ok = (d > 0) & (d < 30) & ~first_row[dw.index.to_numpy()]
        dw = dw[ok].copy()
        dw["dwell_min"] = d[ok]
        dw["node"] = dw["stop"].map(self.stop2node)
        g_stop = dw.groupby(["line", "stop", "dir"])
        m_stop = g_stop["dwell_min"].median()
        n_stop = g_stop["dwell_min"].size()
        dn = dw.dropna(subset=["node"])
        g_node = dn.groupby(["line", "node", "dir"])
        m_node = g_node["dwell_min"].median()
        n_node = g_node["dwell_min"].size()
        g_line = dw.groupby(["line", "dir"])
        m_line = g_line["dwell_min"].median()
        n_line = g_line["dwell_min"].size()

        # Caps (session 21). Measured stops: cap at 2 min — anything longer
        # is a planned turnaround/hold, not a through-service dwell. Node and
        # line levels EXTRAPOLATE from the busy timepoint stations (Canal,
        # 34 St, Whitehall, terminals) onto the small unmeasured stops
        # (8st/14st/49st/28st/23st/Prince/Hall = 0.000% arr), so they are
        # capped at the Wolk 50 s standard dwell: the planning file's own
        # dep->dep anchors (14st->8st = 90 s for every BMT line, both
        # directions, p10=p90) leave no room for a 90-120 s dwell on a 90 s
        # block — the uncapped per-line median (90-120 s, Canal-centric) is
        # what collapsed the 14st->8st leg to 0.0/0.5 min in the slice smoke.

        # map onto the file's rows (NaN where the cell is untrustworthy)
        row_stop_idx = pd.MultiIndex.from_arrays(
            [df["line"], df["stop"], df["dir"]], names=["line", "stop", "dir"])
        row_node_idx = pd.MultiIndex.from_arrays(
            [df["line"], df["stop"].map(self.stop2node), df["dir"]],
            names=["line", "node", "dir"])
        row_line_idx = pd.MultiIndex.from_arrays(
            [df["line"], df["dir"]], names=["line", "dir"])
        cap_m = DWELL_MAX_MEASURED_S / 60.0
        cap_f = WOLK_DWELL_S / 60.0
        dws = m_stop.reindex(row_stop_idx).to_numpy()
        nsw = n_stop.reindex(row_stop_idx).fillna(0).to_numpy()
        dws = np.where(nsw >= DWELL_MIN_N, np.minimum(dws, cap_m), np.nan)
        dwn = m_node.reindex(row_node_idx).to_numpy()
        nwn = n_node.reindex(row_node_idx).fillna(0).to_numpy()
        dwn = np.where(nwn >= DWELL_MIN_N, np.minimum(dwn, cap_f), np.nan)
        dl = m_line.reindex(row_line_idx).to_numpy()
        nwl = n_line.reindex(row_line_idx).fillna(0).to_numpy()
        dl = np.where(nwl >= DWELL_MIN_N, np.minimum(dl, cap_f), np.nan)
        # .update(): the BMT and non-BMT files each build their own dwell
        # tables — merging keeps both in the meta provenance (session 22:
        # the 2026 call used to silently overwrite the 2025 BMT tables).
        self._dwell_meta.update({
            f"{ln}|{nd}|{int(dr)}": {"med_s": round(float(v) * 60, 1),
                                     "n": int(n_node.get((ln, nd, dr), 0))}
            for (ln, nd, dr), v in m_node.items() if ln in self.routes
            and nd is not None})
        self._dwell_meta_line.update({
            f"{ln}|{int(dr)}": {"med_s": round(float(v) * 60, 1),
                                "n": int(n_line.get((ln, dr), 0))}
            for (ln, dr), v in m_line.items() if ln in self.routes})

        # ---- karr: measured arr, else dep - dwell (hierarchy above)
        arr = df["arr_min"].to_numpy()
        dep = df["dep_min"].to_numpy()
        dwell = np.where(np.isfinite(dws), dws,
                         np.where(np.isfinite(dwn), dwn,
                                  np.where(np.isfinite(dl), dl,
                                           WOLK_DWELL_S / 60.0)))
        # ---- kdep: measured dep, else arr + dwell (session 22). The file
        # leaves dep BLANK exactly at terminus / one-stop calls (5,947 of
        # 194,452 rep-day rows in the 2025 slice; 27,638 of 848,891 in the
        # 2026 — every one a trip's LAST row or a one-row trip; zero
        # mid-trip). The v1 2-step backfill from the PREVIOUS stop sits
        # BEFORE the measured arr (a train arrives at stop i AFTER leaving
        # stop i-1) -> negative dwells (the -2.0-min cluster at the W/R
        # Whitehall termini; 208 rep-day world rows). dep = arr + dwell
        # (the SAME capped chain as karr) is the physical estimate; the
        # backfill below remains only for both-missing rows (~35 in the
        # 2026 slice, ~5 in the 2025 — terminus rows left fully blank).
        dep = np.where(np.isfinite(dep), dep,
                       np.where(np.isfinite(arr), arr + dwell, np.nan))
        # Physical floor: a train cannot arrive at a stop before it departed
        # the previous one, so the SYNTHESIZED arrival is clamped to the
        # previous in-trip departure. (Guards the planning file's tight
        # blocks, e.g. 28st->34st = 60 s dep->dep, where even a 90-120 s
        # dwell at 34 St would imply a negative running time. Measured
        # arrivals are never touched.)
        tgid = df.groupby("trip_id", sort=False).ngroup().to_numpy()
        bound = np.r_[True, tgid[1:] != tgid[:-1]]
        prev_dep = np.roll(dep, 1)
        prev_dep[0] = np.nan
        prev_dep[bound] = np.nan
        karr_syn = np.where(np.isfinite(dep), dep - dwell, np.nan)
        karr_syn = np.where(np.isfinite(prev_dep),
                            np.maximum(karr_syn, prev_dep), karr_syn)
        karr = np.where(np.isfinite(arr), arr, karr_syn)
        # ---- terminal imputation (v1 parity), vectorized 2-step fills that
        # cannot cross a trip boundary (trips are contiguous after the sort)
        tgid = df.groupby("trip_id", sort=False).ngroup().to_numpy()
        bound = np.r_[True, tgid[1:] != tgid[:-1]]
        for name, roll in (("kdep", 1), ("karr", -1)):
            cur = dep if name == "kdep" else karr
            for _ in range(2):
                prev = np.roll(cur, roll)
                prev[0] = np.nan
                prev[bound] = np.nan
                cur = np.where(np.isnan(cur), prev, cur)
            if name == "kdep":
                dep = cur
            else:
                karr = cur
        # Physical floor (session 22): a train cannot depart a stop before it
        # ARRIVED at it — catches the residue of the v1 backfill (both-
        # missing rows) and any midnight typo the repair missed.
        kdep = np.where(np.isfinite(dep) & np.isfinite(karr) & (dep < karr),
                        karr, dep)
        df["karr"] = karr
        df["kdep"] = kdep
        df = df[np.isfinite(df["karr"].to_numpy())
                & np.isfinite(kdep)].copy()

        # exclude trips calling zero corridor nodes (v1 parity)
        df["node"] = df["stop"].map(self.stop2node)
        node_trips = set(df.loc[df["node"].notna(), "trip_id"])
        df = df[df["trip_id"].isin(node_trips)]
        # representative-day filter
        repd = REP_DAYS[year]
        feed_days = {d for d, dt in repd.items() if dt in feeds}
        df = df[df["sdate10"].isin(feed_days)]

        if self.verbose:
            print(f"[corridor] {os.path.basename(path)}: rep-day rows "
                  f"{len(df):,} -> worlds for {sorted(set(df['line']))} "
                  f"({time.time() - t0:.0f}s)", flush=True)
        self._extract_planning(df, year, feeds, set(lines))
        del df
        gc.collect()
        self._log(f"{os.path.basename(path)}: world built in "
                  f"{time.time() - t0:.0f}s")

    def _extract_planning(self, df: pd.DataFrame, year: str, feeds, lines):
        """One row per (route, trip): node path + referenced keys + times —
        the v1 row shape, exactly."""
        daytype = REP_DAYS[year]
        st2n = self.stop2node
        st2c = self.stop2complex
        for tid, sg in df.groupby("trip_id", sort=False):
            s = sg.reset_index(drop=True)
            stops = s["stop"].to_numpy()
            karr = s["karr"].to_numpy()
            kdep = s["kdep"].to_numpy()
            seq = s["stop_order"].to_numpy()
            # node rows, dedupe keep-first (v1 parity)
            seen = set()
            nseq = []
            for j in range(len(stops)):
                nd = st2n.get(stops[j])
                if nd is not None and nd not in seen:
                    seen.add(nd)
                    nseq.append(j)
            nodes = [st2n[stops[j]] for j in nseq]
            dwells = [round(kdep[j] - karr[j], 4) for j in nseq]
            runs = [round(karr[nseq[i + 1]] - kdep[nseq[i]], 4)
                    for i in range(len(nseq) - 1)] if len(nseq) > 1 else []
            # keys: node keys (deduped) + complex keys (every call), v1 order
            keys, keys_arr, keys_dep, keys_seq = [], [], [], []
            seen2 = set()
            for j in range(len(stops)):
                nd = st2n.get(stops[j])
                if nd is not None and nd not in seen2:
                    seen2.add(nd)
                    keys.append(("N", nd))
                    keys_arr.append(karr[j]); keys_dep.append(kdep[j])
                    keys_seq.append(seq[j])
            for j in range(len(stops)):
                c = st2c.get(stops[j])
                if c is not None:
                    keys.append(("C", str(c)))
                    keys_arr.append(karr[j]); keys_dep.append(kdep[j])
                    keys_seq.append(seq[j])
            if not keys:
                continue
            order = np.argsort(keys_seq, kind="stable")
            keys = [keys[i] for i in order]
            keys_arr = [keys_arr[i] for i in order]
            keys_dep = [keys_dep[i] for i in order]
            hour_src = kdep[0] if np.isfinite(kdep[0]) else karr[0]
            hour = int(hour_src % 1440 // 60) if np.isfinite(hour_src) else 0
            sdate10 = s["sdate10"].iloc[0]
            day_t = daytype.get(sdate10)
            if day_t is None:
                continue
            rt = s["line"].iloc[0]
            if rt not in lines:
                continue
            for j in range(len(stops)):
                for kk in ((("N", st2n[stops[j]]),) if stops[j] in st2n else ()) \
                        + ((("C", str(st2c[stops[j]])),) if stops[j] in st2c else ()):
                    # (__dict__: subclasses such as CorridorL skip __init__)
                    cnt = self.__dict__.setdefault("route_key_stops", {}) \
                        .setdefault((day_t, rt, self._enc(kk)), {})
                    cnt[stops[j]] = cnt.get(stops[j], 0) + 1
            self.worlds[day_t].setdefault(rt, []).append({
                "trip_id": tid,
                "dir": int(s["dir"].iloc[0]),
                "hour": hour,
                "nodes": nodes,
                "dwells": dwells,
                "runs": runs,
                "keys": keys,
                "karr": np.array(keys_arr, dtype=float),
                "kdep": np.array(keys_dep, dtype=float),
            })
        # assemble DataFrames for the routes this file built (v1 shape)
        for dt, tab in self.worlds.items():
            for rt in lines:
                if rt in tab:
                    tab[rt] = pd.DataFrame(tab[rt])

    # ------------------------------------------------------- pattern stats
    def _pattern_stats(self, day_type: str):
        """Provenance: pattern bitstring census over the 10 BMT nodes per
        route (the 11th node, w4, is not a BMT node). The world is small
        (representative days), so a direct scan is cheap and pandas-3-safe."""
        for rt, tab in self.worlds.get(day_type, {}).items():
            if not len(tab):
                continue
            cnt: dict[tuple, int] = {}
            for d, nl in zip(tab["dir"], tab["nodes"]):
                pat = "".join("1" if n in nl else "0" for n in BMT_NODES)
                k = (int(d), pat)
                cnt[k] = cnt.get(k, 0) + 1
            self.pattern_stats.setdefault(day_type, {})[rt] = pd.DataFrame(
                [(k[0], k[1], v) for k, v in cnt.items()],
                columns=["dir", "pattern", "trips"])

    # ------------------------------------------------------- demand-side queries
    def trips(self, day_type: str, route: str) -> pd.DataFrame:
        return self.worlds[day_type][route]

    @staticmethod
    def _norm_key(key):
        if isinstance(key, tuple):
            return key
        if key in NODE_BASE_STOPS:
            return ("N", key)
        return ("C", str(key))

    @staticmethod
    def _enc(key):
        kind, name = key
        return f"{kind[0]}:{name}"

    def _keymat(self, day_type: str, route: str, dir_id: int) -> dict:
        """Memoized flat matrices for (route, dir): encoded keys + arr/dep
        matrices (NaN-padded) + trip first-dep hours."""
        key = ("km", day_type, route, dir_id)
        if key in self._cache:
            return self._cache[key]
        tab = self.worlds[day_type][route]
        tab = tab[tab["dir"] == dir_id].reset_index(drop=True)
        n = len(tab)
        kmax = int(tab["keys"].map(len).max()) if n else 0
        enc = np.full((n, kmax), np.nan, dtype=object)
        aarr = np.full((n, kmax), np.nan)
        adep = np.full((n, kmax), np.nan)
        for i, (keys, karr, kdep) in enumerate(
                zip(tab["keys"], tab["karr"], tab["kdep"])):
            for j, (kind, name) in enumerate(keys):
                enc[i, j] = self._enc((kind, name))
                aarr[i, j] = karr[j]
                adep[i, j] = kdep[j]
        out = {"enc": enc, "arr": aarr, "dep": adep,
               "hours": tab["hour"].to_numpy(), "n": n, "kmax": kmax}
        self._cache[key] = out
        return out

    def pair_samples(self, day_type: str, route: str, dir_id: int,
                     from_key, to_key, hour: int | None = None) -> np.ndarray:
        """Running-time samples (minutes) from key to key along trips of
        (route, dir); hour filters trips by first-dep hour bucket."""
        fk = self._enc(self._norm_key(from_key))
        tk = self._enc(self._norm_key(to_key))
        ck = ("pr", day_type, route, dir_id, fk, tk, hour)
        if ck in self._cache:
            return self._cache[ck]
        km = self._keymat(day_type, route, dir_id)
        if km["n"] == 0:
            return np.array([])
        idx = np.arange(km["kmax"])
        pf = km["enc"] == fk
        pt = km["enc"] == tk
        posf = np.where(pf, idx[None, :], km["kmax"]).min(axis=1).astype(float)
        pos_t = np.where(pt, idx[None, :], km["kmax"]).min(axis=1).astype(float)
        posf[~pf.any(axis=1)] = np.nan
        pos_t[~pt.any(axis=1)] = np.nan
        ok = np.isfinite(posf) & np.isfinite(pos_t) & (posf < pos_t)
        if hour is not None:
            ok &= km["hours"] == hour
        if not ok.any():
            return np.array([])
        ii = np.arange(km["n"])[ok]
        vals = km["arr"][ii, pos_t[ok].astype(int)] - km["dep"][ii, posf[ok].astype(int)]
        vals = vals[np.isfinite(vals) & (vals > -5)]
        self._cache[ck] = vals
        return vals

    def headway_samples(self, day_type: str, route: str, dir_id: int,
                        key, hour: int | None = None) -> np.ndarray:
        """Empirical headway gaps (minutes) at `key` for trips of (route, dir):
        sorted consecutive-arrival intervals at that key."""
        k = self._enc(self._norm_key(key))
        ck = ("hw", day_type, route, dir_id, k, hour)
        if ck in self._cache:
            return self._cache[ck]
        km = self._keymat(day_type, route, dir_id)
        if km["n"] == 0:
            return np.array([60.0])
        idx = np.arange(km["kmax"])
        pf = km["enc"] == k
        pos = np.where(pf, idx[None, :], km["kmax"]).min(axis=1).astype(float)
        has = pf.any(axis=1)
        pos[~has] = np.nan
        ii = np.arange(km["n"])[has]  # only trips that actually call the key
        vals = km["arr"][ii, pos[has].astype(int)]
        if hour is not None:
            vals = vals[km["hours"][ii] == hour]
        a = np.sort(vals[np.isfinite(vals)])
        gaps = np.diff(a) if len(a) > 1 else np.array([60.0])
        gaps = gaps[(gaps > 0) & (gaps < 180)]
        if not len(gaps):
            gaps = np.array([60.0])
        self._cache[ck] = gaps
        return gaps

    # -------------------------------------------------------------- walk matrix
    def _build_walk_matrix(self):
        """5x5 door-to-door walk minutes (Dijkstra, 1.34 m/s network).

        Phase-1 semantics (walkshed_nyu.py): each AP's source set is ALL its
        mapped entrance snaps (super source) and the cost to another AP is the
        min over that AP's entrance snaps. The MEAN entrance location is NOT
        a substitute: the 14 St entrances straddle the station (~260 m apart)
        and w4 has two clusters ~230 m apart, so the mean point walks 40-17%
        farther than the nearest entrance (Silver row would read 4.1/6.1/9.2
        instead of Phase-1's verified 2.8/5.9/7.8). 'campus' = Silver Center
        polygon centroid, a single point. (v1 verbatim — the walk layer is
        OSM, not GTFS.)
        """
        import pyproj
        self._log("walk matrix: loading walk graph ...")
        G = ox.load_graphml(WALK_GRAPH)
        crs = str(G.graph.get("crs"))
        tr = pyproj.Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        raw = self._ap_points_raw()
        snapped = {}
        for ap in WALK_APS:
            lats = np.array([p[0] for p in raw[ap]])
            lons = np.array([p[1] for p in raw[ap]])
            xs, ys = tr.transform(lons, lats, radians=False)  # pyproj: x=lon, y=lat
            nodes, dists = ox.nearest_nodes(G, np.asarray(xs, float),
                                            np.asarray(ys, float), return_dist=True)
            snapped[ap] = [int(n) for n in nodes]
            self.ap_points[ap] = [(float(a), float(b)) for a, b in zip(lats, lons)]
            self._log(f"  {ap}: {len(nodes)} source point(s), max snap {dists.max():.0f} m")
        W = np.zeros((5, 5))
        for i, a1 in enumerate(WALK_APS):
            d = self._dijkstra_all(G, snapped[a1])
            for j, a2 in enumerate(WALK_APS):
                W[i, j] = 0.0 if i == j else min(d.get(n, np.inf) for n in snapped[a2]) / 60.0
        self.walk_matrix = W
        self._log("  walk matrix (min):\n" +
                  "\n".join("  " + "  ".join(f"{v:8.2f}" for v in row) for row in W))

    @staticmethod
    def _dijkstra_all(G, sources):
        """All-node travel-time (s) from a set of sources via a zero-weight
        super source. distances[source_i] == 0 for every source in `sources`;
        callers wanting pairwise distances must run once per source."""
        Ga = G.copy()
        sup = -(10 ** 9)
        Ga.add_node(sup)
        for s in sources:
            if s in Ga:
                Ga.add_edge(sup, s, weight=0.0, **{"travel_time": 0.0})
                Ga.add_edge(s, sup, weight=0.0, **{"travel_time": 0.0})
        out = nx.single_source_dijkstra_path_length(Ga, sup, weight="travel_time")
        out.pop(sup, None)
        return out

    def _ap_points_raw(self):
        """ap -> list of (lat, lon): every mapped entrance + Silver centroid."""
        en = pd.read_csv(ENTRANCES_4AP)
        pts = {}
        for ap, sub in en.groupby("ap"):
            name = {"u14": "14st"}.get(ap, ap)
            pts[name] = [(float(a), float(b)) for a, b in zip(sub["lat"], sub["lon"])]
        pts["campus"] = [_load_centroid(BUILDINGS_GEOJSON, 248166211)]  # Silver Center
        return pts

    # ------------------------------------------------------------- meta / save
    def _anchors(self) -> dict:
        """World-derived sanity anchors for the meta: headway medians + key
        segment running times per (route, node/segment, dir, day). Computed
        from the keymats directly (not the cached sample APIs, whose 60.0
        empty-fallback would fake entries)."""
        out = {}
        for dt in self.worlds:
            a = {}
            for rt in self.routes:
                if rt not in self.worlds[dt]:
                    continue
                for d in (0, 1):
                    km = self._keymat(dt, rt, d)
                    if km["n"] == 0:
                        continue
                    idx = np.arange(km["kmax"])
                    for node in ("8st", "14st", "canal"):
                        pf = km["enc"] == self._enc(("N", node))
                        if not pf.any():
                            continue
                        pos = np.where(pf, idx[None, :], km["kmax"]).min(axis=1)
                        has = pf.any(axis=1)
                        vals = np.sort(km["arr"][has, pos[has].astype(int)])
                        vals = vals[np.isfinite(vals)]
                        gaps = np.diff(vals)
                        gaps = gaps[(gaps > 0) & (gaps < 180)]
                        if len(gaps):
                            a[f"{rt}|{node}|dir{d}|{dt}"] = {
                                "n_calls": int(len(vals)),
                                "hw_med": round(float(np.median(gaps)), 2),
                            }
                    for (fa, fb) in (("14st", "8st"), ("14st", "canal")):
                        pf = km["enc"] == self._enc(("N", fa))
                        pt = km["enc"] == self._enc(("N", fb))
                        posf = np.where(pf, idx[None, :], km["kmax"]).min(axis=1).astype(float)
                        post = np.where(pt, idx[None, :], km["kmax"]).min(axis=1).astype(float)
                        posf[~pf.any(axis=1)] = np.nan
                        post[~pt.any(axis=1)] = np.nan
                        ok = np.isfinite(posf) & np.isfinite(post) & (posf < post)
                        if ok.any():
                            ii = np.where(ok)[0]
                            v = km["arr"][ii, post[ok].astype(int)] \
                                - km["dep"][ii, posf[ok].astype(int)]
                            v = v[np.isfinite(v)]
                            if len(v):
                                a[f"{rt}|{fa}->{fb}|dir{d}|{dt}"] = round(
                                    float(np.median(v)), 2)
            # silver anchor: 49 St (complex 10) key present on rep-day trips
            for rt in ("R",):
                if rt in self.worlds[dt] and len(self.worlds[dt][rt]):
                    t = self.worlds[dt][rt]
                    n49 = int(t["keys"].map(
                        lambda L: any(k == ("C", "10") for k in L)).sum())
                    if n49:
                        a[f"{rt}|49st_complex|{dt}"] = n49
            out[dt] = a
        return out

    def _write_meta(self):
        meta = {
            "built": time.strftime("%Y-%m-%d %H:%M:%S"),
            "version": "v2-planning-files",
            "sources": {
                "sched_2025": ("data/raw/sched_2025_full_dedup.csv — Socrata "
                               "q9nv-uegs 'MTA Subway Schedules: 2025', full "
                               "2025, N/Q/R/W x USE_STOPS, version-deduped "
                               "(11.34M -> 9.99M rows; 746 multi-version "
                               "(line,date) pairs removed). BASELINE year "
                               "(the owner's world)."),
                "sched_2026": ("data/raw/sched_2026_full_dedup.csv — extracted "
                               "from the 8.4 GB official 2026 planning file "
                               "(01/01..07/16), 18 non-Broadway lines x "
                               "USE_STOPS, version-deduped (31.77M -> 27.17M) "
                               "then exact-duplicate rows removed (-> 27.05M): "
                               "the MTA's 05/12/2026 re-issues contained every "
                               "call twice (rows/call = 2.00 in EVERY version "
                               "of every line; 1.00 on 05/11; the two copies "
                               "interleaved, so a consecutive-row dedup would "
                               "miss them). 05/12 is the only affected date "
                               "(anomaly scan of per-date trip counts). 3-yr "
                               "steady state => 2026 H1 == 2025 for these "
                               "lines (sessions 5-6 twins)."),
                "year_seam": ("the 2026 file's BMT rows are POST the mid-2026 "
                              "re-plan (~130 schedule_file_number re-issues "
                              "overlap dates; the limited N calls the Canal "
                              "limited platform Q01 on January-2026 dates) — "
                              "excluded; BMT world = 2025 file. The session-16 "
                              "claim 'the Canal stop landed in the mid-2026 "
                              "re-plan' is WRONG (it tracked R23, not Q01)."),
                "use_stops": ("data/processed/use_stops.json — 470 base ids = "
                              "32 node/range stops ∪ every stop of the 424 "
                              "demand-referenced complexes ∪ Q01 (complex 623's "
                              "entrance rows lack the limited platform). The "
                              "node slice alone would leave 95.8% of demand "
                              "cells un-servable (session 18)."),
                "gtfs": ("DEMOTED to provenance: stops.txt (station names, "
                         "read by choice.py), station_entrances.csv (complex "
                         "map), OSM walk graph. Never for times (machine-"
                         "generated, padded ~1.6-2.5x on BMT locals)."),
                "walk_graph": ("data/raw/osm/walk_network.graphml (Phase 1, "
                               "UTM 18N, 1.34 m/s)"),
                "entrances": ("data/raw/station_entrances.csv (MTA i9wp-a4ja, "
                              "445 complexes, base ids)"),
            },
            "rep_days": REP_DAYS,
            "syn_arr": {
                "rule": ("karr = measured arr (~7-8% of rows, stop-dependent "
                         "MTA timepoints: 8st/14st/49st = 0.000%, Canal local "
                         "R23 = 26.8%) else dep - dwell_synth, where "
                         "dwell_synth = per-(line,stop,dir) median [n>=30] "
                         "else per-(line,node,dir) [n>=30] else "
                         "per-(line,dir) [n>=30] else 50 s (Wolk). The dwell "
                         "table excludes trip-ORIGIN rows (planned turnaround "
                         "holds: R north @34 St p50=p90=300 s); measured-stop "
                         "medians cap at 2 min; node/line levels (busy-"
                         "timepoint averages) cap at the Wolk 50 s; the "
                         "synthesized arr is then clamped to the previous "
                         "in-trip dep (physical floor; guards the file's "
                         "tight blocks, e.g. 28st->34st = 60 s dep->dep)."),
                "dep": ("kdep = measured dep, else arr + dwell_synth where the "
                        "file measured the arrival — the MTA leaves dep BLANK "
                        "exactly at terminus / one-stop calls (5,947 / 27,638 "
                        "rep-day rows in the 2025 / 2026 slices; zero "
                        "mid-trip) — else the v1 2-step backfill (both-"
                        "missing rows only: ~35 / ~5). A final physical floor "
                        "enforces kdep >= karr. Midnight-wrap typos in the "
                        "source (a past-midnight call published with the pre-"
                        "midnight date + date_difference = 0; 31 + 36 rep-day "
                        "rows in the 2026 slice, 0 in 2025; verified in the "
                        "8.4 GB file — the 02/21 + 04/25 re-issues of the same "
                        "row read 11:58 PM dd=0) are repaired +1440 min in "
                        "_split_trips BEFORE trip splitting. Effect vs the "
                        "pre-fix build: one-stop terminus calls v1 dropped are "
                        "recovered, so per-route world trip counts drift by a "
                        "few trips (not a data change)."),
                "caveat": ("legs into a synthesized-arr stop = dep->dep - "
                           "dwell_used. At the zero-arr stops (8st/14st/49st) "
                           "dwell_used = 50 s, matching the MTA's IMPLIED "
                           "planning dwell on the 90 s dep->dep 8st<->14st "
                           "block (90 s for every BMT line, both directions, "
                           "p10=p90, rep days) -> those legs read ~40 s, "
                           "i.e. the 1.5-min dep->dep anchor minus the 50 s "
                           "dwell. If the true planning dwell were 30-60 s, "
                           "legs into those stops carry a +0..20 s constant "
                           "bias (identical in every scenario -> cancels in "
                           "scenario deltas). Measured-stop legs carry "
                           "(dwell_true - dwell_used) ±20-40 s noise, "
                           "unbiased in the sample mean."),
            },
            "nodes": {k: sorted(v) for k, v in self.node_stops.items()},
            "routes": self.routes,
            "trip_counts": {dt: {rt: int(len(t)) for rt, t in self.worlds[dt].items()}
                            for dt in self.worlds},
            "pattern_stats": {
                dt: {rt: {f"dir{int(r.dir)}:{r.pattern}": int(r.trips)
                          for r in t.itertuples(index=False)}
                     for rt, t in pr.items()}
                for dt, pr in self.pattern_stats.items()},
            "dwell_table_node": self._dwell_meta,
            "dwell_table_line": self._dwell_meta_line,
            "anchors": self._anchors(),
            "cross_check_v1_gtfs_trip_counts": {
                "weekday": {"1": 462, "2": 324, "3": 302, "4": 368, "5": 276,
                            "6": 439, "6X": 113, "7": 535, "7X": 107,
                            "A": 344, "B": 220, "C": 222, "D": 296,
                            "E": 410, "F": 388, "FX": 4, "L": 554,
                            "M": 230, "N": 285, "Q": 315, "R": 301,
                            "W": 187},
                "weekend": {"1": 680, "2": 524, "3": 461, "4": 534,
                            "5": 350, "6": 658, "7": 812, "A": 482,
                            "C": 312, "D": 432, "E": 420, "F": 418,
                            "L": 944, "N": 432, "Q": 544, "R": 432},
                "note": ("v1 GTFS-world trip counts (pulled 2026-10-16, the "
                         "post-re-plan Oct-2026 feed) — comparison only; v2 "
                         "worlds are planning-file representative days."),
            },
            "walk_matrix_min": ({a1: {a2: round(float(v), 2) for a2, v in zip(WALK_APS, row)}
                                 for a1, row in zip(WALK_APS, self.walk_matrix)}
                                if self.walk_matrix is not None else None),
            "ap_points": {a: [list(p) for p in v] for a, v in self.ap_points.items()},
        }
        os.makedirs(os.path.dirname(META_OUT), exist_ok=True)
        with open(META_OUT, "w") as f:
            json.dump(meta, f, indent=2)
        self._log(f"wrote {META_OUT}")


# --------------------------------------------------------------------------- #
# CLI / smoke test                                                             #
# --------------------------------------------------------------------------- #

def main():
    import sys
    smoke = "--smoke" in sys.argv[1:]
    c = Corridor(routes=["N", "W"] if smoke else None)
    for dt in c.worlds:
        tot = {rt: len(t) for rt, t in c.worlds[dt].items()}
        print(f"\n{dt}: {sum(tot.values())} corridor trips  {tot}")
        if "N" in c.worlds[dt]:
            nt = c.worlds[dt]["N"]
            share = nt["nodes"].map(lambda L: "8st" in L).mean()
            print(f"  N share stopping 8 St: {share:.1%}")
            tab = c.pattern_stats.get(dt, {}).get("N")
            if tab is not None:
                for r in tab.itertuples(index=False):
                    print(f"  N dir={r.dir} pattern={r.pattern} n={r.trips}")


if __name__ == "__main__":
    main()
