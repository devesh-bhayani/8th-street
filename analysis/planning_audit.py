#!/usr/bin/env python
"""
Phase 4 — audit the MTA official planning files (the simulation's time layer).

The Oct-2026 GTFS feeds' running times are machine-generated (padded
~1.6-2.5x on BMT local segments — see analysis/feed_corruption_*.py), so the
simulation's time layer comes from the MTA's published timetables instead:
  --src 2025 : data/raw/sched_2025_broadway_seg.csv
               (Socrata q9nv-uegs; N/Q/R/W only; stops R14-R29; full 2025)
  --src 2026 : data/raw/sched_2026_nodes.csv
               (extracted from the 8.4 GB g8es-h7gb file; ALL lines;
               the 10 corridor nodes + BMT range stops; 2026-01-01..07/16)

This script is the verification step BEFORE the corridor is rebuilt: it
measures, per (line, daytype, direction):
  * stop-pattern census over the 10 logical corridor nodes (+ BMT range)
  * per-node calls/day + headway gaps (the frequency anchors)
  * per-segment running times dep->dep (the time anchors, vs Wolk/GTFS)
  * dwells (where arrivals are populated)
  * per-day row totals (representative-day selection + seasonality)
  * integrity: double-call detection, stop-order monotonicity

Outputs: data/processed/planning_audit_{src}.txt (human report) +
         data/processed/planning_audit_{src}.json (machine-readable)

pandas-3.0 notes: no groupby.apply-of-set, no per-group array aggs,
no itertuples-in; everything is pivot/diff/quantile on arrays.
"""
from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # analysis/ -> project root

# logical node <- base stop id (corridor.py NODE_BASE_STOPS)
STOP2NODE = {
    "R16": "times", "127": "times", "725": "times", "A27": "times",
    "R17": "34st", "D17": "34st", "128": "34st",
    "R18": "28st", "129": "28st", "633": "28st",
    "R19": "23st", "130": "23st", "634": "23st", "D18": "23st",
    "R20": "14st", "635": "14st", "132": "14st", "A31": "14st",
    "D19": "14st", "L03": "14st",
    "R21": "8st",
    "R22": "prince",
    "R23": "canal", "Q01": "canal",
    "R24": "hall",
    "R27": "whitehall",
}
RANGE2NODE = {"R14": "57st", "R15": "49st", "R28": "court", "R29": "jay"}
BMT_NODES = ["times", "34st", "28st", "23st", "14st", "8st", "prince",
             "canal", "hall", "whitehall"]
MODEL_ROUTES = ["N", "Q", "R", "W", "1", "2", "3", "4", "5", "6", "6X",
                "7", "7X", "A", "C", "E", "B", "D", "F", "M", "FX", "L"]


def _parse_iso(s):
    """'2025-01-01T00:22:00.000' -> (Timestamp, clock_min) or None."""
    if not isinstance(s, str) or len(s) < 19 or "T" not in s:
        return None
    try:
        d = pd.Timestamp(s)
        return d, d.hour * 60 + d.minute + d.second / 60.0
    except Exception:
        return None


def _parse_mta(s):
    """'01/01/2026 12:04:30 AM' -> (Timestamp, clock_min) or None."""
    if not isinstance(s, str):
        return None
    for fmt in ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S"):
        try:
            d = pd.Timestamp(pd.to_datetime(s, format=fmt))
            return d, d.hour * 60 + d.minute + d.second / 60.0
        except Exception:
            continue
    return None


def _abs_minutes(times, dates, diffs):
    """Absolute minutes from the service date (handles past-midnight)."""
    out = np.full(len(times), np.nan)
    for i, (s, d, x) in enumerate(zip(times, dates, diffs)):
        p = _parse_iso(s) or _parse_mta(s)
        if p is None:
            continue
        d2, clock = p
        base = (d2 - d).days
        if x and x >= 1:
            base = max(base, 1)
        if base < 0:
            base += 1
        out[i] = base * 1440 + clock
    return out


