#!/usr/bin/env python
"""Did the May 17, 2026 change alter the N's BMT Brighton (Brooklyn) tail?

The terminus timeline showed the N already ran Astoria <-> Coney Island
from Jan 1, 2026, so the May 17 "reconfiguration" (MTA timetable page:
"typically operate local in Queens and express in Manhattan and Brooklyn")
cannot be a terminus change. Hypothesis: the May 17 change made the N
EXPRESS through the Brighton Line tail (fewer Brooklyn stops).

Test: for southbound N trips (Astoria -> Coney Island), count total stops
and stops AFTER Canal St (R23/M20) — pre (<= 2026-05-16) vs post.

Input:  data/processed/sched_N_2026.csv
Output: data/processed/brooklyn_tail_report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CUTOFF = "2026-05-17"
CANAL_IDS = {"R23", "M20"}


def main() -> None:
    df = pd.read_csv(PROC / "sched_N_2026.csv", low_memory=False)
    df["Service Date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y")
    df["phase"] = (df["Service Date"] >= CUTOFF).map({True: "post", False: "pre"})
    df["dow"] = df["Service Date"].dt.dayofweek
    df["daytype"] = df["dow"].map(lambda d: "weekend" if d >= 5 else "weekday")
    df["Stop Order"] = df["Stop Order"].astype(int)

    # southbound trips only (Astoria -> Coney Island tail direction)
    g = df[df["Direction"] == "S"].copy()
    g["key"] = (g["Service Date"].dt.strftime("%Y-%m-%d") + "|" + g["Path ID"])

    canal = g[g["GTFS Stop ID"].isin(CANAL_IDS)].groupby("key").agg(
        canal_order=("Stop Order", "max"),
        service_date=("Service Date", "first"),
        phase=("phase", "first"),
        daytype=("daytype", "first"))
    trips = g.groupby("key").agg(n_stops=("GTFS Stop ID", "nunique"))
    t = trips.join(canal[["canal_order", "service_date", "phase", "daytype"]])

    rows = []
    for (ph, dt), grp in t.groupby(["phase", "daytype"]):
        with_canal = grp.dropna(subset=["canal_order"])
        tail = (with_canal["n_stops"] - with_canal["canal_order"]).clip(lower=0)
        rows.append({
            "phase": ph, "daytype": dt, "trips": len(grp),
            "total_median": grp["n_stops"].median(),
            "total_p10": grp["n_stops"].quantile(.1),
            "total_p90": grp["n_stops"].quantile(.9),
            "tail_median": tail.median(),
            "tail_p10": tail.quantile(.1),
            "tail_p90": tail.quantile(.9),
            "trips_with_canal": len(with_canal),
        })
    res = pd.DataFrame(rows)

    out = ["BROOKLYN TAIL TEST — southbound N trips (Astoria -> Coney Island)",
           "stops after Canal St (R23/M20), pre vs post May 17, 2026", "",
           res.to_string(index=False)]

    # when does the tail length switch, by service date?
    t2 = t.dropna(subset=["canal_order"]).copy()
    t2["tail"] = (t2["n_stops"] - t2["canal_order"]).clip(lower=0)
    bydate = t2.groupby(["service_date", "tail"]).size().unstack(fill_value=0)
    if bydate.shape[1] > 1:
        out.append("\nTail-length distribution by service date (rows=dates, cols=tail stops):")
        bydate = bydate.loc[sorted(bydate.index)]
        # find the switch date: last date where the modal tail is the long one
        mode = bydate.idxmax(axis=1)
        switches = mode[mode.shift(1) != mode]
        out.append("  modal-tail switches on: " +
                   ", ".join(f"{d.date()} -> {v}" for d, v in switches.items()))
        out.append("\n  " + "  ".join(f"{c}" for c in bydate.columns[:20]))
        for d, r in bydate.iterrows():
            out.append(f"  {d.date()}: {dict(r)}")

    rpt = PROC / "brooklyn_tail_report.txt"
    rpt.write_text("\n".join(str(x) for x in out))
    print("\n".join(str(x) for x in out[:12]))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
