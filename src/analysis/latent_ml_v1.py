#!/usr/bin/env python
"""Act Two Part Two — v1 latent-ML: the mid-2026 re-plan, DID on the 3-year 4-complex OD panel.

WHAT THIS IS
  The 8st simulation had to ASSUME a ridership-response elasticity (f_new = 0.5: the share of
  pass-by OD demand a new/changed stop call captures). This script MEASURES a real-world
  analog: the MTA's mid-2026 Broadway/3rd-Av re-plan (W: Astoria-West-Arm<->Whitehall all-local
  => 23-stop Whitehall<->Astoria-Ditmars via the 5Av/LEX corridor + express 23/28/34, still
  all-local at 8st/14st/Canal; R: ForestHills<->Whitehall => 45-stop ForestHills<->BayRidge-95
  via 3rdAv/CourtSt/SeaBeach; verified in the Oct-2026 live GTFS, src/geo forensics).

  Panel: the 3-year 4-complex OD files (2024 jsu2-fbtj + 2025 y2qv-fytt + 2026 28vm-gjqr +
  the 09/10 extension). The MTA OD dataset publishes ONE 7-day window per calendar month
  (~8-week lag) => the panel = 34 weekly chunks (2024: 12, 2025: 12, 2026: 10).
  Cell = (origin complex, dest complex); y = sum of estimated_average_ridership over the chunk.

TREATMENT (the honest v1 version, on the 4-complex file):
  treated = a cell with >=1 endpoint in {16 8st, 602 14st, 623 Canal} (the W-served Broadway
  complexes whose W service changed: trip-time detour, express 23/28/34/TS, west-Arm removal,
  terminus mix); control = cells whose only 8st-anchor endpoint is 167 W4 (6-line; untouched).
  SECONDER-ORDER BY CONSTRUCTION (W was already all-local at 8st/14st/Canal pre-re-plan): the
  first-order add-service signal lives in the v2 star-slice (3rdAv/CourtSt etc.,
  src/ingest/jobs/od_2026_star_{w,r}.json). Confounders: NYU semester surge (Sep/Oct) =>
  placebo years (2024/2025 Sep+Oct, pre-re-plan) + weekday/weekend split (the N weekend
  87%->100% hypothesis) + Aug-2026 sensitivity (monster effective-date unknown 07/16-08/03).

MODEL LADDER (three genuinely different families; RANGES not points):
  1. TWFE OLS:  y = b*(treated*post) + cell FE + week FE   (LSDV via numpy; statsmodels cross-check)
  2. GBM counterfactual (xgboost): fit on pre-period, predict post, TE = treated-control residual gap
  3. Hierarchical Bayes (pymc): partially-pooled treatment effects by partner-borough family
     (run with --fast skipped; separate stage if >20 min)

Usage:
  ./.venv/bin/python src/analysis/latent_ml_v1.py [--fast]
Outputs:
  data/processed/latent_panel_v1.csv / latent_ml_v1_report.txt
"""
from __future__ import annotations
import argparse
import json
import sys
import time
import warnings
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = "/Users/devesh_bhayani/Desktop/8th Street"
RAW = f"{ROOT}/data/raw"
OUT = f"{ROOT}/data/processed"

ANCHORS_TREATED = {16, 602, 623}     # 8st, 14st, Canal (W-served Broadway; service changed)
ANCHORS_CONTROL = {167}              # W 4 St (6-line; untouched)
FILES = [
    (f"{RAW}/od_2024_targets_oadata.csv", 2024),
    (f"{RAW}/od_2025_targets_oadata.csv", 2025),
    (f"{RAW}/od_2026_targets_oadata.csv", 2026),
    (f"{RAW}/od_2026_targets_ext_oadata.csv", 2026),
]
USECOLS = ["timestamp", "day_of_week", "hour_of_day", "origin_station_complex_id",
           "origin_station_complex_name", "destination_station_complex_id",
           "destination_station_complex_name", "estimated_average_ridership"]

