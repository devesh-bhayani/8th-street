#!/usr/bin/env python
"""Trace complex-name timeline across the 3 OD year files.

The OD dataset embeds the station complex NAME (incl. the route list, e.g.
"8 St-NYU (R,W)") in every row. When the MTA reconfigures service, the route
list in the name changes. Tracking when each name variant first/last appears
pins the date of the late-2025 Broadway Line reconfiguration.

Usage:
  python src/demand/complex_name_timeline.py
Writes data/processed/complex_name_timeline_report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

FILES = {
    2024: RAW / "od_2024_targets_oadata.csv",
    2025: RAW / "od_2025_targets_oadata.csv",
    2026: RAW / "od_2026_targets_oadata.csv",
}
COMPLEX_IDS = [16, 167, 602, 623]


def main() -> None:
    out: list[str] = ["COMPLEX NAME TIMELINE  (origin_station_complex_name variants per complex id)"]
    for year, path in FILES.items():
        if not path.exists():
            out.append(f"\n== {year}: MISSING {path.name}")
            continue
        df = pd.read_csv(
            path, usecols=["timestamp", "origin_station_complex_id",
                           "origin_station_complex_name"])
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df["complex_id"] = df["origin_station_complex_id"].astype(int)
        sub = df[df["complex_id"].isin(COMPLEX_IDS)]
        out.append(f"\n== {year}  ({len(df):,} rows, {df['timestamp'].min():%Y-%m-%d} .. "
                   f"{df['timestamp'].max():%Y-%m-%d}) ==")
        g = sub.groupby(["complex_id", "origin_station_complex_name"])
        tbl = g.agg(first=("timestamp", "min"), last=("timestamp", "max"),
                    n=("timestamp", "size")).reset_index()
        tbl = tbl.sort_values(["complex_id", "first"])
        for cid in COMPLEX_IDS:
            t = tbl[tbl["complex_id"] == cid]
            if not len(t):
                out.append(f"  {cid}: (no rows)")
                continue
            out.append(f"  complex {cid}:")
            for _, r in t.iterrows():
                out.append(f"    {r['first']:%Y-%m-%d} .. {r['last']:%Y-%m-%d}  "
                           f"n={r['n']:>9,}  {r['origin_station_complex_name']}")
    rpt = PROC / "complex_name_timeline_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
