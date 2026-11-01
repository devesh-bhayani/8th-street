#!/usr/bin/env python
"""
Session 21 — measure the zero-arrival dwell fallbacks (the live problem).

corridor v2 synthesizes missing arrivals as karr = dep - dwell_synth, with
hierarchy  per-(line,stop,dir) [n>=30] -> per-(line,node,dir) [n>=30]
            -> per-(line,dir) [n>=30] -> Wolk 50 s.

But the planning files measure arrivals ONLY at MTA timepoints (8st/14st/
49st = 0.000%; Canal R23 = 26.8%; the terminal R45 = 50.2%), so the node and
line fallback levels are averages over BUSY stations. The 3-day slice smoke
show the consequence: the dep->dep anchor 14st->8st = 90 s minus a ~90 s
Canal-centric per-line median = 0.0/0.5 min legs (vs the 1.5-min anchor).

This script measures, on the FULL deduped files, what each fallback level
actually is, plus the dep->dep anchors the synthesis should reproduce:

  A  per-(line,dir) dwell medians + n          <- the level that fires at 8st
  B  per-(line,node,dir) medians + n           <- which nodes fire (n>=30)?
  C  per-(line,stop,dir) for the stops of
     interest (32 node stops + R15/Q01/B08/R45
     + each file's top measured stops)
  D  dep->dep anchors on the rep days (14st->8st, 8st->prince, ...)
  E  per-date trip counts per line, monthly
     (the F/L/7/N/R v1-cross-check mismatch investigation)
  F  measured-arr share per line (timepoint census)

Outputs: data/processed/dwell_measure.json + printed summary tables.
"""
from __future__ import annotations

import gc
import json
import os
import sys

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT, "src"))
from simulation import corridor as corr  # noqa: E402

SCHED_2025 = os.path.join(PROJECT, "data", "raw", "sched_2025_full_dedup.csv")
SCHED_2026 = os.path.join(PROJECT, "data", "raw", "sched_2026_full_dedup.csv")
OUT = os.path.join(PROJECT, "data", "processed", "dwell_measure.json")

NODE_STOPS = {s for v in corr.NODE_BASE_STOPS.values() for s in v}
STOP2NODE = {s: k for k, v in corr.NODE_BASE_STOPS.items() for s in v}
EXTRA_STOPS = ["R15", "Q01", "B08", "R45"]  # 49st + limited platform + notables

# dep->dep anchor pairs (ordered; node names, plus the 49st stop id)
PAIRS_BMT = [("14st", "8st"), ("8st", "prince"), ("14st", "canal"),
             ("23st", "14st"), ("34st", "23st"), ("28st", "23st"),
             ("prince", "canal"), ("canal", "hall"),
             ("R15", "34st"), ("R15", "23st"), ("R15", "14st")]
PAIRS_NONBMT = [("14st", "w4"), ("14st", "8st"), ("23st", "14st"),
                ("34st", "23st"), ("14st", "canal")]


def _pct(x):
    return round(float(x), 1) if x is not None else None


def _stats(vals: np.ndarray) -> dict:
    if not len(vals):
        return {}
    return {"n": int(len(vals)),
            "med_s": _pct(np.median(vals) * 60),
            "p10_s": _pct(np.quantile(vals, 0.10) * 60),
            "p90_s": _pct(np.quantile(vals, 0.90) * 60)}


def _group_by(arr_keys, vals):
    """Group values by (multi)key without pandas groupby.agg lambda traps."""
    out = {}
    for k, v in zip(arr_keys, vals):
        out.setdefault(k, []).append(v)
    return out


