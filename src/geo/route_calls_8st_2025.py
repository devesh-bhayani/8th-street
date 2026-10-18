#!/usr/bin/env python
"""Schedule forensics for the BMT Broadway segment (R14..R29) x N/Q/R/W —
the "when did the reconfigurations happen" proof, parameterized by year.

Default input: data/raw/sched_2025_broadway_seg.csv (Socrata `q9nv-uegs`),
so the original 2025 outputs are reproduced. Point --file at
data/raw/sched_2024_broadway_seg.csv (Socrata `ebrw-j62c`) with --year 2024
for the 2024 twin (pins the N/W route-identity transition, if any, to a month).

The file is SEGMENT-SCOPED: a trip appears iff it called at least one of
R14..R29. N and R transits of the segment are complete (their full routes
always cross it); W short-turns that never reach the segment are absent
(they are the weekend West-End-only pattern, which by definition does not
stop 8 St — so their absence is fine for the 8 St question). Queens
(R01..R13, D-prefix) and Brooklyn-below-Jay (R30..) stops are not in the
file, so "stops per trip" counts SEGMENT stops only.

Sections:
  A. CALL CENSUS at 8 St-NYU (R21) + 14 St-Union Sq (R20), by route x daypart
     x daytype — directly comparable across years (route_calls_R21_table).
  B. MONTHLY per-day calls at 8 St by route — the full-year time series that
     pins down WHEN reconfigurations happened (and whether any of them
     touched 8 St).
  C. N TRIP-LEVEL local share: share of N trips calling R21 (and R20, R22)
     by month x daytype x hour bucket — the definitive "was the N express
     at 8 St" table.
  D. ROUTE IDENTITY: monthly census of (path_id, origin, destination) for the
     N and W — when did the N become Astoria->Coney Island? When did the W
     become the 44-stop monster?
  E. Anomalies: dedup ratio, max calls per trip at R21, train-id formats.

Outputs (year-parameterized): data/processed/route_calls_8st_{year}_report.txt,
         data/processed/route_calls_{sid}_{year}_table.csv,
         data/processed/calls_8st_{year}_monthly.csv,
         data/processed/n_trips_{year}.csv, data/processed/w_trips_{year}.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

DATASETS = {
    "2025": "Socrata q9nv-uegs (84.4M rows, updated 2026-02-28, late-2025 changes baked in)",
    "2024": "Socrata ebrw-j62c (84.0M rows, snapshot published 2025-07-22)",
}

NIGHT = set(range(22, 24)) | set(range(0, 6))
STOP_NAMES = {
    "R14": "57 St-7 Av", "R15": "49 St", "R16": "Times Sq-42 St",
    "R17": "34 St-Herald Sq", "R18": "28 St", "R19": "23 St",
    "R20": "14 St-Union Sq", "R21": "8 St-NYU", "R22": "Prince St",
    "R23": "Canal St", "R24": "City Hall", "R25": "Cortlandt St",
    "R26": "Rector St", "R27": "Whitehall St", "R28": "Court St",
    "R29": "Jay St-MetroTech",
}
CORE = ["R16", "R17", "R18", "R19", "R20", "R21", "R22", "R23", "R24"]


def hour_bucket(h: pd.Series) -> pd.Series:
    out = pd.Series("no-dep", index=h.index)
    v = h.astype("Int64")
    out[v.notna() & ((v >= 22) | (v < 6))] = "night(22-06)"
    out[v.notna() & (v >= 7) & (v < 10)] = "am(07-10)"
    out[v.notna() & (v >= 16) & (v < 22)] = "pm(16-22)"
    out[v.notna() & out.eq("no-dep")] = "day(other)"
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", default="sched_2025_broadway_seg.csv",
                    help="raw schedule-segment CSV name under data/raw")
    ap.add_argument("--year", type=int, default=2025,
                    help="calendar year of the file (used in output names)")
    args = ap.parse_args()
    year = args.year

    df = pd.read_csv(RAW / args.file, low_memory=False)
    n0 = len(df)
    df = df.drop_duplicates()
    df["dep_dt"] = pd.to_datetime(df["departure_time"], errors="coerce")
    n_nat = int(df["dep_dt"].isna().sum())
    df = df[df["dep_dt"].notna()]
    df["date"] = pd.to_datetime(df["service_date"])
    df["hour"] = df["dep_dt"].dt.hour
    df["month"] = df["date"].dt.strftime("%Y-%m")
    df["is_wknd"] = df["date"].dt.dayofweek >= 5
    df["daytype"] = np.where(df["is_wknd"], "weekend", "weekday")
    df["daypart"] = hour_bucket(df["hour"])
    df["trip"] = (df["date"].dt.strftime("%Y-%m-%d") + "|" + df["train_id"]
                  + "|" + df["direction"])
    # true trip = order-1 boundary (a train can appear twice in a day)
    df = df.sort_values(["date", "train_id", "direction", "stop_order"])
    df["trip_idx"] = df.groupby(["date", "train_id", "direction"])["stop_order"].transform(
        lambda s: (s == 1).cumsum())
    print(f"rows: {n0:,} -> {len(df):,} after de-dup "
          f"(dup {n0 - len(df):,}); {df['date'].dt.date.nunique()} service days; "
          f"span {df['date'].min().date()} .. {df['date'].max().date()}")

    out: list[str] = [
        f"{year} SCHEDULE FORENSICS — BMT Broadway segment (R14..R29) x N/Q/R/W",
        f"source: {DATASETS.get(str(year), 'Socrata (see jobs/*.json)')};",
        "segment-scoped pull (R14..R29 x N/Q/R/W only),",
        f"{n0:,} rows -> {len(df):,} after de-dup; trip = (date, train_id, direction, order-1).",
        "",
        "=== A. CALL CENSUS at 8 St-NYU (R21) and 14 St-Union Sq (R20) ===",
        f"unique calls by route x daytype x daypart ({year} schedule):",
    ]
    for sid, label in (("R21", "8 St-NYU"), ("R20", "14 St-Union Sq")):
        s = df[df["gtfs_stop_id"] == sid]
        tab = (s.groupby(["trip_line", "daytype", "daypart"]).size().unstack(fill_value=0))
        for dp in ["am(07-10)", "day(other)", "pm(16-22)", "night(22-06)", "no-dep"]:
            if dp not in tab.columns:
                tab[dp] = 0
        tab = tab[["am(07-10)", "day(other)", "pm(16-22)", "night(22-06)", "no-dep"]]
        tab["TOTAL"] = tab.sum(axis=1)
        out.append(f"\n--- {label} ({sid}) ---")
        out.append(tab.to_string())
        tab.to_csv(PROC / f"route_calls_{sid}_{year}_table.csv")

    # --- B. monthly per-day calls at 8 St by route -------------------------
    out += ["", "=== B. MONTHLY calls at 8 St-NYU per service day (both dirs) ===",
            f"   (unique calls / unique service days with calls in that month;"]
    s8 = df[df["gtfs_stop_id"] == "R21"]
    per_day = (s8.groupby(["month", "trip_line"])
               .apply(lambda x: len(x) / x["date"].dt.date.nunique(),
                      include_groups=False).unstack(fill_value=0))
    for col in ("N", "Q", "R", "W"):
        if col not in per_day.columns:
            per_day[col] = 0
    per_day = per_day[["N", "Q", "R", "W"]]
    out.append(per_day.round(1).to_string())
    per_day.to_csv(PROC / f"calls_8st_{year}_monthly.csv")
    out += ["   share of 8 St calls made by the N (calls-based):"]
    tot = per_day.sum(axis=1)
    share = (per_day["N"] / tot).round(3)
    out.append(share.to_string())

    # --- C. N trip-level local share ----------------------------------------
    out += ["", "=== C. N TRIPS: share of trips calling 8 St (R21), by ==="]
    out.append("   month x daytype x hour bucket (14 St dep hour if it stops there, else first")
    out.append("   segment stop; 0% = express)")
    g = df[(df["trip_line"] == "N")].copy()
    keys = ["date", "train_id", "direction", "trip_idx"]
    trips = g.groupby(keys).agg(
        service_date=("date", "first"),
        path_id=("path_id", "first"),
        origin=("origin_gtfs_stop_id", "first"),
        dest=("destination_gtfs_stop_id", "first"),
        first_dep=("dep_dt", "min"),
        n_segment_stops=("gtfs_stop_id", "nunique"),
    )
    for sid in CORE:
        trips[f"calls_{sid}"] = g[g["gtfs_stop_id"] == sid].groupby(keys).size()
    call_cols = [f"calls_{s}" for s in CORE]
    trips[call_cols] = trips[call_cols].fillna(0).astype(int)
    r20 = g[g["gtfs_stop_id"] == "R20"].groupby(keys)["dep_dt"].min()
    trips["manh_dep"] = r20.reindex(trips.index)
    trips = trips.reset_index()
    trips["month"] = trips["service_date"].dt.strftime("%Y-%m")
    trips["hour"] = trips["manh_dep"].dt.hour.where(
        trips["manh_dep"].notna(), trips["first_dep"].dt.hour)
    trips["daytype"] = np.where(trips["service_date"].dt.dayofweek >= 5, "weekend", "weekday")
    trips["bucket"] = trips["hour"].map(
        lambda h: "night(22-06)" if (pd.isna(h) or h >= 22 or h < 6)
        else "am(07-10)" if (7 <= h < 10)
        else "pm(16-22)" if (16 <= h < 22)
        else ("day(other)" if not pd.isna(h) else "no-dep"))
    trips.to_csv(PROC / f"n_trips_{year}.csv", index=False)
    out.append(f"   N trips in file: {len(trips):,} "
               f"({int((trips['direction'] == 'S').sum()):,} S-bound, "
               f"{int((trips['direction'] == 'N').sum()):,} N-bound)")
    for dt in ("weekday", "weekend"):
        out.append(f"\n   {dt.upper()} (share of N trips calling R21, by bucket):")
        for bk in ("am(07-10)", "day(other)", "pm(16-22)", "night(22-06)", "no-dep"):
            s = trips[(trips["daytype"] == dt) & (trips["bucket"] == bk)]
            if not len(s):
                continue
            out.append(f"     {bk:14s} n={len(s):6,d}  "
                       f"R21 {s['calls_R21'].mean():5.1%}   "
                       f"R20 {s['calls_R20'].mean():5.1%}   "
                       f"R22 {s['calls_R22'].mean():5.1%}   "
                       f"R16 {s['calls_R16'].mean():5.1%}")
    out.append("\n   N R21-call share by month (ALL daytypes, all hours):")
    mshare = (trips.groupby(["month", "direction"])["calls_R21"].mean().unstack(fill_value=0))
    for c in ("S", "N"):
        if c not in mshare.columns:
            mshare[c] = 0
    out.append(mshare.round(3).to_string())

    # --- D. route identity --------------------------------------------------
    for route, label in (("N", "N"), ("W", "W")):
        t = df[df["trip_line"] == route].groupby(
            ["date", "train_id", "direction", "trip_idx"], as_index=False).agg(
            service_date=("date", "first"), path_id=("path_id", "first"),
            origin=("origin_gtfs_stop_id", "first"), dest=("destination_gtfs_stop_id", "first"))
        t["month"] = t["service_date"].dt.strftime("%Y-%m")
        t[f"{label.lower()}_trip_count"] = 1
        top = (t.groupby(["month", "path_id", "origin", "dest"]).size()
               .reset_index(name="trips").sort_values("trips", ascending=False))
        out += ["", f"=== D. {label} ROUTE IDENTITY (monthly; top 6 of "
                    f"{t.groupby('month').size().sum():,} trips) ==="]
        for m, sub in top.groupby("month", sort=True):
            s6 = sub.head(6)
            line = ";  ".join(
                f"{r.path_id} {r.origin}->{r.dest} ({r.trips:,})" for r in s6.itertuples())
            out.append(f"   {m}: {line[:200]}")
        if route == "W":
            t.to_csv(PROC / f"w_trips_{year}.csv", index=False)

    # --- E. anomalies --------------------------------------------------------
    dup = s8.groupby("trip").size()
    out += ["", "=== E. ANOMALIES ===",
            f"   R21: max calls per trip {int(dup.max())}; "
            f"trips with >1 call: {int((dup > 1).sum())} / {len(dup):,}",
            f"   NaT departures: {n_nat:,} (dropped)",
            "   train-id formats seen:"]
    import re
    fmt = df["train_id"].map(lambda x: "plus" if re.search(r"\+\s", str(x)) else "plain")
    out.append("   " + fmt.value_counts().to_string().replace("\n", "\n   "))

    rpt = PROC / f"route_calls_8st_{year}_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}; trip tables -> n_trips_{year}.csv / w_trips_{year}.csv]")


if __name__ == "__main__":
    sys.exit(main())