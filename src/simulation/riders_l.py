#!/usr/bin/env python
"""
L mirror (Act Two, Part One) — the demand layer.

Builds the per-day (pair, hour) demand surface the L scenario engine
(scenarios_l.py) consumes, from the 2026 L star-slice OD:

  data/raw/od_2026_l_oadata.csv      13.72M rows (star-slice; the 24 L
                                      complexes + the pre-correction BMT-
                                      adjacent ids 26/71/99/231/352; see
                                      src/ingest/jobs/od_2026_l.json)
  data/raw/od_2026_l_supp_oadata.csv 1.75M rows (618/629 anchors; fills the
                                      flows the star-slice missed)

The two files overlap on the 618/629<->L-partner rows (136,646 keys); the
overlap values are bit-identical (verified: max |diff| = 0), and each file
carries a handful of exact duplicate rows (900 / 4 rows — the resumable
puller wrote a few rows twice; within-key ridership nunique = 1), so loading
= concat + dedupe on (date, hour, origin_id, dest_id), keep first.

Per-day rule (the dictionary rule, same as the 8st riders.py):
  per-day(pair, hour, archetype) = sum(ridership in selection) / n_dates
The file is beautifully regular: 10 months x (5 weekday + 2 weekend) weekly
7-day chunks = 70 dates, every date with all 24 hours. So the 8st archetype
names map onto MEASURED 2026 months (no 0.8-1.2 seasonality proxy — the
2026 file carries the real season):
  sem_wd     2026-09 weekdays (5 dates, fall semester)
  break_wd   2026-01 weekdays (5 dates, winter-break mix)
  summer_wd  2026-07 weekdays (5 dates)
  weekend    all 20 Sat+Sun dates in the file

Streams (kind column; the L engine consumes kind == 'L' only):
  'L'     both endpoints among the 24 L complexes (575 pairs; o != d)
  'ctx'   exactly one endpoint an L complex, the other one of the 5
          BMT-adjacent context complexes (26/71/99/231/352) — reported,
          not used in the L welfare (single-line corridor, v1)
  other non-L partners (incl. the 1.6M 618/629-anchored non-L rows) stay in
  the RAW files, not in the demand surface — the v1 L engine needs no
  multi-line demand (the Wolk case is single-line).

SUPER-COMPLEX UPPER BOUND (the Wolk convention, flagged per cell): the 6
merged complexes (601/602/618/621/629/630) aggregate every line at the
physical station; their OD is an UPPER BOUND on L demand. 18 L-only
complexes are clean. A cell gets super_bound = True iff either endpoint is
merged. Wolk used the same station-level OD at 14 St.

Outputs: data/processed/sim_demand_l.csv + sim_demand_l_meta.json
"""
from __future__ import annotations

import json
import os
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OD_MAIN = os.path.join(PROJECT, "data", "raw", "od_2026_l_oadata.csv")
OD_SUPP = os.path.join(PROJECT, "data", "raw", "od_2026_l_supp_oadata.csv")
DEMAND_OUT = os.path.join(PROJECT, "data", "processed", "sim_demand_l.csv")
META_OUT = os.path.join(PROJECT, "data", "processed", "sim_demand_l_meta.json")

USECOLS = ["timestamp", "day_of_week", "hour_of_day",
           "origin_station_complex_id", "origin_station_complex_name",
           "destination_station_complex_id", "destination_station_complex_name",
           "estimated_average_ridership"]

# the 24 L complexes (OD-side scheme — the complex-id trap: see the
# corridor_l.py docstring; the 6 merged are super-complexes)
L_COMPLEXES = {
    "618": ("8 Av / 14 St-8 Av", True),     # 14 St/8 Av (A,C,E,L)
    "601": ("14 St/6 Av", True),            # (1,2,3,L,F,M)
    "602": ("14 St-Union Sq", True),        # (4,5,6,L,N,Q,R,W) super
    "118": ("3 Av", False),                 # L-only
    "119": ("1 Av", False),
    "120": ("Bedford Av", False),
    "629": ("Metropolitan Av/Lorimer St", True),   # (G,L)
    "122": ("Graham Av", False),
    "123": ("Grand St (L)", False),
    "124": ("Montrose Av", False),
    "125": ("Morgan Av", False),
    "126": ("Jefferson St", False),
    "127": ("DeKalb Av (L)", False),
    "630": ("Myrtle-Wyckoff Avs", True),    # (M,L)
    "129": ("Halsey St", False),
    "130": ("Wilson Av", False),
    "131": ("Bushwick Av", False),
    "621": ("Broadway Junction", True),     # (A,C,J,Z,L)
    "133": ("Atlantic Av", False),
    "134": ("Sutter Av", False),
    "135": ("Livonia Av", False),
    "136": ("New Lots Av (L)", False),
    "137": ("East 105 St", False),
    "138": ("Canarsie", False),
}
L_SET = set(L_COMPLEXES)
MERGED = {c for c, (_, m) in L_COMPLEXES.items() if m}

