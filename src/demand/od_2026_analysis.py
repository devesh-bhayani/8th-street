#!/usr/bin/env python
"""2026 OD analysis for the 4 target complexes (Jan 5 - Aug 9, 2026).

Complexes: 16 = 8 St-NYU, 167 = W 4 St, 602 = 14 St-Union Sq, 623 = Canal St.

Produces data/processed/od_2026_report.txt:
  1. Monthly average ridership per complex (weekday / weekend / all),
     by direction (boardings = origin, alightings = destination)
  2. The May 17 "reconfiguration" check: 2-week pre vs post within May,
     and June/July continuity (distinguishing structural change from
     seasonality)
  3. Top OD partners of 8 St-NYU (who trips to/from the campus station)
  4. Hour-of-day profile at 8 St-NYU (weekday)
"""
from __future__ import annotations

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


def load() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data" / "raw" / "od_2026_targets_oadata.csv")
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["month"] = df["timestamp"].dt.to_period("M").astype(str)
    df["is_wknd"] = ~df["day_of_week"].isin(WEEKDAYS)
    df["ridership"] = pd.to_numeric(df["estimated_average_ridership"], errors="coerce")
    df["origin_cx"] = df["origin_station_complex_id"].astype(int)
    df["dest_cx"] = df["destination_station_complex_id"].astype(int)
    return df


def section_monthly(df: pd.DataFrame) -> list[str]:
    out = ["1. MONTHLY average ridership per DAY (boardings + alightings) by complex"]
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


def section_may17(df: pd.DataFrame) -> list[str]:
    out = ["\n2. MAY 17 'reconfiguration' check (per complex, boardings+alightings,")
    out.append("   avg ridership per service-day; windows share day-of-week mix via day-type)")
    windows = {
        "May pre (05/01-05/16)": (pd.Timestamp("2026-05-01"), pd.Timestamp("2026-05-17")),
        "May post (05/17-05/31)": (pd.Timestamp("2026-05-17"), pd.Timestamp("2026-06-01")),
        "June": (pd.Timestamp("2026-06-01"), pd.Timestamp("2026-07-01")),
        "July": (pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-01")),
        "Aug (08/01-08/09)": (pd.Timestamp("2026-08-01"), pd.Timestamp("2026-08-10")),
    }
    rows = []
    for cx, cname in COMPLEX.items():
        m = (df["origin_cx"] == cx) | (df["dest_cx"] == cx)
        for wname, (a, b) in windows.items():
            s = df[m & (df["timestamp"] >= a) & (df["timestamp"] < b)]
            if not len(s):
                continue
            days = s["timestamp"].dt.date.nunique()
            for seg_label, mm in (("wd", ~s["is_wknd"]), ("we", s["is_wknd"])):
                rows.append((wname, cname, seg_label, s.loc[mm, "ridership"].sum() / max(days, 1)))
    t = pd.DataFrame(rows, columns=["window", "complex", "seg", "per_day"])
    piv = t.pivot_table(index=["complex", "window"], columns="seg", values="per_day",
                        aggfunc="sum", fill_value=0).round(0)
    out.append(piv.to_string())
    return out


def _names(df: pd.DataFrame) -> dict:
    m = {}
    for idcol, ncol in (("origin_station_complex_id", "origin_station_complex_name"),
                        ("destination_station_complex_id", "destination_station_complex_name")):
        m.update(df.drop_duplicates(idcol).set_index(idcol)[ncol].to_dict())
    return m


def section_partners(df: pd.DataFrame) -> list[str]:
    names = _names(df)
    out = ["\n3. TOP PARTNERS of 8 St-NYU (16) — full 2026 window"]
    for direction, sel, col in (("boardings FROM 8 St (8 St = origin)",
                                 df["origin_cx"] == 16, "dest_cx"),
                                ("alightings AT 8 St (8 St = destination)",
                                 df["dest_cx"] == 16, "origin_cx")):
        s = df[sel]
        part_name = s[col].map(names).fillna("?")
        agg = s.groupby(part_name)["ridership"].sum().sort_values(ascending=False).head(12)
        tot = s["ridership"].sum()
        out.append(f"  {direction}  [total {tot:,.0f}]:")
        for k, v in agg.items():
            out.append(f"    {str(k)[:34]:34s} {v:12,.0f}  ({v/tot:.1%})")
    return out


def section_hour(df: pd.DataFrame) -> list[str]:
    out = ["\n4. HOURLY profile at 8 St-NYU (weekday average boardings, all 2026 window)"]
    s = df[(df["origin_cx"] == 16) & (~df["is_wknd"])]
    d = s.groupby("hour_of_day")["ridership"].sum()
    days = s["timestamp"].dt.date.nunique()
    prof = (d / days).astype(int)
    out.append("  " + " ".join(f"{h:>4d}" for h in prof.index))
    out.append("  " + " ".join(f"{v:5d}" for v in prof.values))
    return out


def main() -> None:
    df = load()
    out = [f"2026 OD (4 target complexes), {df['timestamp'].min():%Y-%m-%d} .. "
           f"{df['timestamp'].max():%Y-%m-%d}, {len(df):,} rows",
           f"complex names seen: "
           + "; ".join(sorted(df['origin_station_complex_name'].unique())[:8]) + " ..."]
    out += section_monthly(df)
    out += section_may17(df)
    out += section_partners(df)
    out += section_hour(df)
    rpt = PROC / "od_2026_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