def load(src: str) -> pd.DataFrame:
    path = os.path.join(PROJECT, "data", "raw",
                        f"sched_{src}_broadway_seg.csv" if src == "2025"
                        else f"sched_{src}_nodes.csv")
    t0 = time.time()
    df = pd.read_csv(path, dtype=str, low_memory=False)
    print(f"[audit{src}] loaded {len(df):,} rows from {os.path.basename(path)} "
          f"in {time.time()-t0:.0f}s")
    # the planning file's Line column mislabels W trips (Line='N', Trip
    # Line='W' — the classic gotcha); Trip Line is the true service
    if "trip_line" in df.columns:
        df["line"] = df["trip_line"]
    df["date"] = pd.to_datetime(df["service_date"].str[:10], errors="coerce")
    ok_date = df["date"].notna()
    dd = pd.to_numeric(df["date_difference"], errors="coerce").fillna(0).to_numpy()
    dates = df["date"].to_numpy()
    df["dep_min"] = _abs_minutes(df["departure_time"].to_numpy(), dates, dd)
    df["arr_min"] = _abs_minutes(df["arrival_time"].to_numpy(), dates, dd)
    df = df[ok_date].copy()
    dow = df["date"].dt.dayofweek
    df["daytype"] = np.where(dow < 5, "weekday", "weekend")
    df["dir"] = np.where(df["direction"].str.upper() == "S", 1, 0)
    df["stop_order"] = pd.to_numeric(df["stop_order"], errors="coerce")
    print(f"[audit{src}] dep parsed: {df['dep_min'].notna().sum():,}/{len(df):,} "
          f"({100 * df['dep_min'].isna().mean():.2f}% blank); "
          f"arr parsed: {df['arr_min'].notna().sum():,} "
          f"({100 * df['arr_min'].notna().mean():.2f}%)")
    return df


