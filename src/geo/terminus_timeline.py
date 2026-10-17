#!/usr/bin/env python
"""Terminus + pattern TIMELINE for the Broadway-line N/Q/R/W + D, Jan 1 - Jul 16 2026.

Purpose: pin down exactly what changed on May 17 (or anywhere else) and
test whether the g8es-h7gb file was regenerated/backfilled in October.

Inputs (already extracted with Python csv):
  data/processed/sched_N_2026.csv       (every stop of every N trip)
  data/processed/sched_targets_2026.csv (every stop of any trip at R21/R20/
                                          A32/D20/635/L03; every N/Q/R/W/D
                                          trip calls >=1 of these, so each
                                          trip leg appears with its
                                          Origin/Destination GTFS Stop IDs)

Outputs:
  data/processed/terminus_timeline_report.txt
  data/processed/terminus_by_week.csv     (line x phase x week -> termini)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CUTOFF = pd.Timestamp("2026-05-17")

DT = "%m/%d/%Y"
DTT = "%m/%d/%Y %I:%M:%S %p"

stops = pd.read_csv(ROOT / "data" / "raw" / "gtfs_subway" / "stops.txt",
                    header=None,
                    names=["stop_id", "stop_name", "lat", "lon", "platform", "parent"])
STOP_NAME = stops.drop_duplicates("stop_id").set_index("stop_id")["stop_name"].to_dict()


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False)
    df["Service Date"] = pd.to_datetime(df["Service Date"], format=DT)
    df["Departure Time"] = pd.to_datetime(df["Departure Time"], format=DTT)
    df["Arrival Time"] = pd.to_datetime(df["Arrival Time"], format=DTT)
    df["phase"] = (df["Service Date"] >= CUTOFF).map({True: "post", False: "pre"})
    return df


def trips_from(df: pd.DataFrame) -> pd.DataFrame:
    t = (df.groupby(["phase", "Service Date", "Path ID", "Direction"], as_index=False)
         .agg(origin=("Origin GTFS Stop ID", "first"),
              dest=("Destination GTFS Stop ID", "first"),
              sched_file=("Schedule File Number", "first"),
              supp=("Supplement Schedule Number", "first"),
              first_dep=("Departure Time", "min"),
              stops_visited=("GTFS Stop ID", "nunique")))
    t["origin_name"] = t["origin"].map(STOP_NAME)
    t["dest_name"] = t["dest"].map(STOP_NAME)
    return t


def top_pairs(t: pd.DataFrame, ph: str, k: int = 8) -> str:
    d = t[t["phase"] == ph]
    if not len(d):
        return "    (no trips)"
    tot = len(d)
    lines = []
    for (o, dst), c in d.groupby(["origin_name", "dest_name"]).size().sort_values(ascending=False).head(k).items():
        lines.append(f"    {str(o)[:28]:28s} -> {str(dst)[:28]:28s} {c:5d} ({c/tot:4.0%})")
    return "\n".join(lines)


def main() -> None:
    n = load(PROC / "sched_N_2026.csv")
    tg = load(PROC / "sched_targets_2026.csv")

    n_trips = trips_from(n)
    # Q/R/W/D trip legs from the targets file (every trip visits a target stop)
    other_trips = {}
    for ln in ("Q", "R", "W", "D"):
        sub = tg[tg["Trip Line"] == ln]
        if len(sub):
            other_trips[ln] = trips_from(sub)

    out: list[str] = []
    p = out.append
    p("=" * 80)
    p("TERMINUS + PATTERN TIMELINE  (g8es-h7gb, service dates 01/01 - 07/16/2026)")
    p("=" * 80)

    # ---- arrival-time availability (dwell feasibility)
    arr_filled = n["Arrival Time"].notna().sum()
    dep_filled = n["Departure Time"].notna().sum()
    p(f"\nN rows: {len(n):,}  | non-null Arrival: {arr_filled:,}  | non-null Departure: {dep_filled:,}")

    # ---- Schedule File Number (backfill test)
    p("\n--- Schedule File Number versions, N rows, by 2-week window ---")
    d = n.copy()
    d["week"] = d["Service Date"].dt.isocalendar().week
    vc = d.groupby(["phase", "week"])["Schedule File Number"].value_counts()
    for (ph, wk, sv), c in vc.items():
        p(f"  {ph} week {wk}: {sv} x{c}")

    # ---- per-line termini pre/post
    p("\n--- Top terminus pairs, PRE (Jan 1 - May 16) ---")
    p(f"N: {len(n_trips[n_trips['phase']=='pre']):,} trip legs")
    p(top_pairs(n_trips, "pre"))
    for ln, t in other_trips.items():
        p(f"{ln}: {len(t[t['phase']=='pre']):,} trip legs")
        p(top_pairs(t, "pre"))
    p("\n--- Top terminus pairs, POST (May 17 - Jul 16) ---")
    p(f"N: {len(n_trips[n_trips['phase']=='post']):,} trip legs")
    p(top_pairs(n_trips, "post"))
    for ln, t in other_trips.items():
        p(f"{ln}: {len(t[t['phase']=='post']):,} trip legs")
        p(top_pairs(t, "post"))

    # ---- switch dates: first/last date each terminus-pair appears, per line
    def switch_table(t: pd.DataFrame, ln: str) -> None:
        p(f"\n--- {ln}: first + last service date for each terminus pair ---")
        g = t.groupby(["origin_name", "dest_name", "Direction"], as_index=False)["Service Date"].agg(
            first="min", last="max", n_days="nunique")
        g = g.sort_values("first")
        for _, r in g.iterrows():
            p(f"  {str(r['origin_name'])[:24]:24s} -> {str(r['dest_name'])[:24]:24s} "
              f"{r['Direction']:>3s}  {r['first']:%m/%d} .. {r['last']:%m/%d}  ({r['n_days']} days)")

    for ln, t in {"N": n_trips, **other_trips}.items():
        switch_table(t, ln)

    # ---- weekly termini share for the N (the natural-experiment axis)
    w = n_trips.copy()
    w["iso_week"] = w["Service Date"].dt.isocalendar().week
    cnt = (w.groupby(["iso_week", "phase", "origin_name", "dest_name"])
           .size().rename("legs").reset_index())
    cnt["share"] = (cnt["legs"] / cnt.groupby(["iso_week", "phase"])["legs"].transform("sum")).round(4)
    cnt.to_csv(PROC / "terminus_by_week.csv", index=False)

    # ---- weekly trips/day for the N
    perday = (n_trips.groupby(["phase", "Service Date"]).size()
              .groupby("phase").agg(days="count", total="sum"))
    perday["per_day"] = perday["total"] / perday["days"]
    p("\n--- N trips per day ---")
    for ph, r in perday.iterrows():
        p(f"  {ph}: {r['days']:.0f} days, {r['per_day']:.1f} legs/day avg")

    rpt = PROC / "terminus_timeline_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
