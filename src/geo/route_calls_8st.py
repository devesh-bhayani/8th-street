#!/usr/bin/env python
"""Who calls at 8 St-NYU, in the real 2026 schedule, by route x daypart x daytype.

Scans the 8.4 GB g8es-h7gb schedule file once, keeping only rows at the
8 St-NYU stop structures (R21 / R21N / R21S) for the Broadway-line routes
N, Q, R, W. Dedupes the few exact-duplicate stop rows, then:

  1. calls per route x daypart (hour bucket) x daytype
  2. anomaly check: calls per (date, train, direction) — flags any train
     that calls 8 St more than once per direction (turnaround loops)
  3. same for 14 St-Union Sq (635, BMT) as the transfer-station reference

Output: data/processed/route_calls_8st_report.txt + route_calls_8st.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

STOPS_8 = {"R21", "R21N", "R21S"}
STOPS_14 = {"635", "635N", "635S"}
ROUTES = {"N", "Q", "R", "W"}
USECOLS = ["Service Date", "Train ID", "Line", "Trip Line", "Direction",
           "Stop Order", "GTFS Stop ID", "Departure Time"]
CHUNK = 250_000


def main() -> None:
    chunks = []
    path = RAW / "mta_schedules_2026.csv"
    for i, ch in enumerate(pd.read_csv(path, usecols=USECOLS, low_memory=False,
                                       chunksize=CHUNK)):
        keep = ch["GTFS Stop ID"].isin(STOPS_8 | STOPS_14) & ch["Trip Line"].isin(ROUTES)
        sub = ch[keep]
        if len(sub):
            chunks.append(sub)
        if (i + 1) % 40 == 0:
            print(f"chunk {i + 1}: kept {sum(len(c) for c in chunks):,} rows so far",
                  flush=True)
    df = pd.concat(chunks, ignore_index=True)
    n0 = len(df)
    df = df.drop_duplicates()
    print(f"kept {n0:,} rows -> {len(df):,} after de-dup", flush=True)
    df.to_csv(PROC / "route_calls_8st.csv", index=False)

    for station, stops, label in (("8 St-NYU", STOPS_8, "R21"),
                                  ("14 St-Union Sq", STOPS_14, "635")):
        s = df[df["GTFS Stop ID"].isin(stops)].copy()
        if not len(s):
            continue
        s["dep_dt"] = pd.to_datetime(s["Departure Time"], format="%m/%d/%Y %I:%M:%S %p", errors="coerce")
        s["date"] = pd.to_datetime(s["Service Date"], format="%m/%d/%Y",
                                   errors="coerce")
        s["hour"] = s["dep_dt"].dt.hour
        s["daytype"] = s["date"].dt.dayofweek.map(
            lambda d: "weekday" if d < 5 else "weekend")
        s["daypart"] = "no-dep"
        h = s["hour"]
        s.loc[(h >= 22) | (h < 6), "daypart"] = "night(22-06)"
        s.loc[(h >= 7) & (h < 10), "daypart"] = "am(07-10)"
        s.loc[(h >= 16) & (h < 22), "daypart"] = "pm(16-22)"
        s.loc[h.notna() & s["daypart"].eq("no-dep"), "daypart"] = "day(other)"
        s["trip"] = s["date"].dt.strftime("%Y-%m-%d") + "|" + s["Train ID"] + "|" + s["Direction"]
        calls = s.groupby(["Trip Line", "daytype", "daypart"]).size().unstack(fill_value=0)
        for dp in ["am(07-10)", "day(other)", "pm(16-22)", "night(22-06)", "no-dep"]:
            if dp not in calls.columns:
                calls[dp] = 0
        calls = calls[["am(07-10)", "day(other)", "pm(16-22)", "night(22-06)", "no-dep"]]
        calls["TOTAL"] = calls.sum(axis=1)
        dup = s.groupby("trip").size()
        ndays = s["date"].dt.date.nunique()
        out = [f"\n=== {station} ({label}) calls in 2026 schedule (unique rows) ===",
               f"days covered: {ndays}, total calls: {len(s):,}"]
        out.append(calls.to_string())
        out.append(f"calls per trip: max {dup.max()}, "
                   f"trips with >1 call: {(dup > 1).sum()} / {len(dup):,}")
        (PROC / f"route_calls_{label}_table.csv").write_text(calls.to_csv())
        print("\n".join(out), flush=True)


if __name__ == "__main__":
    sys.exit(main())