# BMT-adjacent context (kept as a labeled stream; NOT L demand)
BMT_CTX = {"26": "DeKalb Av (BMT)", "71": "8 Av (BMT)", "99": "Lorimer St (BMT)",
           "231": "Bushwick Av (BMT)", "352": "New Lots Av (BMT)"}
CTX_SET = set(BMT_CTX)

ARCHETYPES = ["sem_wd", "break_wd", "summer_wd", "weekend"]
WD_MONTH = {"sem_wd": "2026-09", "break_wd": "2026-01", "summer_wd": "2026-07"}


def log(msg):
    print(f"[riders_l] {msg}", flush=True)


def prep(fn: str) -> pd.DataFrame:
    """Read one OD file, parse time columns, numeric ridership, and dedupe
    exact duplicate rows (puller resume artifacts — verified identical
    values, within-key nunique = 1)."""
    t0 = time.time()
    df = pd.read_csv(fn, usecols=USECOLS, dtype=str)
    ts = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df[ts.notna()]
    df["date"] = ts[ts.notna()].dt.date
    df["dow"] = ts[ts.notna()].dt.dayofweek
    df["r"] = pd.to_numeric(df["estimated_average_ridership"], errors="coerce")
    df = df.dropna(subset=["r"])
    key = pd.MultiIndex.from_arrays([df["date"], df["hour_of_day"],
                                     df["origin_station_complex_id"],
                                     df["destination_station_complex_id"]])
    ndup = int(key.duplicated(keep=False).sum())
    df = df[~key.duplicated(keep="first")]
    base = os.path.basename(fn)
    log(f"  {base}: {len(df):,} rows in {time.time() - t0:.0f}s "
        f"({ndup:,} dup rows dropped)")
    return df


def load_l_od() -> pd.DataFrame:
    log("reading the 2026 L OD files ...")
    main = prep(OD_MAIN)
    supp = prep(OD_SUPP)
    df = pd.concat([main, supp], ignore_index=True)
    # the files overlap on 618/629-anchored rows (values identical —
    # verified); dedupe on the full key
    key = pd.MultiIndex.from_arrays([df["date"], df["hour_of_day"],
                                     df["origin_station_complex_id"],
                                     df["destination_station_complex_id"]])
    df = df[~key.duplicated(keep="first")]
    df = df.rename(columns={
        "origin_station_complex_id": "origin", "destination_station_complex_id": "dest",
        "origin_station_complex_name": "origin_name",
        "destination_station_complex_name": "dest_name"})
    ts = pd.to_datetime(df["timestamp"], errors="coerce")
    df["month"] = ts.dt.strftime("%Y-%m")
    log(f"  combined+deduped: {len(df):,} rows, {df['date'].nunique()} dates "
        f"({df['date'].min()} .. {df['date'].max()})")
    return df


def demand_stream(df: pd.DataFrame) -> pd.DataFrame:
    """Per (archetype, kind, origin, dest, hour) per-day demand."""
    out = []
    for arch in ARCHETYPES:
        if arch == "weekend":
            sel = df[df["dow"] >= 5]
        else:
            sel = df[(df["dow"] < 5) & (df["month"] == WD_MONTH[arch])]
        ndays = int(sel["date"].nunique())
        oL = sel["origin"].isin(L_SET)
        dL = sel["dest"].isin(L_SET)
        oC = sel["origin"].isin(CTX_SET)
        dC = sel["dest"].isin(CTX_SET)
        # kinds: L = both L endpoints; ctx = one L endpoint + the other a
        # BMT-adjacent context complex (L_SET and CTX_SET are disjoint)
        bothL = oL & dL
        ctx = (oL & dC) | (dL & oC)
        kinds = pd.Series(np.where(bothL, "L", np.where(ctx, "ctx", None)),
                          index=sel.index)
        keep = sel[kinds.notna() & ~((sel["origin"] == sel["dest"]))].copy()
        keep["kind"] = kinds[keep.index]
        g = (keep.groupby(["origin", "dest", "origin_name", "dest_name",
                           "kind", "hour_of_day"], observed=True)
             .agg(ridership_sum=("r", "sum")).reset_index())
        g["rides"] = g["ridership_sum"] / ndays
        g = g[g["rides"] > 0]
        g["super_bound"] = (g["origin"].isin(MERGED) | g["dest"].isin(MERGED))
        g["archetype"] = arch
        g = g.rename(columns={"hour_of_day": "hour"})
        g = g[["archetype", "kind", "origin", "dest", "origin_name", "dest_name",
               "hour", "rides", "super_bound"]]
        out.append(g)
        log(f"  {arch} ({ndays} dates): {len(g):,} cells, "
            f"{g['rides'].sum():,.0f} riders/day "
            f"({(g['kind'] == 'L').sum():,} L + {(g['kind'] == 'ctx').sum():,} ctx)")
    tab = pd.concat(out, ignore_index=True)
    log(f"demand: {len(tab):,} cells, {tab['rides'].sum():,.0f} riders/day")
    return tab