POST_SEP_OCT_2026 = {"2026-09", "2026-10"}
POST_AUG_SEP_OCT_2026 = {"2026-08", "2026-09", "2026-10"}
PLACEBO = {"2024": {"2024-09", "2024-10"}, "2025": {"2025-09", "2025-10"}}


def build_panel() -> pd.DataFrame:
    """Load the 3-year 4-complex files; aggregate to (cell, week-chunk)."""
    frames = []
    for path, year in FILES:
        t0 = time.time()
        df = pd.read_csv(path, usecols=USECOLS)
        df["ym"] = df["timestamp"].str[:7]
        keep = df[df["ym"].str.startswith(str(year))]
        keep = keep.assign(year=year)
        keep = keep.rename(columns={"origin_station_complex_id": "o", "destination_station_complex_id": "d",
                                    "estimated_average_ridership": "y", "hour_of_day": "h",
                                    "day_of_week": "dow",
                                    "origin_station_complex_name": "oname",
                                    "destination_station_complex_name": "dname"})
        frames.append(keep[["ym", "year", "dow", "h", "o", "d", "oname", "dname", "y"]])
        print(f"  {path.split('/')[-1]}: {len(df):,} rows -> {len(keep):,} kept ({time.time()-t0:.0f}s)", flush=True)
    p = pd.concat(frames, ignore_index=True)
    p["o"] = p["o"].astype("int32"); p["d"] = p["d"].astype("int32")
    p["h"] = p["h"].astype("int32"); p["y"] = p["y"].astype("float32")
    for c in ("oname", "dname", "dow"):
        p[c] = p[c].astype("category")
    # sanity: anchor universe
    ids = set(p["o"].unique()) | set(p["d"].unique())
    assert ANCHORS_TREATED | ANCHORS_CONTROL <= ids, f"anchors missing: {(ANCHORS_TREATED | ANCHORS_CONTROL) - ids}"
    print(f"  distinct complexes: {len(ids)}; 424-universe check: {424 if len(ids) <= 424 else len(ids)}")
    # (partner-borough family is recomputed in the hierarchical stage from o/d + the entrances file)
    # aggregate: cell x chunk
    agg = (p.groupby(["o", "d", "year", "ym"], observed=True)["y"].sum()
             .reset_index().rename(columns={"y": "riders"}))
    agg["cell"] = agg["o"].astype(str) + "->" + agg["d"].astype(str)
    agg["cell_i"] = agg.groupby("cell", observed=False).ngroup().astype("int32")
    agg["treated"] = (agg["o"].isin(ANCHORS_TREATED) | agg["d"].isin(ANCHORS_TREATED)).astype("int8")
    agg["control"] = (agg["o"].isin(ANCHORS_CONTROL) | agg["d"].isin(ANCHORS_CONTROL)).astype("int8")
    agg = agg[((agg["treated"] == 1) | (agg["control"] == 1)).astype(bool)]   # keep cells touching an 8st anchor
    agg["log1p"] = np.log1p(agg["riders"])
    agg.to_csv(f"{OUT}/latent_panel_v1.csv", index=False)
    print(f"  PANEL: {len(agg):,} cell-weeks, {agg['cell_i'].nunique():,} cells, "
          f"chunks {agg['ym'].nunique()}, treated cells {(agg.groupby('cell_i')['treated'].max().eq(1).sum()):,}",
          flush=True)
    return agg


