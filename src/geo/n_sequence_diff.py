#!/usr/bin/env python
"""Decisive visual: full stop sequences of the N, S-bound, one example trip
per (phase x daytype x pattern bucket), plus a stop-set diff.

Pre  = service date <= 2026-05-16   (schedule file)
Post = service date >= 2026-05-17

Output: data/processed/n_sequence_diff_report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CUTOFF = pd.Timestamp("2026-05-17")

stops = pd.read_csv(ROOT / "data" / "raw" / "gtfs_subway" / "stops.txt",
                    header=None,
                    names=["stop_id", "stop_name", "lat", "lon", "platform", "parent"])
NAME = stops.drop_duplicates("stop_id").set_index("stop_id")["stop_name"].to_dict()


def hour_bucket(h) -> str:
    if pd.isna(h):
        return "no-14st"
    h = int(h)
    if h >= 22 or h < 6:
        return "night"
    if 7 <= h < 10 or 16 <= h < 22:
        return "peak"
    return "day"


def main() -> None:
    df = pd.read_csv(PROC / "sched_N_2026.csv", low_memory=False)
    df["Service Date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y")
    df["Departure Time"] = pd.to_datetime(df["Departure Time"], format="%m/%d/%Y %I:%M:%S %p")
    df = df.drop_duplicates()
    df["Stop Order"] = df["Stop Order"].astype(int)
    df["phase"] = (df["Service Date"] >= CUTOFF).map({True: "post", False: "pre"})
    df["dow"] = df["Service Date"].dt.dayofweek
    df["daytype"] = df["dow"].map(lambda d: "weekend" if d >= 5 else "weekday")

    g = df[df["Direction"] == "S"].sort_values(
        ["Service Date", "Train ID", "Departure Time", "Stop Order"]).copy()
    g["trip_idx"] = g.groupby(["Service Date", "Train ID", "Direction"])["Stop Order"].transform(
        lambda s: (s == 1).cumsum())
    g["key"] = (g["Service Date"].astype(str) + "|" + g["Train ID"] + "|S|"
                + g["trip_idx"].astype(str))

    r20 = g[g["GTFS Stop ID"] == "R20"].groupby("key")["Departure Time"].min()
    trips = (g.groupby("key")
             .agg(service_date=("Service Date", "first"),
                  phase=("phase", "first"),
                  daytype=("daytype", "first"),
                  n_stops=("GTFS Stop ID", "nunique")))
    trips["manh_hour"] = r20.reindex(trips.index).dt.hour
    trips["bucket"] = trips["manh_hour"].map(hour_bucket)
    trips["seq"] = g.groupby("key")["GTFS Stop ID"].agg(list)

    out = []
    for ph in ("pre", "post"):
        for dt in ("weekday", "weekend"):
            for bk in ("peak", "day", "night"):
                sel = trips[(trips["phase"] == ph) & (trips["daytype"] == dt) & (trips["bucket"] == bk)]
                if not len(sel):
                    continue
                key = sel.index[0]
                row = sel.loc[key]
                seq = row["seq"]
                # pick a canonical full-length example: prefer 50-stop (Astoria->CI) trips
                cands = [k for k in sel.index if len(trips.loc[k, "seq"]) >= 40][:1]
                if cands:
                    key = cands[0]
                    seq = trips.loc[key, "seq"]
                pretty = " -> ".join(f"{s} {NAME.get(s, '?')[:18]}" for s in seq[:12])
                pretty += " ... " + " -> ".join(f"{s} {NAME.get(s, '?')[:18]}" for s in seq[-6:])
                out.append(f"[{ph} {dt} {bk} {key[:14]}] n={len(seq)}\n   {pretty}")

    # stop-set diff between a pre weekday-day express and a post weekday-day express
    pre_ex = trips[(trips["phase"] == "pre") & (trips["daytype"] == "weekday") & (trips["bucket"] == "day")]
    post_ex = trips[(trips["phase"] == "post") & (trips["daytype"] == "weekday") & (trips["bucket"] == "day")]
    pre_ex = pre_ex.sort_values("n_stops", ascending=False)
    post_ex = post_ex.sort_values("n_stops", ascending=False)
    a = set(pre_ex["seq"].iloc[0]) if len(pre_ex) else set()
    b = set(post_ex["seq"].iloc[0]) if len(post_ex) else set()
    out.append(f"\nExpress day: pre example n={len(a)} stops, post example n={len(b)}")
    out.append("  in PRE not in POST: " + ", ".join(sorted(s + " " + NAME.get(s, "?")[:16] for s in a - b)))
    out.append("  in POST not in PRE: " + ", ".join(sorted(s + " " + NAME.get(s, "?")[:16] for s in b - a)))

    # aggregate stop-set frequencies across ALL weekday-day express trips
    from collections import Counter
    pa = Counter(s for k, row in pre_ex.iterrows() for s in row["seq"])
    pb = Counter(s for k, row in post_ex.iterrows() for s in row["seq"])
    n_a, n_b = sum(1 for _ in pre_ex.iterrows()), sum(1 for _ in post_ex.iterrows())
    out.append(f"\nStop-call frequency across ALL weekday-day express trips "
               f"(pre n={n_a} trips, post n={n_b} trips):")
    allids = sorted(set(pa) | set(pb))
    for s in allids:
        fa, fb = pa.get(s, 0) / max(n_a, 1), pb.get(s, 0) / max(n_b, 1)
        flag = "  <<< CHANGED" if abs(fa - fb) > 0.05 else ""
        out.append(f"  {s:4s} {NAME.get(s, '?')[:22]:22s} pre {fa:5.1%}  post {fb:5.1%}{flag}")

    rpt = PROC / "n_sequence_diff_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