def complex_anchors(df: pd.DataFrame) -> dict:
    """Per complex per archetype: per-day boardings + alightings (24 L + 5
    ctx) — the meta sanity block, with the Wolk 11k/3-Av cross-check."""
    cids = L_SET | CTX_SET
    anchors = {}
    for arch in ARCHETYPES:
        if arch == "weekend":
            sel = df[df["dow"] >= 5]
        else:
            sel = df[(df["dow"] < 5) & (df["month"] == WD_MONTH[arch])]
        nd = int(sel["date"].nunique())
        o = (sel[sel["origin"].isin(cids)].groupby("origin")["r"].sum() / nd)
        d = (sel[sel["dest"].isin(cids)].groupby("dest")["r"].sum() / nd)
        tot = (o + d)
        anchors[arch] = {c: round(float(tot.get(c, 0.0)), 0) for c in sorted(cids)}
    return anchors


def hour_profile(df: pd.DataFrame) -> dict:
    """3 Av (118) per-hour boardings+alightings, full-file weekday average —
    the Wolk '1-in-19 riders 5-6 pm' exhibit's input."""
    sel = df[(df["dow"] < 5) & (df["origin"].eq("118") | df["dest"].eq("118"))]
    nd = int(df[df["dow"] < 5]["date"].nunique())
    prof = sel.groupby("hour_of_day")["r"].sum() / nd
    return {int(h): round(float(v), 1) for h, v in prof.items()}


def main():
    t0 = time.time()
    df = load_l_od()
    tab = demand_stream(df)
    anchors = complex_anchors(df)
    profile = hour_profile(df)

    tab = tab.sort_values(["archetype", "kind", "origin", "dest", "hour"])
    os.makedirs(os.path.dirname(DEMAND_OUT), exist_ok=True)
    tab.to_csv(DEMAND_OUT, index=False)
    log(f"wrote {DEMAND_OUT} ({len(tab):,} cells)")

    # names as they appear in the OD file (authoritative for the meta)
    names = {}
    for c, c2 in [("origin", "origin_name"), ("dest", "dest_name")]:
        names.update(df[[c, c2]].drop_duplicates().set_index(c)[c2].to_dict())

    ltab = tab[tab["kind"] == "L"]
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "v1-l-mirror",
        "project": "8th Street — Act Two, Part One: the L mirror (Wolk "
                   "reproduction through the 8st machine)",
        "sources": {
            "od_main": "data/raw/od_2026_l_oadata.csv — the star-slice "
                       "(13.72M rows; pulled with the pre-correction naive "
                       "id set — every L<->L flow present; see "
                       "src/ingest/jobs/od_2026_l.json)",
            "od_supp": "data/raw/od_2026_l_supp_oadata.csv — 618/629 anchors "
                       "(1.75M rows; fills the non-L partner flows the "
                       "star-slice missed)",
            "dedupe": "concat + dedupe on (date, hour, origin_id, dest_id); "
                      "file-internal dup rows are puller resume artifacts "
                      "(identical values, verified) and the inter-file "
                      "overlap (136,646 keys) is bit-identical (verified)",
            "complex_scheme": "see corridor_l.py docstring 'THE COMPLEX-ID "
                              "TRAP' (OD vs entrances numbering)",
        },
        "window": {
            "dates": int(df["date"].nunique()),
            "span": [str(df["date"].min()), str(df["date"].max())],
            "dates_per_month": {m: {"wd": int(sub.loc[sub["dow"] < 5, "date"].nunique()),
                                    "we": int(sub.loc[sub["dow"] >= 5, "date"].nunique())}
                                for m, sub in df.groupby("month")},
            "note": "10 months x (5 wd + 2 we) weekly chunks; every date has "
                    "all 24 hours (verified)",
        },
        "complexes": {
            "L": {c: {"name": names.get(c, L_COMPLEXES[c][0]),
                      "merged": c in MERGED} for c in sorted(L_SET)},
            "ctx_bmt": {c: names.get(c, BMT_CTX[c]) for c in sorted(CTX_SET)},
        },
        "demand_cells": {
            k: {arch: {"cells": int(n), "riders_per_day": round(float(r), 0)}
                for arch, n, r in
                [(a, len(g), g["rides"].sum())
                 for a, g in tab[tab["kind"] == k].groupby("archetype")]}
            for k in ("L", "ctx")},
        "sanity_anchors": {
            "note": "per complex per archetype, per-day boardings+alightings "
                    "from the 2026 OD. Wolk cross-check: 3 Av = 11k board + "
                    "alight (his measured 11,000; the corridor meta's "
                    "full-window mean is 10,976). Super-complex values are "
                    "ALL-LINE upper bounds.",
            "by_archetype": anchors,
            "wolk_3av_check": {a: anchors[a].get("118") for a in ARCHETYPES},
        },
        "3av_hour_profile_wd": profile,
    }
    with open(META_OUT, "w") as f:
        json.dump(meta, f, indent=2, default=str)
    log(f"wrote {META_OUT}")
    log(f"done in {time.time() - t0:.0f}s")
    for c in ["118", "602", "618", "601", "120", "629", "621", "630"]:
        row = "  ".join(f"{a}={anchors[a].get(c, 0):>9,.0f}" for a in ARCHETYPES)
        nm = names.get(c, c)
        log(f"  {c} {nm[:38]:38s} {row}")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    main()