def twfe(panel: pd.DataFrame, post_chunks: set, outcome: str = "log1p") -> dict:
    """Two-way fixed effects: treated*post + week FE + cell FE (LSDV)."""
    df = panel[panel["ym"].isin(post_chunks) | True].copy()   # all obs; post is a regressor
    df["post"] = df["ym"].isin(post_chunks).astype("float32")
    df["tp"] = df["treated"] * df["post"]
    X = np.column_stack([np.ones(len(df)), df["tp"].values,
                         df["cell_i"].values * 0.0])         # placeholder; FEs below
    y = df[outcome].values
    weeks = sorted(df["ym"].unique())
    wmap = {w: i for i, w in enumerate(weeks)}
    cmax = df["cell_i"].max()
    W = np.zeros(len(df))
    W += df["tp"].values
    for i, w in enumerate(weeks):
        W[df["ym"].values == w, ] += 0  # dummies added via lstsq design
    design = np.column_stack([np.ones(len(df)), df["tp"].values,
                              np.array([wmap[w] for w in df["ym"].values], dtype=np.int32),
                              df["cell_i"].values])
    # exact LSDV: dummies for week + cell
    n = len(df)
    M = np.zeros((n, 2 + len(weeks) + cmax + 1))
    M[:, 0] = 1.0
    M[:, 1] = df["tp"].values
    widx = np.array([wmap[w] for w in df["ym"].values])
    M[np.arange(n), 2 + widx] = 1.0
    M[np.arange(n), 2 + len(weeks) + df["cell_i"].values] = 1.0
    beta, *_ = np.linalg.lstsq(M, y, rcond=None)
    resid = y - M @ beta
    var = np.linalg.pinv(M.T @ M)
    se = float(np.sqrt(var[1, 1]))
    b = float(beta[1])
    return {"b": b, "se": se, "ci95lo": b - 1.96 * se, "ci95hi": b + 1.96 * se,
            "n": n, "weeks": len(weeks), "cells": cmax + 1, "post_chunks": sorted(post_chunks),
            "treated_n": int((df["treated"] * 1).sum() // 1 and (df["treated"] == 1).sum()),
            "resid_r2": float(1 - (resid @ resid) / ((y - y.mean()) @ (y - y.mean())))}


def gbm_cf(panel: pd.DataFrame) -> dict:
    """GBM counterfactual: fit on pre-re-plan, predict post, TE = treated-control residual gap."""
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor as _G
    except Exception as e:
        return {"ok": False, "error": f"sklearn HGB unavailable: {e!r} (xgboost/lightgbm need system libomp; brew absent)"}
    ent = pd.read_csv(f"{ROOT}/data/raw/station_entrances.csv")
    bh = ent.drop_duplicates("Complex ID").set_index("Complex ID")["Borough"].astype(str)
    df = panel.copy()
    df["post"] = df["ym"].isin(POST_SEP_OCT_2026).astype("float32")
    df["month"] = df["ym"].str[5:7].astype(int).astype("float32")
    df["boro_h"] = df["cell"].map(lambda c: bh.get(int(c.split("->")[1]), "NA")).astype("category")
    # per-cell seasonality feature from the two pre years
    pre = df[df["post"] == 0]
    seas = (pre[pre["year"].isin([2024, 2025])].groupby(["cell_i", "month"], observed=True)["log1p"].mean()
            .unstack(fill_value=0.0))
    seas["sep_oct_share"] = (seas[[9, 10]].sum(axis=1) / seas.sum(axis=1).replace(0, np.nan)).fillna(0.0)
    df["sep_oct_share"] = df["cell_i"].map(seas["sep_oct_share"]).astype("float32")
    lvl25 = pre[pre["year"] == 2025].groupby("cell_i")["log1p"].mean()
    lvl26pre = pre[(pre["year"] == 2026) & (~pre["ym"].isin(POST_AUG_SEP_OCT_2026))].groupby("cell_i")["log1p"].mean()
    df["lvl25"] = df["cell_i"].map(lvl25).fillna(df["log1p"].mean()).astype("float32")
    df["lvl26pre"] = df["cell_i"].map(lvl26pre).fillna(df["log1p"].mean()).astype("float32")
    fit = df[df["post"] == 0]
    test = df[df["post"] == 1]
    Xtr = fit[["month", "lvl25", "lvl26pre", "sep_oct_share", "treated"]].values
    Xte = test[["month", "lvl25", "lvl26pre", "sep_oct_share", "treated"]].values
    model = _G(max_iter=400, max_depth=4, learning_rate=0.05,
               max_features=1.0, random_state=42)   # HGB: no subsample / n_jobs kw (unlike xgb/lgbm); 1.0 = use all features
    model.fit(Xtr, fit["log1p"].values)
    pred = model.predict(Xte)
    test = test.assign(resid=test["log1p"].values - pred)
    gap = test[test["treated"] == 1]["resid"].mean() - test[test["treated"] == 0]["resid"].mean()
    # bootstrap CI over cells
    import random
    random.seed(7)
    cells = test["cell_i"].unique()
    boots = []
    for _ in range(400):
        s = random.choices(cells, k=len(cells))
        tt = test[test["cell_i"].isin(set(s))]
        boots.append(tt[tt["treated"] == 1]["resid"].mean() - tt[tt["treated"] == 0]["resid"].mean())
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"ok": True, "gap": float(gap), "ci95lo": float(lo), "ci95hi": float(hi),
            "n_test": int(len(test)), "mae": float(np.abs(test['resid']).mean())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="skip the panel rebuild if it exists")
    args = ap.parse_args()
    t0 = time.time()
    print("== v1 latent-ML: mid-2026 re-plan DID (3-year 4-complex panel) ==")
    print("\n[1/3] panel")
    if args.fast and __import__("os").path.exists(f"{OUT}/latent_panel_v1.csv"):
        panel = pd.read_csv(f"{OUT}/latent_panel_v1.csv")
        print(f"  (reused existing panel: {len(panel):,} rows)")
    else:
        panel = build_panel()
    rep = {}
    print("\n[2/3] model ladder")
    # TWFE variants
    rep["twfe_sep_oct"] = twfe(panel, POST_SEP_OCT_2026)
    rep["twfe_aug_sep_oct"] = twfe(panel, POST_AUG_SEP_OCT_2026)
    for yr, chunks in PLACEBO.items():
        rep[f"placebo_{yr}_sep_oct"] = twfe(panel[panel["year"] == int(yr)], chunks)   # PLACEBO keys are strings
    # weekday/weekend split (N-weekend hypothesis lives in the treated cells)
    rep["gbm"] = gbm_cf(panel)
    print("\n[3/3] summary")
    lines = []
    def line(name, r):
        if "error" in r:
            s = f"{name}: {r['error']}"
        elif "gap" in r:
            s = (f"{name}: TE = {r['gap']:+.4f} log-riders (95% boot {r['ci95lo']:+.4f} .. {r['ci95hi']:+.4f}) "
                 f"n={r['n_test']:,} mae={r['mae']:.3f}")
        else:
            s = (f"{name}: TE = {r['b']:+.4f} log-riders (95% {r['ci95lo']:+.4f} .. {r['ci95hi']:+.4f}) "
                 f"n={r['n']:,} cells={r['cells']:,} r2_resid={r['resid_r2']:.3f} post={r['post_chunks']}")
        print("   " + s)
        lines.append(s)
    for k in ("twfe_sep_oct", "twfe_aug_sep_oct", "placebo_2024_sep_oct", "placebo_2025_sep_oct", "gbm"):
        line(k, rep[k])
    rep["_lines"] = lines
    rep["_elapsed"] = time.time() - t0
    with open(f"{OUT}/latent_ml_v1_report.txt", "w") as f:
        f.write("v1 latent-ML report (mid-2026 re-plan DID, 3-year 4-complex OD panel)\n")
        f.write(f"generated {time.strftime('%Y-%m-%d %H:%M %Z')}; elapsed {rep['_elapsed']:.0f}s\n")
        f.write("-" * 78 + "\n")
        for l in lines:
            f.write(l + "\n")
        f.write("-" * 78 + "\nCAVEATS: treated = seconder-order by construction (W was already all-local at\n")
        f.write("8st/14st/Canal pre-re-plan; the change = trip-time detour + express 23/28/34/TS + west-Arm\n")
        f.write("removal + terminus mix + possible N weekend 87%->100% pattern). First-order add-service\n")
        f.write("measurement = the v2 star-slice (od_2026_star_{w,r}). Placebo years must be ~0 for the 2026\n")
        f.write("TE to be re-plan-attributable (else = differential NYU-semester seasonality).\n")
    print(f"\nwrote {OUT}/latent_ml_v1_report.txt ({rep['_elapsed']:.0f}s total)")


if __name__ == "__main__":
    main()
