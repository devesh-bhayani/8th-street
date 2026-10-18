#!/usr/bin/env python
"""Yearly OD analysis for the 4 target complexes.

Works on any year file of the Socrata OD pull (2024/2025/2026):

  python src/demand/od_2026_analysis.py                     # 2026 file (default)
  python src/demand/od_2026_analysis.py --file data/raw/od_2025_targets_oadata.csv
  python src/demand/od_2026_analysis.py --file data/raw/od_2024_targets_oadata.csv

Complexes: 16 = 8 St-NYU, 167 = W 4 St, 602 = 14 St-Union Sq, 623 = Canal St.
Writes data/processed/od_<year>_report.txt with:
  1. Monthly avg ridership per day, by complex x daytype x seg (board/alight)
  2. Month-by-month (7-day snapshot) per-day ridership + MoM % change.
       NOTE ON DATA: the Socrata OD datasets hold ONE ~7-day snapshot per
       month, not full daily coverage (verified: 12 chunks/yr for 2024-25,
       8 for 2026). MoM jumps in the snapshot series locate the late-2025
       Broadway Line reconfiguration. (The 'May 17' MTA-page story is a
       null result on the schedule side — see schedule reports — and cannot
       even be tested in the 2026 OD: no rows exist 05/11-05/31.)
  3. Top OD partners of 8 St-NYU
  4. Hour-of-day profile (weekday / weekend / night) + night+weekend totals
       (raw material for the latent-demand estimate)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"

COMPLEX = {
    16: "8 St-NYU",
    167: "W 4 St",
    602: "14 St-Union Sq",
    623: "Canal St",
}
WEEKDAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"}
NIGHT_HOURS = set(range(22, 24)) | set(range(0, 6))


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["month"] = df["timestamp"].dt.to_period("M").astype(str)
    df["is_wknd"] = ~df["day_of_week"].isin(WEEKDAYS)
    df["is_night"] = df["hour_of_day"].isin(NIGHT_HOURS)
    df["ridership"] = pd.to_numeric(df["estimated_average_ridership"], errors="coerce")
    df["origin_cx"] = df["origin_station_complex_id"].astype(int)
    df["dest_cx"] = df["destination_station_complex_id"].astype(int)
    return df


def section_monthly(df: pd.DataFrame) -> list[str]:
    out = ["1. MONTHLY average ridership PER SERVICE DAY (boardings + alightings) by complex"]
    df = df.assign(daytype=df["is_wknd"].map({True: "weekend", False: "weekday"}))
    rows = []
    for cx, cname in COMPLEX.items():
        for seg_label, mask in (("board", df["origin_cx"] == cx),
                                ("alight", df["dest_cx"] == cx)):
            s = df[mask]
            bym = s.groupby(["month", "daytype"])["ridership"].sum()
            days = s.groupby(["month", "daytype"])["timestamp"].apply(
                lambda x: x.dt.date.nunique())
            perday = (bym / days).unstack()
            perday = perday.reindex(columns=["weekday", "weekend"], fill_value=0)
            perday["all"] = perday[["weekday", "weekend"]].sum(axis=1)
            for m in perday.index:
                rows.append((cname, m, seg_label, perday.loc[m, "weekday"],
                             perday.loc[m, "weekend"], perday.loc[m, "all"]))
    t = pd.DataFrame(rows, columns=["complex", "month", "seg", "wd", "we", "all"])
    piv = (t.pivot_table(index=["complex", "month"], columns="seg",
                         values=["wd", "we", "all"], aggfunc="sum", fill_value=0))
    out.append(piv.round(0).to_string())
    return out


def section_break_check(df: pd.DataFrame, year: int) -> list[str]:
    """Per-month (7-day snapshot) per-day ridership + month-over-month deltas.

    The Socrata OD datasets contain ONE 7-day snapshot per month (first week of
    the month, roughly Mon-Sun), not full daily coverage. So each 'month' is a
    single weekly snapshot; per-day values within it are still meaningful,
    and month-over-month changes in the snapshot series reveal structural
    breaks (the late-2025 Broadway Line reconfiguration).
    """
    out = [f"\n2. {year} MONTH-BY-MONTH (7-day snapshots) — avg per service day"]
    out.append("   DATA COVERAGE: these OD datasets hold ~1 week per month, not full")
    out.append("   months. Per-day values are snapshot averages; MoM % flags structural breaks.")

    def snapshot_table(seg: str) -> pd.DataFrame:
        rows = []
        for cx, cname in COMPLEX.items():
            for m, s in df.groupby("month"):
                if seg == "all":
                    sel = s[(s["origin_cx"] == cx) | (s["dest_cx"] == cx)]
                else:
                    sel = s[(s["origin_cx"] == cx) & (~s["is_wknd"])]
                if not len(sel):
                    continue
                ndays = sel["timestamp"].dt.date.nunique()
                rows.append((m, cname, ndays, sel["ridership"].sum() / max(ndays, 1)))
        return (pd.DataFrame(rows, columns=["month", "complex", "n_days", "per_day"])
                .pivot_table(index="month", columns="complex", values="per_day",
                             aggfunc="sum", fill_value=0).round(0))

    for seg, title in (("all", "BOARDINGS + ALIGHTINGS, all daytypes"),
                       ("wd", "WEEKDAYS only")):
        piv = snapshot_table(seg)
        out.append(f"\n  {title} (per service day, boardings+alightings):")
        out.append(piv.to_string())
        mom = piv.pct_change() * 100
        out.append(f"\n  MoM % change {title}:")
        out.append(mom.round(1).to_string())
        big = mom.abs().stack().sort_values(ascending=False).head(8)
        out.append("  biggest MoM jumps: " +
                   ";  ".join(f"{i[0]} {i[1]} {v:+.1f}%" for i, v in big.items()))
    return out


def _names(df: pd.DataFrame) -> dict:
    m = {}
    for idcol, ncol in (("origin_station_complex_id", "origin_station_complex_name"),
                        ("destination_station_complex_id", "destination_station_complex_name")):
        m.update(df.drop_duplicates(idcol).set_index(idcol)[ncol].to_dict())
    return m


def section_partners(df: pd.DataFrame) -> list[str]:
    names = _names(df)
    out = ["\n3. TOP PARTNERS of 8 St-NYU (16) — full window"]
    for direction, sel, col in (("boardings FROM 8 St (8 St = origin)",
                                 df["origin_cx"] == 16, "dest_cx"),
                                ("alightings AT 8 St (8 St = destination)",
                                 df["dest_cx"] == 16, "origin_cx")):
        s = df[sel]
        if not len(s):
            out.append(f"  {direction}: (no rows)")
            continue
        part_name = s[col].map(names).fillna("?")
        agg = s.groupby(part_name)["ridership"].sum().sort_values(ascending=False).head(12)
        tot = s["ridership"].sum()
        out.append(f"  {direction}  [total {tot:,.0f}]:")
        for k, v in agg.items():
            out.append(f"    {str(k)[:38]:38s} {v:12,.0f}  ({v/tot:.1%})")
    return out


def section_hour(df: pd.DataFrame) -> list[str]:
    out = ["\n4. HOURLY profile at 8 St-NYU (avg boardings per service day of each type)"]
    for label, mm in (("weekday", ~df["is_wknd"]),
                      ("weekend", df["is_wknd"]),
                      ("night (22-06h, all daytypes)", df["is_night"])):
        s = df[(df["origin_cx"] == 16) & mm]
        if not len(s):
            continue
        d = s.groupby("hour_of_day")["ridership"].sum()
        days = s["timestamp"].dt.date.nunique()
        prof = (d / max(days, 1)).astype(int)
        out.append(f"  {label}:")
        out.append("   " + " ".join(f"{h:>4d}" for h in prof.index))
        out.append("   " + " ".join(f"{v:5d}" for v in prof.values))

    # latent-demand raw material: night + weekend boardings/alightings at 8 St,
    # monthly (these capture N ridership, which is local at night + weekends)
    s = df[(df["origin_cx"] == 16) | (df["dest_cx"] == 16)]
    nw = s[s["is_night"] | s["is_wknd"]]
    out.append("\n  NIGHT + WEEKEND at 8 St-NYU (boardings+alightings, per service day)")
    out.append("  (N is local at 8 St at night/weekends -> includes real N riders;")
    out.append("   this is the OD side of the latent-demand estimate)")
    for seg_label, mm in (("board", nw["origin_cx"] == 16),
                          ("alight", nw["dest_cx"] == 16)):
        x = nw[mm]
        days = x["timestamp"].dt.date.nunique()
        bym = x.groupby("month")["ridership"].sum()
        nd = x.groupby("month")["timestamp"].apply(lambda x: x.dt.date.nunique())
        out.append(f"    {seg_label:6s} " + "  ".join(
            f"{m}:{(bym.get(m, 0) / max(nd.get(m, 1), 1)):7.0f}/day" for m in bym.index))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=None,
                    help="OD csv path (default: data/raw/od_2026_targets_oadata.csv)")
    args = ap.parse_args()
    path = Path(args.file) if args.file else ROOT / "data" / "raw" / "od_2026_targets_oadata.csv"

    df = load(path)
    year = int(df["timestamp"].dt.year.mode().iloc[0])
    out = [f"{year} OD (4 target complexes), {df['timestamp'].min():%Y-%m-%d} .. "
           f"{df['timestamp'].max():%Y-%m-%d}, {len(df):,} rows"]
    out.append("complex names seen: "
               + "; ".join(sorted(df['origin_station_complex_name'].unique())[:8]) + " ...")
    out += section_monthly(df)
    out += section_break_check(df, year)
    out += section_partners(df)
    out += section_hour(df)
    rpt = PROC / f"od_{year}_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
