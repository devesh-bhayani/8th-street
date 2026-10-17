#!/usr/bin/env python
"""Before/after (May 17, 2026) of SCHEDULED service at 8 St-NYU & friends.

Uses the extracted g8es-h7gb rows:
  data/processed/sched_N_2026.csv        every stop of every N trip
  data/processed/sched_targets_2026.csv  every stop of any train at the 3
                                         target stations (R21, R20, A32,
                                         D20, 635, L03)
File spans 01/01/2026 .. 07/16/2026 (sorted by date), so PRE = service
date <= 2026-05-16 and POST = >= 2026-05-17.

Questions answered:
  1. Did the N's 8 St-NYU calling pattern actually change on May 17?
     (share of trips calling R21, by day-type x hour-bucket)
  2. Where do N trips start/end pre vs post? (termini distribution)
  3. N service count per day, pre vs post.
  4. Scheduled dwell at R21 (8 St-NYU) for the trips that call it.
  5. Same calling-pattern pre/post for R, W, Q at 8 St-NYU (sanity: the
     locals that DO stop).

Report -> data/processed/schedule_pre_post_report.txt
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CUTOFF = "2026-05-17"  # MTA Broadway Line reconfiguration date

TARGET_STATIONS = {
    "R21": "8 St-NYU",
    "R20": "14 St-Union Sq (BMT)",
    "A32": "W 4 St (A,C,E side)",
    "D20": "W 4 St (B,D,F,M side)",
    "635": "14 St-Union Sq (IND)",
    "L03": "14 St-Union Sq (L)",
}

DAY_HOURS = {
    "AM-PEAK (07-10)": lambda h: 7 <= h < 10,
    "MID (10-16)": lambda h: 10 <= h < 16,
    "PM-PEAK (16-22)": lambda h: 16 <= h < 22,
    "NIGHT (22-06)": lambda h: h >= 22 or h < 6,
}


def hour_bucket(h: int) -> str:
    for name, f in DAY_HOURS.items():
        if f(h):
            return name
    return "?"


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["Service Date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y")
    df["Departure Time"] = pd.to_datetime(df["Departure Time"], format="%m/%d/%Y %I:%M:%S %p")
    df["Arrival Time"] = pd.to_datetime(df["Arrival Time"], format="%m/%d/%Y %I:%M:%S %p")
    df["phase"] = df["Service Date"].dt.strftime("%Y-%m-%d").apply(
        lambda d: "post" if d >= CUTOFF else "pre")
    df["depart_hour"] = df["Departure Time"].dt.hour
    df["dow"] = df["Service Date"].dt.dayofweek  # 0=Mon
    df["daytype"] = df["dow"].map(lambda d: "weekend" if d >= 5 else "weekday")
    return df


def trip_keys(df: pd.DataFrame) -> pd.DataFrame:
    """One row per scheduled trip: termini + the R21 question."""
    t = df.groupby(["phase", "daytype", "Service Date", "Path ID", "Direction"],
                   as_index=False).agg(
        origin=("Origin GTFS Stop ID", "first"),
        dest=("Destination GTFS Stop ID", "first"),
        start_dep=("Departure Time", "min"),
        calls_R21=("GTFS Stop ID", lambda s: int((s == "R21").any())),
        calls_R20=("GTFS Stop ID", lambda s: int((s == "R20").any())),
        n_stops=("GTFS Stop ID", "count"),
    )
    return t


def main() -> None:
    n = load(PROC / "sched_N_2026.csv")
    tg = load(PROC / "sched_targets_2026.csv")

    lines = {}
    for ln in ("N", "R", "W", "Q"):
        sub = tg[tg["Trip Line"] == ln]
        if len(sub):
            lines[ln] = trip_keys(sub)

    # N full-trip file for dwell + termini + terminology checks
    n_trips = trip_keys(n)
    dwell = n[(n["GTFS Stop ID"] == "R21") & n["Arrival Time"].notna() & n["Departure Time"].notna()]
    dwell = dwell.assign(dwell_s=(dwell["Departure Time"] - dwell["Arrival Time"]).dt.total_seconds())

    out: list[str] = []
    p = out.append
    p("=" * 78)
    p("SCHEDULED SERVICE PRE vs POST the May 17, 2026 Broadway Line change")
    p(f"(g8es-h7gb rows; pre = service date <= {CUTOFF[:-3]}, post = >= {CUTOFF})")
    p("=" * 78)
    p(f"\nN file rows: {len(n):,}   | date span: {n['Service Date'].min():%m/%d/%Y} .. {n['Service Date'].max():%m/%d/%Y}")
    for ph in ("pre", "post"):
        d = n[n["phase"] == ph]
        days = d["Service Date"].nunique()
        trips = d[["Service Date", "Path ID", "Direction"]].drop_duplicates().shape[0]
        p(f"  {ph:4s}: {days} service days, {trips:,} trip legs, {trips/days:,.1f} trips/day")

    # ---- 1. N calling pattern at 8 St-NYU (R21), by daytype x hour bucket
    p("\n--- N: share of trips CALLING 8 St-NYU (R21), by day-type x hour of "
      "14 St departure ---")
    n_r21 = n_trips[n_trips["calls_R21"] == 1]
    # hour of the R21 call itself (not 14 St) for the pattern buckets
    r21_hour = (n[n["GTFS Stop ID"] == "R21"]
                .groupby(["phase", "daytype", "Service Date", "Path ID", "Direction"])
                .apply(lambda g: int(g["Departure Time"].min().hour), include_groups=False)
                .rename("r21_hour"))
    base = n_trips.merge(r21_hour,
                         on=["phase", "daytype", "Service Date", "Path ID", "Direction"],
                         how="left")
    base["bucket"] = base["r21_hour"].map(lambda h: hour_bucket(int(h)) if pd.notna(h) else "no-R21-call")
    pivot = (base.groupby(["phase", "daytype", "bucket"])
              .agg(trips=("Path ID", "count"),
                   calling=("calls_R21", "sum"))
              .assign(share=lambda d: (d["calling"] / d["trips"]).round(3)))
    for ph in ("pre", "post"):
        p(f"\n  {ph.upper()}:")
        sub = pivot.loc[ph]
        for (dt, bk), row in sub.iterrows():
            p(f"    {dt:8s} {bk:15s} {int(row['trips']):6d} trips  "
              f"{int(row['calling']):6d} call R21  ({row['share']:.0%})")

    # ---- 2. N termini
    p("\n--- N: termini (origin -> destination stop), top 8 per phase ---")
    stops = pd.read_csv(ROOT / "data" / "raw" / "gtfs_subway" / "stops.txt",
                        header=None, names=["stop_id", "stop_name", "lat", "lon", "platform", "parent"])
    name = stops.drop_duplicates("stop_id").set_index("stop_id")["stop_name"]
    for ph in ("pre", "post"):
        d = n_trips[n_trips["phase"] == ph]
        pairs = (d.groupby(["origin", "dest"]).size().sort_values(ascending=False)
                 .head(8))
        p(f"  {ph.upper()} (share of trip legs):")
        tot = len(d)
        for (o, dst), c in pairs.items():
            p(f"    {str(name.get(o, o))[:26]:26s} -> {str(name.get(dst, dst))[:26]:26s}  "
              f"{c:5d} ({c/tot:4.0%})")

    # ---- 3. scheduled dwell at R21
    p("\n--- N: scheduled dwell at 8 St-NYU (departure - arrival), trips that call ---")
    for ph in ("pre", "post"):
        d = dwell[dwell["phase"] == ph]
        if len(d):
            p(f"  {ph:4s}: n={len(d):6d} calls  median={d['dwell_s'].median():5.1f}s  "
              f"mean={d['dwell_s'].mean():5.1f}s  p10={d['dwell_s'].quantile(.1):5.1f}s  "
              f"p90={d['dwell_s'].quantile(.9):5.1f}s")
        else:
            p(f"  {ph:4s}: no calls with both arrival+departure")

    # ---- 4. R/W/Q calling at R21 (the locals)
    p("\n--- R / W / Q: share of trips calling 8 St-NYU (R21), by day-type ---")
    for ln, t in lines.items():
        if ln == "N":
            continue
        tot = t.groupby("phase")["Path ID"].count()
        cal = t.groupby("phase")["calls_R21"].sum()
        p(f"  {ln}: " + "   ".join(
            f"{ph} {int(cal.get(ph,0))}/{int(tot.get(ph,0))} "
            f"({cal.get(ph,0)/max(tot.get(ph,1),1):.0%})" for ph in ("pre", "post")))

    # R/W/Q hour pattern at R21
    for ln, t in lines.items():
        if ln == "N" or ln == "Q":
            continue
        r21 = tg[(tg["Trip Line"] == ln) & (tg["GTFS Stop ID"] == "R21")]
        hr = r21.groupby(["phase", "r21_hour_unused" if False else "depart_hour"]).size().unstack(0)
        if hr.shape[1] < 2:
            continue
        share = hr["post"] / hr.sum(axis=1)
        pre_share = hr["pre"] / hr["pre"].sum()
        top = share.idxmax()
        p(f"  {ln}: post-change calls cluster {int(top):02d}h  "
          f"(post {share.max():.1%} of its calls; pre {pre_share.get(top, 0):.1%})")

    rpt = PROC / "schedule_pre_post_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[report written to {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