def measure_file(path, lines, year, pairs):
    print(f"\n{'=' * 70}\nMEASURING {os.path.basename(path)} ({year}) "
          f"lines={lines}\n{'=' * 70}", flush=True)
    df = corr.Corridor._parse_planning_file(path, lines, year, verbose=True)
    df = corr.Corridor._split_trips(df, verbose=True)

    res = {"file": os.path.basename(path), "year": year,
           "rows": int(len(df)),
           "arr_share": _pct(df["arr_min"].notna().mean() * 100),
           "dep_share": _pct(df["dep_min"].notna().mean() * 100)}

    # ---- measured dwells (dep - arr at the same row), sanity 0..1800 s
    dw = df.dropna(subset=["arr_min", "dep_min"]).copy()
    dmin = (dw["dep_min"] - dw["arr_min"]).to_numpy()
    ok = (dmin > 0) & (dmin < 30)
    dw = dw[ok].copy()
    dw["ds"] = dmin[ok]
    line = dw["line"].to_numpy()
    dir_ = dw["dir"].to_numpy()
    stop = dw["stop"].to_numpy()
    node = np.array([STOP2NODE.get(s) for s in stop], dtype=object)
    ds = dw["ds"].to_numpy()

    # F: per-line measured-arr share (timepoint census)
    res["arr_share_by_line"] = {
        ln: _pct(df.loc[df["line"] == ln, "arr_min"].notna().mean() * 100)
        for ln in sorted(set(line))}

    # A: per-(line,dir)
    A = {}
    for (ln, dr), v in _group_by(list(zip(line, dir_)), ds).items():
        A[f"{ln}|dir{int(dr)}"] = _stats(np.asarray(v))
    res["A_line_dir"] = A

    # B: per-(line,node,dir)
    m = np.array([x is not None for x in node])
    B = {}
    for (ln, nd, dr), v in _group_by(
            list(zip(line[m], node[m], dir_[m])), ds[m]).items():
        B[f"{ln}|{nd}|dir{int(dr)}"] = _stats(np.asarray(v))
    res["B_line_node_dir"] = B

    # C: per-(line,stop,dir) for stops of interest + top measured stops
    top = (pd.Series(stop).value_counts().head(12).index.tolist())
    interesting = set(NODE_STOPS) | set(EXTRA_STOPS) | set(top)
    mm = np.isin(stop, sorted(interesting))
    C = {}
    for (ln, st, dr), v in _group_by(
            list(zip(line[mm], stop[mm], dir_[mm])), ds[mm]).items():
        C[f"{ln}|{st}|dir{int(dr)}"] = _stats(np.asarray(v))
    res["C_line_stop_dir"] = C
    res["C_top_measured_stops"] = top

    # D: dep->dep anchors on the rep days (per-trip first occurrences)
    rep = set(corr.REP_DAYS[year])
    sub = df[df["sdate10"].isin(rep)].copy()
    anchors = {}
    node_stop = {s for v in corr.NODE_BASE_STOPS.values() for s in v}
    need = set()
    for a, b in pairs:
        for x in (a, b):
            need |= set(corr.NODE_BASE_STOPS[x]) if x in corr.NODE_BASE_STOPS \
                else {x}
    for tid, sg in sub.groupby("trip_id", sort=False):
        sg = sg.sort_values("stop_order", kind="mergesort")
        first_dep, first_seq = {}, {}
        for s, dpm, so in zip(sg["stop"], sg["dep_min"], sg["stop_order"]):
            if s in need and np.isfinite(dpm) and s not in first_dep:
                first_dep[s], first_seq[s] = dpm, so
        ln = str(sg["line"].iloc[0])
        dr = int(sg["dir"].iloc[0])
        for a, b in pairs:
            for sa in (corr.NODE_BASE_STOPS[a] if a in corr.NODE_BASE_STOPS
                       else [a]):
                for sb in (corr.NODE_BASE_STOPS[b] if b in corr.NODE_BASE_STOPS
                           else [b]):
                    if sa in first_dep and sb in first_dep \
                            and first_seq[sa] < first_seq[sb]:
                        v = first_dep[sb] - first_dep[sa]
                        if 0 < v < 60:
                            anchors.setdefault(
                                f"{ln}|{a}->{b}|dir{dr}", []).append(v)
    D = {k: _stats(np.asarray(v)) for k, v in anchors.items()}
    res["D_dep_dep_repdays"] = D

    # E: per-date trip counts per line (total + node-calling)
    tr = df.groupby(["sdate10", "line"])["trip_id"].nunique()
    dn = df[df["stop"].isin(node_stop)]
    trn = dn.groupby(["sdate10", "line"])["trip_id"].nunique()
    e = tr.rename("trips").to_frame()
    e["node_trips"] = trn
    e["wd"] = pd.to_datetime(e.index.get_level_values(0)).dayofweek < 5
    e["month"] = e.index.get_level_values(0).str[:7]
    mon = (e.groupby(["line", "month", "wd"])
           .agg(med=("trips", "median"), mn=("trips", "min"),
                mx=("trips", "max"),
                med_node=("node_trips", "median")))
    res["E_monthly_trips"] = {
        f"{ln}|{mo}|{'wd' if bool(wd) else 'we'}": {
            "med": float(row["med"]), "min": int(row["mn"]),
            "max": int(row["mx"]), "med_node": float(row["med_node"])}
        for (ln, mo, wd), row in mon.iterrows()}
    # rep-day counts (tie back to the v1 cross-check table)
    repcounts = e[e.index.get_level_values(0).isin(rep)]
    res["E_repday_trips"] = {
        f"{ln}|{sd}|{'wd' if bool(row['wd']) else 'we'}": {
            "trips": int(row["trips"]),
            "node_trips": int(row["node_trips"])
            if pd.notna(row["node_trips"]) else 0}
        for (sd, ln), row in repcounts.iterrows()}

    res["populated_lines"] = sorted(df["line"].unique().tolist())
    del df, dw, sub, tr, trn, e, mon, repcounts
    gc.collect()
    return res


