#!/usr/bin/env python
"""2026 W-route configuration forensics on the full 8.4 GB schedule file.

Question: the current (Oct 2026) GTFS shows the W as the 44-stop monster
(86 St -> West End -> 4th/3rd Av -> BMT Broadway all-local -> Times Sq ->
Broadway-7th Av -> Astoria). Session 3 claimed "monster from 2026-01-01",
but the terminus timeline (Jan 1 - Jul 16) shows Astoria-Whitehall/86 St/
Bay Pkwy mixes all year. Pin down WHEN the W's configuration changed, if it
changed at all within the file's span, and confirm 8 St (R21) call counts
by month.

Output: data/processed/w_trips_2026_report.txt + w_trips_2026.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

COLS = ["Service Date", "Train ID", "Line", "Trip Line", "Direction",
        "Stop Order", "GTFS Stop ID", "Departure Time", "Path ID",
        "Origin GTFS Stop ID", "Destination GTFS Stop ID",
        "Schedule File Number", "Supplement Schedule Number"]


def main() -> None:
    df = pd.read_csv(RAW / "mta_schedules_2026.csv", usecols=COLS, low_memory=False)
    print(f"full file rows: {len(df):,}", flush=True)
    df = df[df["Trip Line"] == "W"]
    print(f"W rows: {len(df):,}; Line values: {df['Line'].value_counts().to_dict()}", flush=True)
    df = df.drop_duplicates()
    print(f"W rows after de-dup: {len(df):,}", flush=True)

    df["dep_dt"] = pd.to_datetime(df["Departure Time"], errors="coerce")
    df["date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y", errors="coerce")
    df = df[df["dep_dt"].notna() & df["date"].notna()]
    df["month"] = df["date"].dt.strftime("%Y-%m")
    df = df.sort_values(["date", "Train ID", "Direction", "Stop Order"])
    df["trip_idx"] = df.groupby(["date", "Train ID", "Direction"])["Stop Order"].transform(
        lambda s: (s == 1).cumsum())

    keys = ["date", "Train ID", "Direction", "trip_idx"]
    trips = df.groupby(keys).agg(
        dep=("dep_dt", "min"),
        path_id=("Path ID", "first"),
        origin=("Origin GTFS Stop ID", "first"),
        dest=("Destination GTFS Stop ID", "first"),
        sched_ver=("Schedule File Number", "first"),
        n_stops=("GTFS Stop ID", "nunique"),
    )
    # pandas 3.0: reindex a MultiIndex Series only onto the SAME groupby-produced
    # MultiIndex (a set_index'd twin can carry a different level dtype -> buffer error)
    r21 = df[df["GTFS Stop ID"].astype(str).str.startswith("R21")].groupby(keys).size()
    r20 = df[df["GTFS Stop ID"].astype(str).str.startswith("R20")].groupby(keys).size()
    trips["calls_R21"] = r21.reindex(trips.index).fillna(0).astype(int)
    trips["calls_R20"] = r20.reindex(trips.index).fillna(0).astype(int)
    trips = trips.reset_index()
    trips["month"] = trips["date"].dt.strftime("%Y-%m")
    trips.to_csv(PROC / "w_trips_2026.csv", index=False)

    out = ["2026 W-ROUTE FORENSICS (full schedule file g8es-h7gb, "
           f"{df['date'].min().date()} .. {df['date'].max().date()})",
           f"W stop rows after de-dup: {len(df):,}; W trips: {len(trips):,}",
           f"stop-id samples at R21: {sorted(df[df['GTFS Stop ID'].astype(str).str.startswith('R21')]['GTFS Stop ID'].unique())[:8]}",
           ""]

    out.append("=== W TERMINUS CENSUS BY MONTH (origin -> destination, top 5) ===")
    for m, sub in trips.groupby("month", sort=True):
        top = (sub.groupby(["origin", "dest"]).size().reset_index(name="n")
               .sort_values("n", ascending=False).head(5))
        line = "; ".join(f"{r.origin}->{r.dest} ({r.n:,})" for r in top.itertuples())
        line = line.replace("R01", "Astoria").replace("R27", "Whitehall") \
                   .replace("R15", "49 St").replace("R14", "57 St-7Av").replace("R16", "Times Sq") \
                   .replace("R20", "14 St").replace("R21", "8 St").replace("R18", "28 St") \
                   .replace("R19", "23 St").replace("R23", "Canal St") \
                   .replace("D06", "QBR?").replace("D07", "63 St?")
        out.append(f"  {m} (n={len(sub):,}): {line}")

    out.append("")
    out.append("=== W BY MONTH: R21 (8 St) call share, stop count, sched version ===")
    tab = trips.groupby("month").agg(
        n_trips=("dep", "size"),
        share_r21=("calls_R21", "mean"),
        share_r20=("calls_R20", "mean"),
        med_stops=("n_stops", "median"),
        p90_stops=("n_stops", lambda s: s.quantile(0.9)),
    )
    tab["sched_ver"] = trips.groupby("month")["sched_ver"].agg(
        lambda s: s.value_counts().index[0])
    out.append(tab.round(3).to_string())

    out.append("")
    out.append("=== W PATH-ID CENSUS BY MONTH (top 5) ===")
    for m, sub in trips.groupby("month", sort=True):
        vc = sub["path_id"].value_counts().head(5)
        out.append(f"  {m}: " + "; ".join(f"{k} ({v:,})" for k, v in vc.items()))

    rpt = PROC / "w_trips_2026_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}, {PROC / 'w_trips_2026.csv'}]")


if __name__ == "__main__":
    sys.exit(main())
