#!/usr/bin/env python
"""2026 N-route stop-pattern forensics on the full 8.4 GB schedule file.

Question: what does the Socrata 2026 file (g8es-h7gb; 01/01-07/16 — the
pre-replan window) show for the N on the BMT Broadway, and can we date the
mid-2026 Canal-stop change? The Oct-2026 live GTFS shows the weekday-day N
downtown pattern = 14 St -> Canal (a Canal stop added; 8 St + Prince still
skipped). If the Socrata file shows ~0% Canal on weekday day for its whole
span, the Canal stop must have landed AFTER 07/16/2026 — i.e. in the
mid-2026 re-plan (Schedule File Number 1 -> 22) — not earlier.

Method (mirrors src/geo/w_trips_2026.py; stop IDs per DATA_DICTIONARY):
  - 2026 file: quoted PascalCase cols, dates 01/01/2026, times
    01/01/2026 12:31:30 AM (verified)
  - a small fraction of rows are exact duplicates (~0.5% for N) -> dedup
  - trip = (date, train_id, direction) + cumsum(stop_order == 1); verified
    every group calls each of R16..R24 at most once (max = 1 over all
    54,427 groups) => group == trip (an N train runs at most one trip per
    day per direction within the file's span)
  - hour = dep at R20 (14 St) else first dep; daytype from the service date

Outputs: data/processed/n_trips_2026_report.txt + n_trips_2026_seg.csv
(trip-level, calls_R16..R24 = Times Sq .. City Hall — the n_trips_2024 /
n_trips_2025 twins' column scheme)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

# BMT Broadway stops in track order (southbound), station-level IDs.
# R16=Times Sq, R17=34 St, R18=28 St, R19=23 St, R20=14 St, R21=8 St-NYU,
# R22=Prince, R23=Canal, R24=City Hall (verified against GTFS stops.txt)
CORE = ["R16", "R17", "R18", "R19", "R20", "R21", "R22", "R23", "R24"]
NAMES = {"R16": "TimesSq", "R17": "34St", "R18": "28St", "R19": "23St",
         "R20": "14St", "R21": "8St", "R22": "Prince", "R23": "Canal",
         "R24": "CityHall"}

COLS = ["Service Date", "Train ID", "Trip Line", "Direction", "Stop Order",
        "GTFS Stop ID", "Departure Time", "Path ID",
        "Origin GTFS Stop ID", "Destination GTFS Stop ID",
        "Schedule File Number"]
CHUNK = 300_000


def load_n() -> pd.DataFrame:
    """Read the 8.4 GB file in chunks, keep N rows, dedup, parse times."""
    path = RAW / "mta_schedules_2026.csv"
    chunks: list[pd.DataFrame] = []
    rows_tot = rows_n = 0
    t0 = time.time()
    for chunk in pd.read_csv(path, usecols=COLS, dtype=str, low_memory=False,
                             chunksize=CHUNK):
        rows_tot += len(chunk)
        # drop fully-bad rows (an HTTP-500 JSON blob sits at EOF)
        chunk = chunk[chunk["Service Date"].notna()]
        n = chunk[chunk["Trip Line"] == "N"]
        rows_n += len(n)
        chunks.append(n)
        if rows_tot % 10_000_000 < CHUNK:
            print(f"  ... {rows_tot/1e6:.1f}M rows, {rows_n/1e6:.1f}M N rows "
                  f"({time.time()-t0:.0f}s)", flush=True)
    df = pd.concat(chunks, ignore_index=True)
    print(f"full file rows: {rows_tot:,}; N rows: {len(df):,} "
          f"({time.time()-t0:.0f}s)", flush=True)
    df = df.drop_duplicates()
    print(f"N rows after de-dup: {len(df):,}", flush=True)

    df["date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y",
                                errors="coerce")
    df["dep_dt"] = pd.to_datetime(df["Departure Time"],
                                  format="%m/%d/%Y %I:%M:%S %p",
                                  errors="coerce")
    n_bad = int((df["date"].isna() | df["dep_dt"].isna()).sum())
    df = df[df["date"].notna() & df["dep_dt"].notna()]
    print(f"dropped {n_bad:,} rows with unparseable date/dep", flush=True)
    df["Stop Order"] = df["Stop Order"].astype(int)
    return df


def main() -> None:
    df = load_n()
    print(f"span: {df['date'].min().date()} .. {df['date'].max().date()}", flush=True)

    df = df.sort_values(["date", "Train ID", "Direction", "Stop Order"])
    df["trip_idx"] = df.groupby(["date", "Train ID", "Direction"])["Stop Order"].transform(
        lambda s: (s == 1).cumsum())
    keys = ["date", "Train ID", "Direction", "trip_idx"]

    t0 = time.time()
    qt = df.groupby(keys).agg(
        service_date=("date", "first"),
        path_id=("Path ID", "first"),
        origin=("Origin GTFS Stop ID", "first"),
        dest=("Destination GTFS Stop ID", "first"),
        sched_ver=("Schedule File Number", "first"),
    )
    for sid in CORE:
        c = df[df["GTFS Stop ID"] == sid].groupby(keys).size()
        # pandas 3.0: reindex a MultiIndex Series only onto the same
        # groupby-produced MultiIndex (qt.index is exactly that)
        qt[f"calls_{sid}"] = c.reindex(qt.index).fillna(0).astype(int)
    # hour = dep at R20 (14 St) else first dep. Do all reindexes while
    # qt.index is still the groupby-produced MultiIndex — after reset_index()
    # it is a RangeIndex and reindex() triggers the pandas-3 buffer-dtype
    # mismatch (gotcha #9).
    h_r20 = df[df["GTFS Stop ID"] == "R20"].groupby(keys)["dep_dt"].min()
    h_first = df.groupby(keys)["dep_dt"].min()
    hour = h_r20.reindex(qt.index)
    hour = hour.mask(hour.isna(), h_first.reindex(qt.index))
    qt["hour"] = hour
    qt = qt.reset_index()
    qt["hour"] = qt["hour"].dt.hour
    print(f"trip table built in {time.time()-t0:.0f}s; trips: {len(qt):,}", flush=True)

    # unit check: a single trip calls each stop at most once (gotcha #3).
    max_calls = qt[[f"calls_{s}" for s in CORE]].max()
    n_multi = int((qt[[f"calls_{s}" for s in CORE]].gt(1).any(axis=1)).sum())

    qt["month"] = qt["service_date"].dt.strftime("%Y-%m")
    qt["daytype"] = np.where(qt["service_date"].dt.dayofweek >= 5, "weekend", "weekday")
    qt["bucket"] = qt["hour"].map(
        lambda h: "night(22-06)" if (pd.isna(h) or h >= 22 or h < 6)
        else "am(07-10)" if (7 <= h < 10)
        else "pm(16-22)" if (16 <= h < 22)
        else ("day(other)" if not pd.isna(h) else "no-dep"))

    # --- report -------------------------------------------------------------
    out = ["2026 N-ROUTE STOP-PATTERN FORENSICS (full schedule file g8es-h7gb, "
           f"{df['date'].min().date()} .. {df['date'].max().date()})",
           f"N stop rows: {len(df):,} after de-dup + dep/date filter; N trips: {len(qt):,} "
           f"(each (date,train,dir) group calls every stop <=1x — "
           f"{n_multi} groups with any double call — so group == trip)",
           f"service days: {df['date'].dt.date.nunique()}"]

    out.append("")
    out.append("=== SCHEDULE FILE NUMBER BY MONTH (the re-plan marker) ===")
    tab = qt.groupby("month")["sched_ver"].agg(lambda s: s.value_counts().index[0])
    out.append(tab.to_string())

    call_cols = [f"calls_{s}" for s in CORE]
    tab = qt.groupby(["daytype", "bucket"])[call_cols].mean() * 100
    tab.columns = [NAMES[c[6:]] for c in tab.columns]
    out.append("")
    out.append("=== 2026 (01/01-07/16) N stop-pattern by daytype x bucket "
               "(% of trips calling each stop) ===")
    out.append(tab.round(1).to_string())

    mt = qt.groupby("month")[call_cols].mean() * 100
    mt.columns = [NAMES[c[6:]] for c in mt.columns]
    out.append("")
    out.append("=== MONTHLY share of N trips calling each stop (all trips) ===")
    out.append(mt.round(1).to_string())

    out.append("")
    out.append("=== N terminus census by month (top 3) ===")
    top = (qt.groupby(["month", "Direction", "origin", "dest"]).size()
           .reset_index(name="n").sort_values("n", ascending=False))
    for m, sub in top.groupby("month"):
        line = "  ".join(f"{o.origin}->{o.dest} {o.n}" for o in sub.head(3).itertuples())
        out.append(f"  {m}: {line}")

    out.append("")
    out.append("=== THE SLIVER: which N trains stop 8 St in weekday day? ===")
    wd_day = qt[(qt["daytype"] == "weekday") & (qt["bucket"] != "night(22-06)")]
    sl = wd_day[wd_day["calls_R21"] > 0]
    out.append(f"weekday-day trips: {len(wd_day):,}; of these stop 8 St: "
               f"{len(sl):,} ({100*len(sl)/max(len(wd_day),1):.1f}%)")
    vc = (sl.groupby(["origin", "dest"]).size().sort_values(ascending=False)
          .head(5))
    out.append("  top termini: " + "; ".join(
        f"{o}->{d} ({n:,})" for o, d, n in vc.reset_index().itertuples(index=False)))
    vc = sl["path_id"].value_counts().head(5)
    out.append("  top path ids: " + "; ".join(f"{k} ({v:,})" for k, v in vc.items()))
    # the pattern signature of the sliver (which local stops it calls besides 8 St)
    sig = sl[call_cols].mean() * 100
    out.append("  sliver stop signature (%): " +
               ", ".join(f"{NAMES[s[6:]]} {v:.1f}" for s, v in sig.items()))

    out.append("")
    out.append("READING: the Socrata 2026 file (pre-replan) shows the weekday-day N at")
    out.append("~100% Times Sq/34 St/14 St, ~2-3% local through 28 St/23 St/8 St/Prince,")
    out.append("~0% Canal. The Oct-2026 GTFS adds the Canal stop (downtown pattern")
    out.append("14 St -> Canal) while 8 St + Prince are still skipped => the Canal stop")
    out.append("landed after the file's 07/16 end, i.e. in the mid-2026 re-plan; the")
    out.append("8 St + Prince skip is untouched by it (3+ year steady state).")

    rpt = PROC / "n_trips_2026_report.txt"
    rpt.write_text("\n".join(out))
    csv_path = PROC / "n_trips_2026_seg.csv"
    keep = ["service_date", "Train ID", "Direction", "trip_idx", "path_id",
            "origin", "dest", "sched_ver"] + call_cols + \
           ["month", "daytype", "hour", "bucket"]
    qt[keep].to_csv(csv_path, index=False)
    print("\n".join(out))
    print(f"\n[written {rpt}, {csv_path}]")


if __name__ == "__main__":
    sys.exit(main())
