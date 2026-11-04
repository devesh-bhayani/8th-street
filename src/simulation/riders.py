#!/usr/bin/env python
"""
Phase 4 — the riders: the demand side of the simulation.

Builds the per-day (pair, hour) demand surface the choice model consumes.

Day archetypes (2025 = baseline year; the OMNY transition distorts 2026
hourly data, so seasonality comes from 2025)
------------------------------------------------
  sem_wd      2025-09 weekday OD rows   (fall semester)
  break_wd    2025-01 weekday OD rows   (winter break)
  summer_wd   2025-07 weekday OD rows   (summer)
  weekend     2025 all 12 chunks, Sat+Sun rows (full-year average)

The OD `estimated_average_ridership` is a REAL per-date sample (verified
2025-01 chunk: values vary date-over-date, 2.9..12.9 for a busy
pair-hour) — so the per-day value of a selection is
  sum(ridership) / n_dates(selection's date class within its chunk),
the dictionary rule "pair every OD sum with its own day count".

Two streams
-----------
  kind='target'  >=1 endpoint is a target complex (16/167/602/623) —
                 from od_2025_targets (4.4M rows, 2025, 12 monthly
                 7-day chunks). Full 2025 seasonality per archetype.
  kind='through' neither endpoint is a target, but a scenario-affected
                 route (N for B/C, R+W for D/F) serves at least one
                 endpoint — from the FULL Jan-2026 OD (subway_od.csv,
                 6.5M rows, 5 wd + 1 Sat dates + 1 extra Mon). The 4-
                 target OD covers only ~5% of N/W riders, so the through
                 stream is what makes the through-rider cost honest.
                 Seasonality: scaled from Jan-2026 by the 2025 target
                 monthly index (aggregate over the 4 targets) — a
                 documented coarse proxy, swept 0.8-1.2 in scenarios.

Plus (meta / rider-side attributes):
  * complex route lists parsed from OD complex names
    ("14 St-Union Sq (L,N,Q,R,W,4,5,6)" -> {L,N,Q,R,W,4,5,6})
  * student share per target x hour (hourly ridership fare classes,
    Sep-Dec 2025): 8 St 2.5% / W4 2.4% / 14 St 5.1% / Canal 2.9%
  * latent demand at 8 St under B/C: S1/S2/S3/S3shaped hourly
    (latent_demand_report.txt, known-good) — boardings alight at
    partners drawn from the observed 8 St OD distribution;
    alightings board from partners drawn from the observed 8 St
    alighting-origin distribution. new-vs-shifted split (25/50/75)
    is applied in scenarios for the welfare accounting.
  * Silver-door stream spec (owner's daily commute; origin complex is
    a parameter — v1 default 49 St (N,R,W), Coney Island branch;
    destination = campus; the connector time cancels in the delta
    because it is scenario-invariant).
  * Canal BMT discount: complex 623 aggregates the BMT station (R23/
    Q01) and the parallel IRT stations (~100-200 m apart). Its OD
    is 6-dominated; the BMT-call share (measured from the corridor)
    discounts the BMT-route demand at 623.

Outputs: data/processed/sim_demand.csv + sim_demand_meta.json
"""
from __future__ import annotations

import json
import os
import re
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GTFS_REG = os.path.join(PROJECT, "data", "raw", "gtfs_subway")
OD_2025_TARGETS = os.path.join(PROJECT, "data", "raw", "od_2025_targets_oadata.csv")
OD_FULL = os.path.join(PROJECT, "data", "raw", "subway_od.csv")
HOURLY = os.path.join(PROJECT, "data", "raw", "hourly_ridership_2025_2026_targets_oadata.csv")
ENTRANCES_ALL = os.path.join(PROJECT, "data", "raw", "station_entrances.csv")
SIM_DEMAND_OUT = os.path.join(PROJECT, "data", "processed", "sim_demand.csv")
SIM_META_OUT = os.path.join(PROJECT, "data", "processed", "sim_demand_meta.json")

# complex id -> (ap name, node name). The 4 OD targets of the intervention.
TARGETS = {
    "16":  ("8st",  "8st"),
    "167": ("w4",   "w4"),
    "602": ("14st", "14st"),
    "623": ("canal", "canal"),
}
TARGET_IDS = set(TARGETS)

