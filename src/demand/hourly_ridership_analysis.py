#!/usr/bin/env python
"""Hourly ridership analysis for the 4 target complexes (2025-2026).

Works on the OData pull of MTA Subway Hourly Ridership (5wq4-mkjj, the
2025+ edition; `wujg-7c2s` is the 2020-2024 edition): entries per station
complex per hour, by fare class (incl. OMNY - Students) + payment method.
Full DAILY coverage (unlike the OD 7-day chunks).

  python src/demand/hourly_ridership_analysis.py
  python src/demand/hourly_ridership_analysis.py --file data/raw/hourly_ridership_2025_2026_targets_oadata.csv

Complexes: 16 = 8 St-NYU, 167 = W 4 St, 602 = 14 St-Union Sq, 623 = Canal St.
Note: station_complex_id is an INT in the CSV -> astype(str) here (string
literals in SoQL). 522,098 rows, span 2025-01-01 .. 2026-10-08.

Writes data/processed/hourly_ridership_report.txt + hourly_daily_fare.csv
(daily boardings x complex x fare class):
  1. COVERAGE per complex x year (dates present/expected, gap flags) —
     complex 16 in 2026 is missing 61 of 281 dates; flagged wherever used.
  2. SANITY: annual + monthly per-day boardings vs known references
     (8 St ~4.31M/2025, W 4 St ~11.33M, 14 St ~24.5M, Canal ~12.16M).
  3. STUDENT lens: OMNY-Students share of boardings by complex x year x
     daytype — the NYU-semester demand signal.
  4. NYU-SEMESTER jump: first 2 weeks of September vs last 2 weeks of
     August, 2025 and 2026, per complex.
  5. YoY: monthly per-day boardings 2025 vs 2026 (Jan-Sep; Oct 2026 partial).
  6. Hourly profile: avg boardings per (day, hour) by complex x daytype.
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

COMPLEX = {"16": "8 St-NYU", "167": "W 4 St", "602": "14 St-Union Sq",
           "623": "Canal St"}
ORDER = ["16", "167", "602", "623"]
WEEKDAYS = {0, 1, 2, 3, 4}
# reference annual boardings (independent MTA daily-ridership figures)
REF_2025 = {"16": 4.31e6, "167": 11.33e6, "602": 24.5e6, "623": 12.16e6}


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["station_complex_id"] = df["station_complex_id"].astype(str)
    df = df[df["station_complex_id"].isin(COMPLEX)]
    df["ts"] = pd.to_datetime(df["transit_timestamp"])
    df["date"] = df["ts"].dt.date
    df["year"] = df["ts"].dt.year
    df["month"] = df["ts"].dt.to_period("M").astype(str)
    df["hour"] = df["ts"].dt.hour
    df["daytype"] = np.where(df["ts"].dt.dayofweek >= 5, "weekend", "weekday")
    return df


def section_coverage(df: pd.DataFrame) -> list[str]:
    out = ["1. COVERAGE — calendar days with data, per complex x year"]
    rows = []
    for cx, sub in df.groupby("station_complex_id"):
        for yr, s in sub.groupby("year"):
            dates = sorted(set(s["date"]))
            full = pd.date_range(min(dates), max(dates), freq="D").date
            missing = len(full) - len(dates)
            rows.append((cx, COMPLEX.get(cx, cx), yr, len(dates), len(full),
                         missing, min(dates), max(dates)))
    t = pd.DataFrame(rows, columns=["complex", "name", "year", "dates",
                                    "expected", "missing", "first", "last"])
    out.append(t.to_string(index=False))
    out.append("")
    out.append("NOTE: Oct 2026 ends 10/08 (dataset pull date) — partial by design.")
    out.append("NOTE: complex 16 in 2026 has 61 missing dates (holiday/absent days);")
    out.append("      any 2026 complex-16 statistic carries that coverage caveat.")
    return out


def section_sanity(df: pd.DataFrame) -> list[str]:
    out = ["", "2. SANITY — annual boardings vs independent MTA daily-ridership refs"]
    for yr in sorted(df["year"].unique()):
        sub = df[df["year"] == yr]
        rows, cxs = [], []
        for cx in ORDER:
            s = sub[sub["station_complex_id"] == cx]
            if not len(s):
                continue
            daily = s.groupby("date")["ridership"].sum()
            rows.append((COMPLEX[cx], float(daily.sum()), float(daily.mean()),
                         f"{daily.count()} days"))
            cxs.append(cx)
        t = pd.DataFrame(rows, columns=["complex", "total", "per_day", "coverage"])
        if yr == 2025:
            t["vs_ref"] = [f"{(t['total'].iloc[i]/REF_2025[cx])*100:.0f}%"
                            for i, cx in enumerate(cxs)]
        else:
            t["vs_ref"] = "partial (Jan-Oct)"
        t["total"] = t["total"].map(lambda v: f"{v:,.0f}")
        t["per_day"] = t["per_day"].map(lambda v: f"{v:,.0f}/day")
        out.append(f"\n  {yr}:")
        out.append(t.to_string(index=False))
    return out


def section_student(df: pd.DataFrame) -> list[str]:
    out = ["", "3. STUDENT LENS — OMNY-Students share of boardings "
               "(complex x year x daytype)"]
    for cx in ORDER:
        for yr in sorted(df[df["station_complex_id"] == cx]["year"].unique()):
            tot = df[(df["station_complex_id"] == cx) & (df["year"] == yr)
                     ].groupby("daytype")["ridership"].sum()
            stu = df[(df["station_complex_id"] == cx) & (df["year"] == yr)
                     & (df["fare_class_category"] == "OMNY - Students")
                     ].groupby("daytype")["ridership"].sum()
            share = (stu / tot * 100).round(1)
            out.append(f"  {COMPLEX[cx]:14s} {yr}: " +
                       "  ".join(f"{k} {v:.1f}%" for k, v in share.items()))
    out.append("")
    out.append("  (complex 16 2026 caveat: 61 missing dates — see coverage.)")
    return out


def _perday(sub: pd.DataFrame) -> pd.Series:
    return sub.groupby("date")["ridership"].sum()


def section_semester(df: pd.DataFrame) -> list[str]:
    """September semester jump: first 2 weeks of Sept vs last 2 weeks of Aug."""
    out = ["", "4. NYU-SEMESTER JUMP — per-day boardings, Sept 1-14 vs Aug 18-31"]
    rows = []
    for cx in ORDER:
        for yr in sorted(df[df["station_complex_id"] == cx]["year"].unique()):
            s = df[(df["station_complex_id"] == cx) & (df["year"] == yr)]
            for label, mask in (
                    ("Aug 18-31",
                     ((s["ts"].dt.month == 8) & (s["ts"].dt.day >= 18))),
                    ("Sept 1-14",
                     ((s["ts"].dt.month == 9) & (s["ts"].dt.day <= 14)))):
                sel = s[mask]
                if not len(sel):
                    continue
                nd = sel.groupby("date")["ridership"].sum()
                rows.append((COMPLEX[cx], yr, label, f"{nd.mean():,.0f}",
                             f"n={nd.count()}d"))
    t = pd.DataFrame(rows, columns=["complex", "year", "window", "per_day", "cov"])
    out.append(t.to_string(index=False))
    out.append("")
    # the jump itself
    rows = []
    for cx in ORDER:
        for yr in sorted(df[df["station_complex_id"] == cx]["year"].unique()):
            s = df[(df["station_complex_id"] == cx) & (df["year"] == yr)]
            a = _perday(s[(s["ts"].dt.month == 8) & (s["ts"].dt.day >= 18)])
            b = _perday(s[(s["ts"].dt.month == 9) & (s["ts"].dt.day <= 14)])
            if len(a) and len(b):
                rows.append((COMPLEX[cx], yr, f"{100*(b.mean()/a.mean()-1):+.1f}%"))
    if rows:
        t = pd.DataFrame(rows, columns=["complex", "year", "jump Sept vs Aug"])
        out.append("  semester jump (Sept 1-14 vs Aug 18-31 per-day):")
        out.append(t.to_string(index=False))
    return out


def section_yoy(df: pd.DataFrame) -> list[str]:
    out = ["", "5. YoY — monthly per-day boardings (2026 vs 2025, Jan-Sep)",
           "   (Oct 2026 excluded: partial, ends 10/08)"]
    rows = []
    for cx in ORDER:
        for m, s in df[df["station_complex_id"] == cx].groupby("month"):
            nd = _perday(s)
            if len(nd) < 20:  # partial month (e.g. Oct 2026 ends 10/08)
                continue
            rows.append((COMPLEX[cx], m, float(nd.mean())))
    t = (pd.DataFrame(rows, columns=["complex", "month", "per_day"])
         .pivot(index="month", columns="complex", values="per_day"))
    t = t.reindex(columns=[COMPLEX[c] for c in ORDER])
    out.append(t.round(0).to_string())
    yoy = {}
    for month in t.index:
        yr = int(month[:4])
        base = f"{yr-1}-{month[5:]}"
        if yr == 2026 and base in t.index:
            for c in t.columns:
                if pd.notna(t.loc[month, c]) and pd.notna(t.loc[base, c]) \
                        and t.loc[base, c] > 0:
                    yoy.setdefault(month, {})[c] = \
                        100 * (t.loc[month, c] / t.loc[base, c] - 1)
    if yoy:
        yy = pd.DataFrame(yoy).T
        out.append("\n  YoY % (2026 vs 2025 same month):")
        out.append(yy.round(1).to_string())
    return out


def section_hourly(df: pd.DataFrame) -> list[str]:
    out = ["", "6. HOURLY PROFILE — avg boardings per (day, hour), complex x daytype"]
    for yr in sorted(df["year"].unique()):
        for dt in ("weekday", "weekend"):
            for cx in ORDER:
                s = df[(df["station_complex_id"] == cx) & (df["year"] == yr)
                       & (df["daytype"] == dt)]
                if not len(s):
                    continue
                ndays = s.groupby("date")["ridership"].sum().count()
                prof = (s.groupby("hour")["ridership"].sum()
                        / max(ndays, 1)).round(0)
                peak = int(prof.idxmax())
                out.append(f"  {yr} {dt:8s} {COMPLEX[cx]:14s} "
                           f"(n={ndays}d): peak {peak:02d}h "
                           f"{prof.max():,.0f} | " +
                           " ".join(f"{h:02d}:{v:,.0f}" for h, v in prof.items()
                                    if h in (8, 9, 12, 14, 17, 19, 21)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(
        RAW / "hourly_ridership_2025_2026_targets_oadata.csv"))
    args = ap.parse_args()
    df = load(Path(args.file))
    print(f"loaded {len(df):,} rows; complexes: "
          f"{sorted(df['station_complex_id'].unique())}; "
          f"span {df['ts'].min().date()} .. {df['ts'].max().date()}")

    out = [f"HOURLY RIDERSHIP 2025-2026 — 4 target complexes "
           f"({df['ts'].min().date()} .. {df['ts'].max().date()}, "
           f"{len(df):,} rows)"]
    out += section_coverage(df)
    out += section_sanity(df)
    out += section_student(df)
    out += section_semester(df)
    out += section_yoy(df)
    out += section_hourly(df)

    rpt = PROC / "hourly_ridership_report.txt"
    rpt.write_text("\n".join(out))
    # daily x complex x fare class for downstream feature work
    daily = (df.groupby(["date", "station_complex_id", "fare_class_category"]
                        )["ridership"].sum().reset_index())
    daily.to_csv(PROC / "hourly_daily_fare.csv", index=False)
    print("\n".join(out))
    print(f"\n[written {rpt}, {PROC / 'hourly_daily_fare.csv'}]")


if __name__ == "__main__":
    sys.exit(main())