def trip_split(df: pd.DataFrame) -> pd.DataFrame:
    """trips = (date, train_id, dir); split a group on a stop double-call or
    a >180-min gap between consecutive rows (train re-assignment)."""
    df = df.sort_values(["date", "train_id", "dir", "stop_order"],
                        kind="mergesort").reset_index(drop=True)
    g = df.groupby(["date", "train_id", "dir"], sort=False)
    ids = np.empty(len(df), dtype=object)
    n_split = 0
    n_groups = 0
    off = 0
    for (d, tid, dir_id), sg in g:
        n_groups += 1
        seen = set()
        prev = np.nan
        t = 0
        stops = sg["gtfs_stop_id"].to_numpy()
        deps = sg["dep_min"].to_numpy()
        chunk = np.empty(len(sg), dtype=object)
        for i in range(len(sg)):
            if stops[i] in seen or (np.isfinite(deps[i]) and np.isfinite(prev)
                                    and abs(deps[i] - prev) > 180):
                t += 1
                seen = set()
            seen.add(stops[i])
            if np.isfinite(deps[i]):
                prev = deps[i]
            chunk[i] = f"{d.date()}|{tid}|{dir_id}|{t}"
        if t > 0:
            n_split += 1
        ids[off:off + len(sg)] = chunk
        off += len(sg)
    df["trip_id"] = ids
    print(f"[audit] trips: {df['trip_id'].nunique():,} from {n_groups:,} groups "
          f"(groups split into multi-leg: {n_split:,})")
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", choices=["2025", "2026"], required=True)
    args = ap.parse_args()
    src = args.src

    df = load(src)
    df["node"] = df["gtfs_stop_id"].map(STOP2NODE)
    df["range"] = df["gtfs_stop_id"].map(RANGE2NODE)
    unmap = sorted(set(df["gtfs_stop_id"].unique())
                   - set(STOP2NODE) - set(RANGE2NODE))
    print(f"[audit] stop ids not mapped to node/range: {unmap or 'none'}")

    df = trip_split(df)

    # trip-level attributes (constant within a trip -> drop_duplicates)
    trip_attr = df.drop_duplicates("trip_id")[
        ["trip_id", "line", "trip_line", "dir", "daytype", "service_date", "date"]]
    trip_attr = trip_attr.rename(columns={"service_date": "sdate"})

    # pattern bitstrings via pivot (pandas-3 safe: no groupby.apply-of-set)
    nsub = df.dropna(subset=["node"])
    pv = nsub.pivot_table(index="trip_id", columns="node", values="dep_min",
                          aggfunc="count")
    for n in BMT_NODES:
        if n not in pv.columns:
            pv[n] = 0
    bits = pv[BMT_NODES].fillna(0).gt(0).astype("U1").to_numpy()
    trip_attr["pattern"] = trip_attr["trip_id"].map(
        dict(zip(pv.index, np.char.add.reduce(bits, axis=1)))
    ).fillna("0" * len(BMT_NODES))
    rsub = df.dropna(subset=["range"])
    if len(rsub):
        rpv = rsub.pivot_table(index="trip_id", columns="range",
                               values="dep_min", aggfunc="count")
        rnames = sorted(rpv.columns)
        rbits = rpv[rnames].fillna(0).gt(0).astype("U1").to_numpy()
        trip_attr["range"] = trip_attr["trip_id"].map(
            dict(zip(rpv.index, np.char.add.reduce(rbits, axis=1)))
        ).fillna("-")
    else:
        trip_attr["range"] = "-"

    out = {"src": src, "rows": int(len(df)), "trips": int(len(trip_attr)),
           "date_min": str(trip_attr["sdate"].min())[:10],
           "date_max": str(trip_attr["sdate"].max())[:10],
           "dates": int(trip_attr["date"].nunique())}

    # ------------------------------------------------- 1. pattern census
    pat = {}
    for (ln, dt, dr), sg in trip_attr.groupby(["line", "daytype", "dir"]):
        if ln not in MODEL_ROUTES:
            continue
        vc = sg["pattern"].value_counts()
        pat[f"{ln}|{dt}|{int(dr)}"] = {p: int(c) for p, c in vc.items()}
    out["pattern_census"] = pat

    # ------------------------------------------------- 2. node stats
    nc = df.dropna(subset=["node"]).copy()
    nc["sdate10"] = nc["date"].dt.strftime("%Y-%m-%d")
    nodes_stats = {}
    for (ln, dt), sg in nc.groupby(["line", "daytype"]):
        if ln not in MODEL_ROUTES:
            continue
        for node, sg2 in sg.groupby("node"):
            per_date = sg2.groupby("sdate10").size()
            d = sg2.dropna(subset=["dep_min"]).sort_values(["sdate10", "dep_min"])
            gap = d.groupby("sdate10")["dep_min"].diff().to_numpy()
            gap = gap[np.isfinite(gap) & (gap > 0) & (gap < 180)]
            dw = sg2.dropna(subset=["dep_min", "arr_min"])
            dwell = (dw["dep_min"] - dw["arr_min"]).to_numpy()
            dwell = dwell[(dwell > 0) & (dwell < 30)]
            nodes_stats[f"{ln}|{dt}|{node}"] = {
                "calls_per_day": round(float(per_date.mean()), 1),
                "calls_total": int(per_date.sum()),
                "n_days": int(len(per_date)),
                "headway_med_min": round(float(np.median(gap)), 2) if len(gap) else None,
                "headway_p90_min": round(float(np.percentile(gap, 90)), 2) if len(gap) else None,
                "dwell_med_s": round(float(np.median(dwell)) * 60, 1) if len(dwell) else None,
                "n_dwell_obs": int(len(dwell)),
            }
    out["node_stats"] = nodes_stats

    # ------------------------------------------------- 3. segment runs
    # positional prev (trips are contiguous after the sort) — immune to the
    # pandas-3 groupby-shift index-alignment trap across reset_index/merge
    seg = df.dropna(subset=["node", "dep_min"]).sort_values(
        ["trip_id", "stop_order"]).reset_index(drop=True)
    tids = seg["trip_id"].to_numpy()
    deps = seg["dep_min"].to_numpy()
    nodes = seg["node"].to_numpy()
    boundary = np.r_[True, tids[1:] != tids[:-1]]
    prev_dep = np.where(boundary, np.nan, np.roll(deps, 1))
    prev_node = np.where(boundary, None, np.roll(nodes, 1))
    ok = (~boundary) & (nodes != prev_node)
    run_min = deps - prev_dep
    m = ok & np.isfinite(run_min) & (run_min > 0) & (run_min < 60)
    ta = trip_attr.set_index("trip_id")
    sel = ta.loc[tids[m]]
    segd = pd.DataFrame({
        "line": sel["line"].to_numpy(), "daytype": sel["daytype"].to_numpy(),
        "dir": sel["dir"].to_numpy(), "from": prev_node[m],
        "node": nodes[m], "run_min": run_min[m],
    })
    segd = segd[segd["line"].isin(MODEL_ROUTES)]
    runs = {}
    for (ln, dt, dr, a, b), v in segd.groupby(
            ["line", "daytype", "dir", "from", "node"])["run_min"]:
        runs[f"{ln}|{dt}|{int(dr)}|{a}->{b}"] = {
            "n": int(len(v)),
            "med_min": round(float(np.median(v)), 2),
            "mean_min": round(float(np.mean(v)), 2),
            "p25_min": round(float(np.quantile(v, 0.25)), 2),
            "p75_min": round(float(np.quantile(v, 0.75)), 2),
        }
    out["segment_runs"] = runs

    # ------------------------------------------------- 4. rep days + monthly 8st
    day_total = (nc.groupby(["sdate10", "line", "daytype"])
                  .size().rename("size").reset_index())
    rep_days = {}
    for ln in MODEL_ROUTES:
        for dt in ("weekday", "weekend"):
            sub = day_total[(day_total["line"] == ln) & (day_total["daytype"] == dt)]
            if len(sub):
                rep_days[f"{ln}|{dt}"] = sub.loc[sub["size"].idxmax(), "sdate10"]
    out["rep_days_maxday"] = rep_days

    e8 = nc[nc["node"] == "8st"].copy()
    e8["month"] = e8["sdate10"].str[:7]
    monthly = (e8.groupby(["line", "daytype", "month"]).size()
               .reset_index(name="calls"))
    days_m = (nc.assign(month=nc["sdate10"].str[:7])
              .groupby(["line", "daytype", "month"])["sdate10"].nunique()
              .reset_index(name="n_days"))
    monthly = monthly.merge(days_m, on=["line", "daytype", "month"])
    monthly["per_day"] = monthly["calls"] / monthly["n_days"]
    out["monthly_8st_per_day"] = {
        f"{r.line}|{r.daytype}|{r.month}": round(float(r.per_day), 1)
        for r in monthly[["line", "daytype", "month", "per_day"]].itertuples()
        if isinstance(r.line, str)}

    # ------------------------------------------------- write
    os.makedirs(os.path.join(PROJECT, "data", "processed"), exist_ok=True)
    jout = os.path.join(PROJECT, "data", "processed", f"planning_audit_{src}.json")
    with open(jout, "w") as f:
        json.dump(out, f, indent=1, default=str)

    L = [f"PLANNING-FILE AUDIT — src={src} ({out['date_min']}..{out['date_max']}, "
         f"{out['dates']} dates, {out['rows']:,} stop-rows, {out['trips']:,} trips)", ""]
    L.append("=== 1. PATTERN CENSUS (bits over " + " ".join(BMT_NODES) + ") ===")
    for k in sorted(pat):
        tot = sum(pat[k].values())
        top = sorted(pat[k].items(), key=lambda kv: -kv[1])[:3]
        L.append(f"  {k}: n={tot}  " + "  ".join(f"{p} x{c}" for p, c in top))
    L.append("")
    L.append("=== 2. NODE STATS (calls/day; headway = median dep gap; dwell where arr known) ===")
    for k in sorted(nodes_stats):
        v = nodes_stats[k]
        L.append(f"  {k}: {v['calls_per_day']}/day (tot {v['calls_total']}/{v['n_days']}d)  "
                 f"hw_med={v['headway_med_min']} hw_p90={v['headway_p90_min']}  "
                 f"dwell_med={v['dwell_med_s']}s (n={v['n_dwell_obs']})")
    L.append("")
    L.append("=== 3. SEGMENT RUNNING TIMES dep->dep (min) ===")
    for k in sorted(runs):
        v = runs[k]
        L.append(f"  {k}: n={v['n']} med={v['med_min']} mean={v['mean_min']} "
                 f"[{v['p25_min']}..{v['p75_min']}]")
    L.append("")
    L.append("=== rep days (max-call) ===  " +
             "  ".join(f"{k}={v}" for k, v in sorted(rep_days.items())))
    L.append("=== monthly 8st calls/day ===  " +
             "  ".join(f"{k}={v}" for k, v in sorted(out["monthly_8st_per_day"].items())))
    txt = "\n".join(L)
    tout = os.path.join(PROJECT, "data", "processed", f"planning_audit_{src}.txt")
    with open(tout, "w") as f:
        f.write(txt + "\n")
    print(f"[audit{src}] wrote {tout} + json")


if __name__ == "__main__":
    main()