# routes whose service pattern changes in some scenario (N: B/C; R,W: D/F)
AFFECTED_ROUTES = {"N", "R", "W"}

ARCHETYPES = ["sem_wd", "break_wd", "summer_wd", "weekend"]
WD_MONTH = {"sem_wd": "2025-09", "break_wd": "2025-01", "summer_wd": "2025-07"}

# latent demand at 8 St (latent_demand_report.txt, verified): boardings and
# alightings per hour 06-21 for the 4 counterfactual per-call levels.
LATENT_HOURS = list(range(6, 22))
LATENT = {  # scenario: (boardings[hour], alightings[hour])
    "S1": {  # night-level floor
        6: (96, 59), 7: (116, 71), 8: (134, 82), 9: (172, 105), 10: (134, 82),
        11: (116, 71), 12: (153, 94), 13: (134, 82), 14: (153, 94), 15: (153, 94),
        16: (153, 94), 17: (153, 94), 18: (172, 105), 19: (134, 82), 20: (109, 67),
        21: (85, 52),
    },
    "S2": {  # weekend-level
        6: (250, 297), 7: (302, 358), 8: (351, 416), 9: (448, 531), 10: (351, 416),
        11: (302, 358), 12: (399, 473), 13: (351, 416), 14: (399, 473), 15: (399, 473),
        16: (399, 473), 17: (399, 473), 18: (448, 531), 19: (351, 416), 20: (286, 338),
        21: (220, 261),
    },
    "S3": {  # station-parity (headline)
        6: (266, 289), 7: (321, 348), 8: (373, 404), 9: (477, 516), 10: (373, 404),
        11: (321, 348), 12: (425, 460), 13: (373, 404), 14: (425, 460), 15: (425, 460),
        16: (425, 460), 17: (425, 460), 18: (477, 516), 19: (373, 404), 20: (304, 329),
        21: (234, 254),
    },
    "S3shaped": {  # peak-weighted sensitivity
        6: (36, 39), 7: (152, 165), 8: (520, 564), 9: (437, 474), 10: (199, 216),
        11: (166, 180), 12: (289, 313), 13: (300, 325), 14: (395, 428), 15: (541, 586),
        16: (654, 709), 17: (792, 858), 18: (802, 869), 19: (467, 506), 20: (324, 351),
        21: (218, 236),
    },
}
LATENT_TOTALS = {s: (sum(b for b, a in t.values()), sum(a for b, a in t.values()))
                 for s, t in LATENT.items()}

# owner's daily commute (Silver Center door; building verified).
# 2026-11-03 (session 29): the v1 49 St / "Coney Island" placeholder was
# WRONG. The owner lives at 18th Ave & 72nd St, New Utrecht/Bay Ridge
# (ZIP 11204); BOTH candidate origin stations are real, resolvable GTFS
# stops already in the 470-stop universe and the built corridor world
# (the session-28 handoff's "synthetic origin" premise was a name-vs-ID
# lookup error — it searched station NAMES in an ID-keyed file):
#   D 71 St = GTFS B17 (6919 New Utrecht Ave) = complex 64, label "D"
#   N 18 Av = GTFS N05 (18th Ave & 64th St)   = complex 74, label "N"
# The owner rides the D daily because the N does not stop at 8 St-NYU.
# Connector walk home -> station (4.5 mph x 1.3 street-grid factor, the
# session-23 walk convention): D 71 St = 6.8 min, N 18 Av = 7.9 min.
# Modelled as two branches; reported personal = the better branch per
# scenario; anchor_branch = the owner's stated "today" ride.
SILVER = {
    "home": "18th Ave & 72nd St, New Utrecht/Bay Ridge, Brooklyn (ZIP 11204)",
    "branches": [
        {"origin_complex": "64", "origin_name": "71 St", "routes": ["D"],
         "o_walk": 6.8, "label": "D 71 St"},
        {"origin_complex": "74", "origin_name": "18 Av", "routes": ["N"],
         "o_walk": 7.9, "label": "N 18 Av"},
    ],
    "dest": "campus",              # Silver Center door (walk-matrix 'campus' point)
    "hours": [8, 18],              # owner rides daily; AM+PM commute
    "riders": 1,
    "anchor_branch": "D 71 St",
    "note": "single-rider case study stream; per-branch door-stream = best "
            "option from that branch (lw.options: o_walk = measured "
            "connector, d_walk = RAW alight walk x wp = the canonical 2x "
            "rule - the v1 stream passed wp*ow AND wp, a wp^2 "
            "double-count); reported personal = min across branches",
}