def main():
    out = {}
    out["2025_bmt"] = measure_file(
        SCHED_2025, corr.BMT_LINES, "2025", PAIRS_BMT)
    # ---- print the decision-relevant numbers (2025 BMT file)
    r = out["2025_bmt"]
    print("\n--- A: per-(line,dir) dwell (the level that fires at 8st) ---")
    for k, v in r["A_line_dir"].items():
        print(f"  {k:14s} n={v['n']:8d} med={v['med_s']:6.1f}s "
              f"p10={v['p10_s']} p90={v['p90_s']}")
    print("\n--- B: per-(line,node,dir) [fires only where n>=30] ---")
    for k, v in sorted(r["B_line_node_dir"].items()):
        flag = "" if v["n"] >= corr.DWELL_MIN_N else "   (n<30: unused)"
        print(f"  {k:22s} n={v['n']:8d} med={v['med_s']:6.1f}s {flag}")
    print("\n--- C: key stops (dir0; N and R) ---")
    for st in ("R21", "R20", "R15", "R22", "R23", "Q01", "R19", "R17",
               "R18", "R24", "R27", "R16"):
        row = "  C " + st + ": "
        for ln in ("N", "R"):
            v = r["C_line_stop_dir"].get(f"{ln}|{st}|dir0")
            row += f"{ln} n={v['n'] if v else 0:7d} med={v['med_s'] if v else float('nan'):6.1f}s   "
        print(row)
    print("\n--- D: dep->dep anchors (rep days, minutes) ---")
    for k, v in sorted(r["D_dep_dep_repdays"].items()):
        print(f"  {k:22s} n={v['n']:7d} med={v['med_s'] / 60:5.2f} min "
              f"p10={v['p10_s'] / 60:5.2f} p90={v['p90_s'] / 60:5.2f}")
    with_days = {k: v for k, v in r["E_monthly_trips"].items() if "wd" in k}
    print("\n--- E: monthly median trips (wd) ---")
    for k, v in sorted(with_days.items()):
        print(f"  {k:24s} med={v['med']:7.1f} node_med={v['med_node']:7.1f} "
              f"min={v['min']} max={v['max']}")

    out["2026_nonbmt"] = measure_file(
        SCHED_2026, corr.NONBMT_LINES, "2026", PAIRS_NONBMT)
    r = out["2026_nonbmt"]
    print("\n--- A (2026): per-(line,dir) dwell ---")
    for k, v in r["A_line_dir"].items():
        print(f"  {k:14s} n={v['n']:8d} med={v['med_s']:6.1f}s")
    print("\n--- B (2026): per-(line,node,dir) ---")
    for k, v in sorted(r["B_line_node_dir"].items()):
        flag = "" if v["n"] >= corr.DWELL_MIN_N else "   (n<30: unused)"
        print(f"  {k:22s} n={v['n']:8d} med={v['med_s']:6.1f}s {flag}")
    print("\n--- E (2026): monthly median trips (wd) ---")
    for k, v in sorted(r["E_monthly_trips"].items()):
        print(f"  {k:24s} med={v['med']:7.1f} node_med={v['med_node']:7.1f} "
              f"min={v['min']} max={v['max']}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
