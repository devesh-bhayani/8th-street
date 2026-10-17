#!/usr/bin/env python
"""Full stop-pattern pre/post May 17 for the N: Queens + Manhattan segments.

IMPORTANT DATA NOTE: g8es-h7gb lists every scheduled stop TWICE (identical
duplicate rows) — the file must be de-duplicated first. Path ID
(e.g. "N..S34R") is a route/path TEMPLATE, not a trip id. True trip
identity = (Service Date, Train ID, Direction) + trip start at Stop Order 1.

Tests for southbound N trips (Astoria -> Coney Island):
  QUEENS:    stops before 34 St-Herald Sq (R17)
  MANHATTAN: calls at 28 St (R18), 23 St (R19), 14 St (R20),
             8 St-NYU (R21), Prince St (R22)  [express window 34->Canal]

Input:  data/processed/sched_N_2026.csv
Output: data/processed/n_pattern_segments_report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CUTOFF = "2026-05-17"

BMT_BROADWAY = {
    "R16": "Times Sq-42 St", "R17": "34 St-Herald Sq", "R18": "28 St",
    "R19": "23 St", "R20": "14 St-Union Sq", "R21": "8 St-NYU",
    "R22": "Prince St", "R23": "Canal St",
}


def hour_bucket(h: int) -> str:
    if pd.isna(h):
        return "no-14st"
    h = int(h)
    if h >= 22 or h < 6:
        return "night(22-06)"
    if 7 <= h < 10:
        return "am(07-10)"
    if 16 <= h < 22:
        return "pm(16-22)"
    return "day(other)"


def build_trips(df: pd.DataFrame) -> pd.DataFrame:
    g = df.drop_duplicates().copy()
    g = g[g["Direction"] == "S"]
    g = g.sort_values(["Service Date", "Train ID", "Departure Time"])
    g["trip_idx"] = g.groupby(["Service Date", "Train ID", "Direction"])["Stop Order"].transform(
        lambda s: (s == 1).cumsum())
    g["key"] = (g["Service Date"].dt.strftime("%Y-%m-%d") + "|" + g["Train ID"]
                + "|S|" + g["trip_idx"].astype(str))

    trip = g.groupby("key").agg(
        service_date=("Service Date", "first"),
        phase=("phase", "first"),
        daytype=("daytype", "first"),
        first_dep=("Departure Time", "min"),
        n_stops=("GTFS Stop ID", "nunique"),
    )
    for sid in BMT_BROADWAY:
        call = g[g["GTFS Stop ID"] == sid].groupby("key").size()
        trip[f"calls_{sid}"] = call.reindex(trip.index).fillna(0).astype(int)

    r17ord = g[g["GTFS Stop ID"] == "R17"].groupby("key")["Stop Order"].min()
    pre34 = g["key"].map(r17ord)
    queens = g.assign(_pre34=(g["Stop Order"] < pre34).where(pre34.notna()))
    trip = trip.join(queens.groupby("key")["_pre34"].sum(min_count=1).rename("n_queens"))

    r20 = g[g["GTFS Stop ID"] == "R20"].groupby("key")["Departure Time"].min()
    trip["manh_hour"] = r20.reindex(trip.index).dt.hour
    trip["bucket"] = trip["manh_hour"].map(hour_bucket)
    return trip


def main() -> None:
    df = pd.read_csv(PROC / "sched_N_2026.csv", low_memory=False)
    df["Service Date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y")
    df["Departure Time"] = pd.to_datetime(df["Departure Time"], format="%m/%d/%Y %I:%M:%S %p")
    df["phase"] = (df["Service Date"] >= CUTOFF).map({True: "post", False: "pre"})
    df["dow"] = df["Service Date"].dt.dayofweek
    df["daytype"] = df["dow"].map(lambda d: "weekend" if d >= 5 else "weekday")
    df["Stop Order"] = df["Stop Order"].astype(int)
    n_before = len(df)
    df = df.drop_duplicates()
    print(f"dedup: {n_before:,} -> {len(df):,} rows (duplicated: {n_before-len(df):,})")

    trip = build_trips(df)
    print(f"true S-trips: pre {int((trip['phase']=='pre').sum())}, "
          f"post {int((trip['phase']=='post').sum())}  "
          f"({int((trip['phase']=='pre').sum())}+{int((trip['phase']=='post').sum())} total)")

    out = ["N southbound trips (Astoria -> Coney Island), de-duplicated schedule",
           "true trip identity = date + train + direction + order-1 boundary",
           f"trips: pre {int((trip['phase']=='pre').sum())}, post {int((trip['phase']=='post').sum())}",
           "",
           "BMT Broadway call share, by phase x daytype x hour bucket (14 St departure time):"]
    cols = ["calls_R18", "calls_R19", "calls_R20", "calls_R21", "calls_R22"]
    for ph in ("pre", "post"):
        for dt in ("weekday", "weekend"):
            sub = trip[(trip["phase"] == ph) & (trip["daytype"] == dt)]
            if not len(sub):
                continue
            for bk in ("day(other)", "am(07-10)", "pm(16-22)", "night(22-06)", "no-14st"):
                s = sub[sub["bucket"] == bk]
                if not len(s):
                    continue
                shares = {c.replace("calls_", ""): f"{s[c].mean():.0%}" for c in cols}
                out.append(f"{ph:4s} {dt:8s} {bk:14s} n={len(s):4d}  "
                           + "  ".join(f"{k}:{v}" for k, v in shares.items()))
    out.append("")
    for ph in ("pre", "post"):
        for dt in ("weekday", "weekend"):
            s = trip[(trip["phase"] == ph) & (trip["daytype"] == dt)]
            if len(s):
                out.append(f"stops before 34 St: {ph:4s} {dt:8s} "
                           f"avg {s['n_queens'].mean():5.1f} (median {s['n_queens'].median():.0f}, "
                           f"p90 {s['n_queens'].quantile(.9):.0f}) | total stops "
                           f"median {s['n_stops'].median():.0f} (p10 {s['n_stops'].quantile(.1):.0f}, "
                           f"p90 {s['n_stops'].quantile(.9):.0f})")

    trip.to_csv(PROC / "n_trips_true.csv", index=False)
    rpt = PROC / "n_pattern_segments_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}; trips table -> n_trips_true.csv]")


if __name__ == "__main__":
    sys.exit(main())