ROUTE_RE = re.compile(r"\(([^()]+)\)")
KNOWN_ROUTES = {"N", "Q", "R", "W", "1", "2", "3", "4", "5", "6", "6X",
                "7", "7X", "A", "C", "E", "B", "D", "F", "M", "FX", "L"}


def parse_route_list(name: str) -> list:
    """Route list from an OD complex name: union of all parenthesized
    groups ("Chambers St (A,C)/WTC (E)/Park Pl (2,3" -> A C E 2 3)."""
    routes = set()
    for group in ROUTE_RE.findall(name or ""):
        for r in group.split(","):
            r = r.strip()
            if r in KNOWN_ROUTES:
                routes.add(r)
    return sorted(routes)


def log(msg):
    print(f"[riders] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# stream 1: target-side demand from the 2025 target OD                         #
# --------------------------------------------------------------------------- #
def load_target_od() -> pd.DataFrame:
    t0 = time.time()
    log(f"reading {os.path.basename(OD_2025_TARGETS)} ...")
    df = pd.read_csv(
        OD_2025_TARGETS,
        usecols=["timestamp", "day_of_week", "hour_of_day",
                 "origin_station_complex_id", "origin_station_complex_name",
                 "destination_station_complex_id", "destination_station_complex_name",
                 "estimated_average_ridership"],
        dtype={"origin_station_complex_id": str,
               "destination_station_complex_id": str,
               "origin_station_complex_name": str,
               "destination_station_complex_name": str},
    )
    ts = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df[ts.notna()].copy()
    df["date"] = ts.dt.date
    df["month"] = ts.dt.strftime("%Y-%m")
    df["dow"] = ts.dt.dayofweek
    df = df.dropna(subset=["estimated_average_ridership"])
    df = df.rename(columns={
        "origin_station_complex_id": "origin", "destination_station_complex_id": "dest",
        "origin_station_complex_name": "origin_name", "destination_station_complex_name": "dest_name",
        "estimated_average_ridership": "ridership",
    })
    log(f"  {len(df):,} rows in {time.time() - t0:.0f}s "
        f"({df['origin'].nunique()}+{df['dest'].nunique()} complexes)")
    return df


def target_stream(df: pd.DataFrame) -> pd.DataFrame:
    """Per (archetype, origin, dest, hour) per-day demand.

    per-day = sum(ridership in selection) / n_dates(selection's date class).
    A (pair, hour) present on k of the 7 chunk dates contributes to the
    class sum; dividing by the class's date count (5 wd / 2 we / 7 all)
    is the dictionary per-day rule.
    """
    out = []
    for arch in ARCHETYPES:
        if arch == "weekend":
            # all 12 chunks: 24 weekend dates (2 per chunk) — divide by the
            # selection's own date count (dictionary per-day rule)
            sel = df[df["dow"] >= 5]
            label = "2025 all 12 chunks, Sat+Sun"
        else:
            sel = df[(df["dow"] < 5) & (df["month"] == WD_MONTH[arch])]
            label = f"{WD_MONTH[arch]} weekday"
        ndays = int(sel["date"].nunique())
        # per (pair, hour): sum over the selection's dates / date count
        g = (sel.groupby(["origin", "dest", "origin_name", "dest_name", "hour_of_day"])
             .agg(ridership_sum=("ridership", "sum")).reset_index())
        g["rides"] = g["ridership_sum"] / ndays
        g = g[g["rides"] > 0]
        g["archetype"] = arch
        g["kind"] = "target"
        g["origin_routes"] = g["origin_name"].map(parse_route_list)
        g["dest_routes"] = g["dest_name"].map(parse_route_list)
        g["complexes"] = g.apply(lambda r: {r["origin"], r["dest"]}, axis=1)
        g = g[["archetype", "kind", "origin", "dest", "origin_name", "dest_name",
               "hour_of_day", "rides", "origin_routes", "dest_routes", "complexes"]]
        g = g.rename(columns={"hour_of_day": "hour"})
        out.append(g)
        log(f"  {arch} ({label}): {len(g):,} (pair,hour) cells, "
            f"{g['rides'].sum():,.0f} riders/day, "
            f"{g.groupby(['origin','dest'])['rides'].sum().nunique()} pairs")
    tab = pd.concat(out, ignore_index=True)
    log(f"target stream: {len(tab):,} cells, {tab['rides'].sum():,.0f} riders/day total")
    return tab


def student_share() -> dict:
    """Target x hour student share (Sep-Dec 2025 hourly ridership fare classes)
    + overall per target. 8 St 2.5% / W4 2.4% / 14 St 5.1% / Canal 2.9%."""
    hf = pd.read_csv(HOURLY, dtype={"station_complex_id": str})
    ts = pd.to_datetime(hf["transit_timestamp"], errors="coerce")
    hf = hf[(ts >= "2025-09-01") & (ts < "2026-01-01") & ts.notna()]
    hf["hour"] = ts.dt.hour
    by = hf.groupby(["station_complex_id", "fare_class_category", "hour"])["ridership"].sum()
    out = {}
    for cid in TARGET_IDS:
        sub = hf[hf["station_complex_id"] == cid]
        tot_h = sub.groupby("hour")["ridership"].sum()
        stu_h = sub[sub["fare_class_category"] == "OMNY - Students"].groupby("hour")["ridership"].sum()
        share_h = (stu_h / tot_h).fillna(0.0)
        out[cid] = {
            "overall": float(stu_h.sum() / tot_h.sum()),
            "by_hour": {int(h): float(share_h.get(h, 0.0)) for h in range(24)},
        }
    return out


def canal_bmt_share() -> dict:
    """Complex 623 aggregates the BMT station (R23/Q01) and the parallel IRT
    stations (~100-200 m away). The complex's OD is 6-dominated, so the
    BMT-route demand at 623 must be discounted by the BMT call share of the
    complex (calls as a ridership proxy — documented approximation; the AFC
    file does not split by structure). Measured from the REG GTFS stop_times
    for every platform of complex 623, per modeled route, weekday.
    Returns {route: bmt_share} for routes that call the complex at all.
    """
    en = pd.read_csv(ENTRANCES_ALL, dtype=str)
    sub = en[en["Complex ID"] == "623"]
    base = set()
    for s in sub["GTFS Stop ID"].dropna():  # semicolon-joined cells possible
        base |= {t.strip() for t in str(s).split(";") if t.strip()}
    stops = {s + x for s in base for x in ("", "N", "S")}  # platform ids in stop_times
    bmt = {s for s in stops if s[:1] in ("R", "Q")}  # BMT Crosby/Canal platforms
    irt = stops - bmt  # IRT Broadway/6 + 1/2 (M20)
    stt = pd.read_csv(os.path.join(GTFS_REG, "stop_times.txt"),
                      dtype={"trip_id": str, "stop_id": str})
    tr = pd.read_csv(os.path.join(GTFS_REG, "trips.txt"), dtype=str)
    rt = pd.read_csv(os.path.join(GTFS_REG, "routes.txt"), dtype=str)
    rmap = dict(zip(rt["route_id"], rt["route_short_name"]))
    tr["route"] = tr["route_id"].map(rmap)
    stt = stt[stt["stop_id"].isin(stops)]
    stt = stt.merge(tr[["trip_id", "route"]], on="trip_id")
    stt = stt[stt["route"].notna()]
    per_route = {}
    for route, g in stt.groupby("route"):
        cb = g["stop_id"].isin(bmt).sum()
        ci = g["stop_id"].isin(irt).sum()
        if cb + ci > 0:
            per_route[str(route)] = float(cb / (cb + ci))
    log(f"  Canal 623 stops: BMT {sorted(bmt)} / IRT {sorted(irt)}; "
        f"bmt share { {k: round(v, 3) for k, v in per_route.items()} }")
    return per_route


def load_complex_names() -> dict:
    """complex id -> (name, routes) from the entrances file (445 complexes)."""
    en = pd.read_csv(ENTRANCES_ALL, dtype=str)
    names = en.dropna(subset=["Complex ID"]).groupby("Complex ID")["Stop Name"].first()
    out = {}
    for cid, name in names.items():
        out[str(cid)] = (str(name), parse_route_list(str(name)))
    return out


# --------------------------------------------------------------------------- #
# stream 2: through demand from the full Jan-2026 OD                           #
# --------------------------------------------------------------------------- #
def load_full_od(corridor) -> pd.DataFrame:
    """Full OD (all pairs, Jan-2026, 5 wd + 1 Sat + 1 extra Mon).

    Per-day = sum / n_dates within the file's date class. Kept only where a
    scenario-affected route (N/R/W) serves at least one endpoint (any
    scenario's effect must pass through such a route; see module docstring).
    Seasonality factors (applied by scenarios via meta) are the 2025 target
    monthly index, computed separately.
    """
    t0 = time.time()
    log(f"reading {os.path.basename(OD_FULL)} (1.3 GB) in chunks, aggregating per chunk ...")
    names = load_complex_names()
    aggs = []
    n_rows = n_kept = 0
    for i, ch in enumerate(pd.read_csv(
            OD_FULL,
            usecols=["Timestamp", "Day of Week", "Hour of Day",
                     "Origin Station Complex ID", "Origin Station Complex Name",
                     "Destination Station Complex ID", "Destination Station Complex Name",
                     "Estimated Average Ridership"],
            dtype=str, chunksize=1_000_000)):
        df = ch.rename(columns={"Origin Station Complex ID": "origin",
                               "Origin Station Complex Name": "origin_name",
                               "Destination Station Complex ID": "dest",
                               "Destination Station Complex Name": "dest_name"})
        ts = pd.to_datetime(df["Timestamp"], errors="coerce")
        df = df[ts.notna()]
        df["date"] = ts[ts.notna()].dt.date
        df["dow"] = ts[ts.notna()].dt.dayofweek
        df["hour"] = pd.to_numeric(df["Hour of Day"], errors="coerce")
        df["ridership"] = pd.to_numeric(df["Estimated Average Ridership"], errors="coerce")
        df = df.dropna(subset=["hour", "ridership"]).astype({"hour": int})
        # vectorized name fallback (entrances file covers all 424)
        miss_o = df["origin_name"].isna() | (df["origin_name"] == "")
        df.loc[miss_o, "origin_name"] = df.loc[miss_o, "origin"].map(names).map(lambda t: t[0] if t else "?")
        miss_d = df["dest_name"].isna() | (df["dest_name"] == "")
        df.loc[miss_d, "dest_name"] = df.loc[miss_d, "dest"].map(names).map(lambda t: t[0] if t else "?")
        df["origin_routes"] = df["origin_name"].map(parse_route_list)
        df["dest_routes"] = df["dest_name"].map(parse_route_list)
        # prune: no target endpoint AND an affected route serves >=1 endpoint
        hit = (df["origin_routes"].map(lambda L: any(r in AFFECTED_ROUTES for r in L))
               | df["dest_routes"].map(lambda L: any(r in AFFECTED_ROUTES for r in L)))
        notarget = ~df["origin"].isin(TARGET_IDS) & ~df["dest"].isin(TARGET_IDS)
        df = df[hit & notarget]
        g = (df.groupby(["origin", "dest", "origin_name", "dest_name", "date", "dow", "hour"])
             .agg(ridership_sum=("ridership", "sum")).reset_index())
        aggs.append(g)
        n_rows += len(ch)
        n_kept += len(g)
        log(f"  chunk {i + 1}: {len(ch):,} rows -> {len(g):,} kept cells ({time.time() - t0:.0f}s)")
    df = pd.concat(aggs, ignore_index=True)
    df["ridership"] = df["ridership_sum"]
    df = df.drop(columns=["ridership_sum"])
    df["origin_routes"] = df["origin_name"].map(parse_route_list)
    df["dest_routes"] = df["dest_name"].map(parse_route_list)
    log(f"  total: {n_rows:,} rows -> {len(df):,} (pair,hour,date-class) cells, kept {n_kept:,}")
    return df


def through_stream(df: pd.DataFrame) -> pd.DataFrame:
    """Per (day-class, origin, dest, hour) per-day demand.

    One base surface per day class; the 4 archetypes are produced in
    scenarios by scaling with the 2025 season factors (meta):
      wd archetypes  = wd base x (2025 month target aggregate / Jan-2025)
      weekend       = we base x (2025 avg weekend / Jan-2025 weekday ratio)
    wd class: the file's weekday dates (5 Jan + 1 May Mon = 6 dates).
    weekend class: the file's single Saturday (Jan 10) — Sunday is absent
    from the file; Saturday stands in for the weekend archetype (the known
    coarseness, covered by the 0.8-1.2 through-scale sweep).
    """
    wd = df[df["dow"] < 5]
    we = df[df["dow"] >= 5]
    nd_wd = int(wd["date"].nunique())
    nd_we = int(we["date"].nunique())
    tabs = []
    for label, sel, nd in [("wd", wd, nd_wd), ("weekend", we, nd_we)]:
        # (the per-chunk aggregate already sums ridership per date; a (pair,
        # hour) present on k dates sums to k daily values -> / nd = per-day)
        g = (sel.groupby(["origin", "dest", "origin_name", "dest_name", "hour"])
             .agg(ridership_sum=("ridership", "sum")).reset_index())
        g["rides"] = g["ridership_sum"] / nd
        g = g[g["rides"] > 0]
        # the groupby dropped the derived route lists; re-derive from names
        g["origin_routes"] = g["origin_name"].map(parse_route_list)
        g["dest_routes"] = g["dest_name"].map(parse_route_list)
        g["day_class"] = label
        tabs.append(g)
        log(f"  {label}: {len(g):,} (pair,hour) cells, {g['rides'].sum():,.0f} riders/day")
    tab = pd.concat(tabs, ignore_index=True)
    tab["archetype"] = "base"  # scenarios expand via through_season_factors
    tab["kind"] = "through"
    tab = tab[["day_class", "archetype", "kind", "origin", "dest", "origin_name",
               "dest_name", "hour", "rides", "origin_routes", "dest_routes"]]
    log(f"through stream: {len(tab):,} cells, "
        f"{tab['rides'].sum():,.0f} riders/day (wd dates={nd_wd}, we dates={nd_we})")
    return tab


# --------------------------------------------------------------------------- #
# main                                                                         #
# --------------------------------------------------------------------------- #
def main():
    t0 = time.time()
    from simulation.corridor import Corridor
    corridor = Corridor(verbose=False)

    od = load_target_od()
    tab_t = target_stream(od)

    # per-complex, per-month, per-day-class totals over the 4 targets (2025).
    # wd class = 5 dates/chunk, we class = 2 dates/chunk (dictionary per-day rule).
    anchor = {}
    month_class = {}  # (month, class) -> {cid: per-day total}
    for month in sorted(od["month"].unique()):
        for cls, mask, days in [("wd", od["dow"] < 5, 5), ("we", od["dow"] >= 5, 2)]:
            sel = od[(od["month"] == month) & mask]
            o = sel[sel["origin"].isin(TARGET_IDS)].groupby("origin")["ridership"].sum() / days
            d = sel[sel["dest"].isin(TARGET_IDS)].groupby("dest")["ridership"].sum() / days
            month_class[(month, cls)] = {
                cid: float(o.get(cid, 0) + d.get(cid, 0)) for cid in TARGET_IDS}
    months = sorted(od["month"].unique())
    for arch in ARCHETYPES:
        if arch == "weekend":
            # full-year average weekend (12 monthly weekend totals)
            anchor[arch] = {cid: float(np.mean([month_class[(m, "we")][cid] for m in months]))
                            for cid in TARGET_IDS}
        else:
            anchor[arch] = month_class[(WD_MONTH[arch], "wd")]
    # through-stream season factors, relative to Jan-2025 (the through base
    # month) — wd archetypes vs Jan wd; weekend vs Jan we (the weekend base
    # surface is already at weekend level, so the divisor must be Jan WEEKEND)
    season = {
        "break_wd": 1.0,
        "sem_wd": sum(month_class[("2025-09", "wd")].values()) / sum(month_class[("2025-01", "wd")].values()),
        "summer_wd": sum(month_class[("2025-07", "wd")].values()) / sum(month_class[("2025-01", "wd")].values()),
        "weekend": (np.mean([sum(month_class[(m, "we")].values()) for m in months])
                    / sum(month_class[("2025-01", "we")].values())),
    }

    tab_f = load_full_od(corridor)
    tab_th = through_stream(tab_f)

    # latent: partner distributions for the 8 St boardings/alightings
    l8 = tab_t[(tab_t["origin"] == "16")].groupby("dest")["rides"].sum().sort_values(ascending=False)
    a8 = tab_t[(tab_t["dest"] == "16")].groupby("origin")["rides"].sum().sort_values(ascending=False)
    latent_dist = {
        "board_dest": {k: float(v) for k, v in l8.items() if v > 0},
        "alight_origin": {k: float(v) for k, v in a8.items() if v > 0},
    }

    demand = pd.concat([tab_t, tab_th], ignore_index=True)
    os.makedirs(os.path.dirname(SIM_DEMAND_OUT), exist_ok=True)
    demand.to_csv(SIM_DEMAND_OUT, index=False)
    log(f"wrote {SIM_DEMAND_OUT} ({len(demand):,} cells)")

    students = student_share()
    bmt = canal_bmt_share()
    all_complexes = set(demand["origin"]) | set(demand["dest"])
    # report cross-check: 8 St full-year 2025 weekday hour profile (boardings+alightings)
    wd_all = od[(od["dow"] < 5)]
    prof = (wd_all[(wd_all["origin"] == "16") | (wd_all["dest"] == "16")]
            .groupby("hour_of_day")["ridership"].sum()
            / od[(od["dow"] < 5)]["date"].nunique())
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sources": {
            "target_od": "data/raw/od_2025_targets_oadata.csv (2025, 12 monthly 7-day chunks; "
                         "per-day = class sum / class date count)",
            "through_od": "data/raw/subway_od.csv (Jan-2026 full OD: 5 Jan wd + 1 Sat + 1 May Mon dates; "
                          "pruned to pairs where an affected route N/R/W serves >=1 endpoint)",
            "students": "hourly_ridership_2025_2026 (Sep-Dec 2025 fare classes)",
        },
        "targets": {cid: list(v) for cid, v in TARGETS.items()},
        "complexes": {"in_demand_table": len(all_complexes)},
        "archetypes": {a: {k: round(v) for k, v in anchor[a].items()} for a in ARCHETYPES},
        "through_season_factors": {k: round(v, 4) for k, v in season.items()},
        "canal_bmt_share": {k: round(v, 4) for k, v in bmt.items()},
        "latent_demand": {s: {"daily_board": LATENT_TOTALS[s][0],
                              "daily_alight": LATENT_TOTALS[s][1]} for s in LATENT},
        "latent_hourly": LATENT,
        "latent_dist_top": {k: dict(list(v.items())[:15]) for k, v in latent_dist.items()},
        "silver": SILVER,
        "student_share": {k: {"overall": round(v["overall"], 4),
                              "by_hour": {str(h): round(x, 4) for h, x in v["by_hour"].items()}}
                          for k, v in students.items()},
        "sanity_anchors": {
            "note": "per complex per day, boardings+alightings (target stream, 2025). "
                    "Cross-check vs od_2025_report.txt known-good: 8st wd Jan = 22,054; "
                    "8st full-year 2025 weekday 8am = 875 (report sec 4)",
            "8st_by_archetype": {a: round(anchor[a]["16"]) for a in ARCHETYPES},
            "14st_by_archetype": {a: round(anchor[a]["602"]) for a in ARCHETYPES},
            "8st_wd_hour_profile": {int(h): round(float(v)) for h, v in prof.items()},
        },
    }
    with open(SIM_META_OUT, "w") as f:
        json.dump(meta, f, indent=2, default=str)
    log(f"wrote {SIM_META_OUT}")
    log(f"done in {time.time() - t0:.0f}s")
    for cid, name in [("16", "8 St"), ("602", "14 St"), ("623", "Canal"), ("167", "W4")]:
        row = "  ".join(f"{a}={anchor[a][cid]:>10,.0f}" for a in ARCHETYPES)
        log(f"  {name:>6}: {row}")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # src/
    main()
