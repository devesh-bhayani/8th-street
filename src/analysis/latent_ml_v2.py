#!/usr/bin/env python
"""Act Two Part Two — v2 latent-ML: FIRST-ORDER add-service DID on the mid-2026 re-plan star-slice.

!! CORRECTION 2026-12-04 (PLAN section 8.12) — READ FIRST
  The "mid-2026 re-plan" below was a misidentification. The MTA's published schedules show the
  W serving every W-"treated" station, the R serving every R-"treated" station, and W trips
  running to 86 St (79) in every month of 2025 and 2026 (analysis/service_continuity.py); the
  "44-stop" W is the W's long-standing rush-hour Brooklyn run and the 45-stop R is the regular
  R. Every estimate this script produces is therefore a comparison between stations whose W/R
  service did NOT change — a placebo comparison, not an add-service elasticity. The owner rule
  is disabled (TREATMENT_IS_SERVICE_CHANGE = False), and the cell-clustered CIs understate
  station-level uncertainty (analysis/placebo_in_space.py: 81% of no-treatment stations would
  be called significant). The code and verification protocol remain reusable for a REAL
  service change, with station-level (placebo-in-space) inference.

WHAT THIS IS
  v1 measured the re-plan's SECONDER-ORDER effect at 8 St/14 St/Canal (stops the W was ALREADY
  serving — its change = trip times + the express 23/28/34 Herald-Sq detour + terminus mix,
  not the stop). v2 measures the FIRST-ORDER add-service response at the stops the re-plan
  ACTUALLY CHANGED (the star-slice pulls, od_2026_star_{w,r} + the od_2025_star_{w,r} twins):
    W (eff. ~2026-07/16): 24-stop west-Astoria-Arm<->Whitehall all-local  =>  23-stop
        Whitehall<->Astoria-Ditmars via 5Av/LEX + express 23/28/34-Herald Sq + Times Sq +
        Lex-59 (Oct-2026 live GTFS: 97.2% of trips; still all-local at 8 St/14 St/Canal).
    R: 30-stop Forest Hills<->Whitehall via 5Av-LEX  =>  45-stop Forest Hills<->Bay Ridge-95
        via 3rd Av/Court St/Sea Beach (80% of trips); 620 Borough Hall = the only PURE add.
  Panel: cell (origin complex, dest complex) x 10 monthly 7-day chunks (the dataset mechanism:
  ONE 7-day window per calendar month, first Monday-anchored week) x year; outcome =
  log1p(sum riders); FEs = cell + chunk. A weekday-only variant (5-day chunks) is carried in
  the same panel for the fall-semester robustness row.

CLASSIFICATION (per side; the pull's anchor list, decided HERE — classification happens in v2,
not the pull):
  W-treated 13 {1,2,4,5,6,8,9,10,13,14,607,611,613}
  W-removed  1 {79 86 St(N) — the west-Arm terminus; reported as its OWN consistency arm}
  W-control 13 {3,16,17,20,22,167,318,329,461,602,623,624,635}   (607/611/613 NOT in control)
  R-treated 16 {26,28,30..39,608,617,620,636}
  R-control 19 {261,263,269,270,271,272,16,17,20,22,623,635,602,167,79,158,311,397,476}
  A cell is TREATED if >=1 endpoint is treated; CONTROL if >=1 endpoint is control and none
  treated; the W-removed arm = cells touching 79 while touching no treated and no control stop.
  607/611/613 exist ONLY in the W file (dual-listed in the job; treated for W, absent from R).
  Cross-side POOLED = concat(W rows, R rows) + dedupe on (date,hour,o,d) keep-first (the shared
  control complexes appear in both files); treated = W-treated | R-treated; control = the union
  of the two control sets minus treated (79: W-removed AND R-control => pooled CONTROL).

OWNER DECISION RULE (2026-11-29, owner-verbatim) — applied to B1 {607 34 St-Herald, 611 Times
Sq, 613 Lex-59} = the "extra line pattern at an ALREADY-SERVED mid-corridor stop" bucket = THE
8st analog (primary), plus the pooled treated-vs-control (secondary):
  <= 10%  -> drop the ~$31M/yr G (latent-demand) bound; the 8st case lives or dies on the
             5-6 min/day time savings vs the delay to through-riders.
  10-25%  -> f_new = 0.5 is an AGGRESSIVE ceiling; scale G down proportionally; combine
             modest induced demand with the time savings.
  >= 25%  -> G stands as a realistic bound; the latent-demand case is a clear "yes".
  (Owner intuition: "riders there already have alternatives, so I'd expect more mode-shifting
  than massive net-new demand.")  Bands are applied to the measured % change = expm1(TE-log1p);
  a NEGATIVE measured change falls in band 1 (no net-new demand).

SPEC SET (per year; the re-plan effective ~2026-07/16 — the Jul chunk (07/06-12) is pre if
eff >= 07/16, straddles if eff is later; the main spec is safe under every candidate date):
  main        post = {Sep, Oct}  vs pre = all other chunks
  sens_aug    post = {Aug, Sep, Oct}
  sens_jul    post = {Jul..Oct}
  fake_post   post = {May, Jun}  vs pre = {Jan..Apr}  (RESTRICTED sample — within-year pre-window,
              so no re-plan chunk can leak into the FEs)
  fake_treat  controls-as-treated, main spec
  wd          weekday-only 5-day chunks, main spec (the fall-semester surge lives in these)
  2025 twin   the SAME specs on the od_2025_star files (NO re-plan in 2025 -> must land ~0;
              the clean same-anchors attribution control)

MODEL LADDER (ranges, not points):
  1. TWFE via Frisch-Waugh alternating demeaning (exact 2-way FE residuals; coefficient =
     residual-on-residual; SEs: naive + cell-cluster-robust — the cluster is the honest one).
  2. sklearn HistGradientBoostingRegressor counterfactual (fit on pre, predict post,
     treated-control residual gap, 400-iter cell bootstrap).
  (The pymc hier stage is deferred to the fully-verified pooled W+R+2025 panel.)

Files absent or not fully pulled => that section renders PENDING; the script is re-runnable
(as a file) as each lands.  Usage:
  ./.venv/bin/python src/analysis/latent_ml_v2.py [--fast] [--sides w,r] [--no-hgb]
Outputs:
  data/processed/latent_panel_v2_{w,r,pooled}.csv (+ the wd aggregate inside each)
  data/processed/latent_ml_v2_report.txt
"""
from __future__ import annotations
import argparse
import json
import os
import random
import time
import warnings
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = "/Users/devesh_bhayani/Desktop/8th Street"
RAW = f"{ROOT}/data/raw"
OUT = f"{ROOT}/data/processed"

# PLAN 8.12: the "treated" stations had no W/R service change, so the owner's 3-band rule has
# no valid input. Flip only for a verified service change (check it month by month in ONE source).
TREATMENT_IS_SERVICE_CHANGE = False

USECOLS = ["timestamp", "day_of_week", "hour_of_day", "origin_station_complex_id",
           "origin_station_complex_name", "destination_station_complex_id",
           "destination_station_complex_name", "estimated_average_ridership"]
WD = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"}

W_TREATED = {1, 2, 4, 5, 6, 8, 9, 10, 13, 14, 607, 611, 613}
W_REMOVED = {79}
W_CONTROL = {3, 16, 17, 20, 22, 167, 318, 329, 461, 602, 623, 624, 635}
R_TREATED = {26, 28, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 608, 617, 620, 636}
R_CONTROL = {261, 263, 269, 270, 271, 272, 16, 17, 20, 22, 623, 635, 602, 167, 79, 158, 311, 397, 476}

SIDES = {
    "w": dict(
        file2026=f"{RAW}/od_2026_star_w_oadata.csv", file2025=f"{RAW}/od_2025_star_w_oadata.csv",
        state2026=f"{RAW}/od_2026_star_w_oadata.state.json", state2025=f"{RAW}/od_2025_star_w_oadata.state.json",
        treated=W_TREATED, removed=W_REMOVED, control=W_CONTROL,
        buckets={
            "B1": {607, 611, 613},
            "B2": {4, 5, 6, 8, 9, 10, 13, 14},
            "B3": {1, 2},
            "removed": W_REMOVED,
            "pooled": W_TREATED,
        },
        bucket_label={"B1": "B1 mid-corridor adds = THE 8st analog", "B2": "B2 W corridor adds",
                       "B3": "B3 east-arm ends", "removed": "W-removed arm (79, consistency)",
                       "pooled": "pooled W-treated"},
        rule_buckets={"B1", "pooled"},
    ),
    "r": dict(
        file2026=f"{RAW}/od_2026_star_r_oadata.csv", file2025=f"{RAW}/od_2025_star_r_oadata.csv",
        state2026=f"{RAW}/od_2026_star_r_oadata.state.json", state2025=f"{RAW}/od_2025_star_r_oadata.state.json",
        treated=R_TREATED, removed=set(), control=R_CONTROL,
        buckets={
            "B4": R_TREATED,
            "B5": {620},
            "pooled": R_TREATED,
        },
        bucket_label={"B4": "B4 R tail (16 stops)", "B5": "B5 pure add (Borough Hall)",
                       "pooled": "pooled R-treated (= B4)"},
        rule_buckets=set(),   # the owner rule is a MID-CORRIDOR-add rule; R tail = re-route, reported, not ruled
    ),
}
POOLED = dict(
    treated=W_TREATED | R_TREATED, removed=W_REMOVED, control=(W_CONTROL | R_CONTROL) - (W_TREATED | R_TREATED),
    buckets={"B1": {607, 611, 613}, "pooled": W_TREATED | R_TREATED, "B5": {620}},
    bucket_label={"B1": "B1 mid-corridor adds = THE 8st analog", "pooled": "pooled W+R treated",
                   "B5": "B5 pure add (Borough Hall)"},
    rule_buckets={"B1", "pooled"},
)
MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
YMS = lambda y: {f"{y:04d}-{m:02d}" for m in MONTHS}
SPEC_MAIN = {"post": {"2026-09", "2026-10"}, "pre": None}
SPEC_SENS_AUG = {"post": {"2026-08", "2026-09", "2026-10"}, "pre": None}
SPEC_SENS_JUL = {"post": {f"2026-{m:02d}" for m in (7, 8, 9, 10)}, "pre": None}
SPEC_FAKE_POST = {"post": {"2026-05", "2026-06"},
                  "pre": {f"2026-{m:02d}" for m in (1, 2, 3, 4)}}
SPECS = [("main", SPEC_MAIN), ("sens_aug", SPEC_SENS_AUG), ("sens_jul", SPEC_SENS_JUL),
         ("fake_post", SPEC_FAKE_POST)]
FULL_BATTERY = {"main", "fake_post"}   # all buckets; sens rows run B1/pooled/removed only


def file_gate(spec: dict, year: int) -> tuple[bool, str]:
    """Complete = the puller's state covers months 1-10 (presence) AND the file exists.
    In-file month coverage is re-checked after the full load (a short-page scar would show
    up there); a failed gate => the section renders PENDING."""
    state, f = spec[f"state{year}"], spec[f"file{year}"]
    if not os.path.exists(f):
        return False, "file absent (pull not landed)"
    try:
        done = set(json.load(open(state)).get("done", {}))
    except Exception as e:
        return False, f"state unreadable ({e!r})"
    need = {str(m) for m in MONTHS}
    if not need <= done:
        miss = sorted(int(m) for m in (need - done))
        return False, f"state done={sorted(int(m) for m in done)} (missing months {miss})"
    return True, "complete"


def load_raw(path: str) -> pd.DataFrame:
    """One-shot load + dedupe (keep-first on date|hour|o|d — the delimited key, gotcha #16).
    1.8 GB => a few GB in RAM (512 GB box; the 13.7M-row L read proved the pattern)."""
    t0 = time.time()
    df = pd.read_csv(path, usecols=USECOLS,
                     dtype={"hour_of_day": "int16",
                            "origin_station_complex_id": "int32",
                            "destination_station_complex_id": "int32",
                            "estimated_average_ridership": "float64"})
    df = df.rename(columns={"origin_station_complex_id": "o", "destination_station_complex_id": "d",
                            "estimated_average_ridership": "y", "day_of_week": "dow",
                            "origin_station_complex_name": "oname",
                            "destination_station_complex_name": "dname"})
    df["timestamp"] = df["timestamp"].astype("category")
    df["dow"] = df["dow"].astype("category")
    df["oname"] = df["oname"].astype("category")
    df["dname"] = df["dname"].astype("category")
    df["ym"] = df["timestamp"].str[:7]
    df["date"] = df["timestamp"].str[:10]
    df["wd"] = df["dow"].isin(WD).astype("int8")
    n0 = len(df)
    key = df["date"].str.cat([df["hour_of_day"].astype(str), df["o"].astype(str),
                              df["d"].astype(str)], sep="|")
    ndup = int(n0 - key.nunique())
    df = df.drop_duplicates(subset=["date", "hour_of_day", "o", "d"], keep="first")
    df = df.reset_index(drop=True)
    print(f"  load {os.path.basename(path)}: {n0:,} rows -> {len(df):,} after dedupe ({ndup} exact-dup, "
          f"{100*ndup/max(n0,1):.4f}%) in {time.time()-t0:.0f}s", flush=True)
    return df


def classify(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    o_t, d_t = df["o"].isin(spec["treated"]), df["d"].isin(spec["treated"])
    o_c, d_c = df["o"].isin(spec["control"]), df["d"].isin(spec["control"])
    o_r, d_r = df["o"].isin(spec["removed"]), df["d"].isin(spec["removed"])
    treated = (o_t | d_t).astype("int8")
    control = ((o_c | d_c) & ~treated.astype(bool)).astype("int8")
    removed = ((o_r | d_r) & ~treated.astype(bool) & ~control.astype(bool)).astype("int8")
    return df.assign(treated=treated, control=control, removed=removed)


def build_panel(df: pd.DataFrame, spec: dict, year: int) -> pd.DataFrame:
    """cell x chunk aggregate. Carries TWO aggregate variants in one frame (var: 1 = full
    7-day chunk, 0 = weekday-only 5-day subset): outcome log1p (full) / log1p_wd (wd)."""
    df = classify(df, spec)
    df["cell"] = df["o"].astype(str) + "->" + df["d"].astype(str)
    tot = df.groupby(["o", "d", "ym"], observed=True)["y"].sum().reset_index(name="riders")
    wd = (df[df["wd"] == 1].groupby(["o", "d", "ym"], observed=True)["y"].sum()
           .reset_index(name="rwd"))
    tot = tot.merge(wd, on=["o", "d", "ym"], how="left").fillna({"rwd": 0.0})
    tot["year"] = year
    tot["log1p"] = np.log1p(tot["riders"])
    tot["log1p_wd"] = np.log1p(tot["rwd"])
    tot["cell"] = tot["o"].astype(str) + "->" + tot["d"].astype(str)
    tot["cell_i"] = tot.groupby(["o", "d"], observed=False).ngroup().astype("int32")
    st = df.groupby("cell", observed=False).agg(treated=("treated", "max"),
                                                control=("control", "max"),
                                                removed=("removed", "max"))
    tot = tot.merge(st, on="cell", how="left")
    for bkey, bset in spec["buckets"].items():
        tot[f"b_{bkey}"] = (tot["o"].isin(bset) | tot["d"].isin(bset)).astype("int8")
    full = tot.copy()
    full["var"] = 1
    wvar = full[full["rwd"] > 0].copy()
    wvar["var"] = 0
    panel = pd.concat([full, wvar], ignore_index=True)
    return panel[["o", "d", "ym", "year", "riders", "rwd", "log1p", "log1p_wd",
                  "cell", "cell_i", "treated", "control", "removed", "var",
                  *tot.columns[tot.columns.str.startswith("b_")]]]


def _demeans(x: np.ndarray, cell_i: np.ndarray, ch_i: np.ndarray,
             cnt_c: np.ndarray, cnt_k: np.ndarray, tol_base: float,
             max_rounds: int = 3000) -> tuple[np.ndarray, int, bool]:
    """Frisch-Waugh: the exact 2-way FE residual = the fixed point of alternating within-group
    demeaning (converges; single-observation groups zero out, as they must). Returns
    (residual, rounds_used, converged)."""
    x = x.copy()
    prev = None
    rounds = 0
    for rounds in range(1, max_rounds + 1):
        sx = np.bincount(cell_i, weights=x)
        x = x - sx[cell_i] / np.maximum(cnt_c, 1)[cell_i]
        sx = np.bincount(ch_i, weights=x)
        x = x - sx[ch_i] / np.maximum(cnt_k, 1)[ch_i]
        if prev is not None and np.sqrt(np.mean((x - prev) ** 2)) < tol_base:
            return x, rounds, True
        prev = x
    return x, rounds, False


def twfe_fwl(panel: pd.DataFrame, tmask: pd.Series, post: set, pre: set | None,
             sub: pd.Series | None = None) -> dict:
    """Two-way FE DID (cell + chunk) on the panel's FULL-variant rows. tmask: bool Series
    aligned to panel.index (a bucket's endpoint membership). pre=None => all non-post chunks.
    sub: optional row restriction applied first (e.g. the control-only fake-treatment placebo)."""
    p = panel[panel["var"] == 1]
    if sub is not None:
        p = p[sub.loc[p.index]]
    if pre is not None:
        p = p[p["ym"].isin(post | pre)]
    else:
        p = p[~p["ym"].isin(post) | p["ym"].isin(post)]   # all chunks; post is a regressor
    tmask = tmask.loc[p.index]
    n = len(p)
    if n < 100:
        return {"ok": False, "error": f"panel too small (n={n})"}
    y = p["log1p"].values
    cell_i = p["cell_i"].values.astype(np.int64)
    yms = sorted(p["ym"].unique())
    cmap = {w: i for i, w in enumerate(yms)}
    ch_i = np.array([cmap[w] for w in p["ym"].values], dtype=np.int64)
    nc, nk = int(cell_i.max()) + 1, len(yms)
    tol = 1e-8 * max(1.0, float(np.sqrt(np.mean(y ** 2))))
    r_y, ry_r, ry_ok = _demeans(y, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol)
    tp = (tmask.values * p["ym"].isin(post).values.astype("float64"))
    r_tp, rtp_r, rtp_ok = _demeans(tp, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol)
    s_tp = float(r_tp @ r_tp)
    if s_tp < 1e-6:
        return {"ok": False, "error": "degenerate treated*post (no variation)"}
    b = float(r_tp @ r_y / s_tp)
    # convergence self-check: if either demeaning hit the round cap, re-estimate at 100x tighter
    # tolerance and flag any material movement (honest guard against a slow 2-way fixed point).
    conv_flag = ""
    if not (ry_ok and rtp_ok):
        r_y2, _, _ = _demeans(y, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol / 100)
        r_tp2, _, _ = _demeans(tp, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol / 100)
        s_tp2 = float(r_tp2 @ r_tp2)
        b2 = float(r_tp2 @ r_y2 / s_tp2) if s_tp2 > 1e-6 else b
        if abs(b2 - b) > 1e-4:
            conv_flag = f"  [CONV-FLAG: b moved {b2-b:+.5f} under tighter tolerance — treat as range]"
            b, r_y, r_tp, s_tp = b2, r_y2, r_tp2, s_tp2
    e = r_y - b * r_tp
    n_cells = int(np.unique(cell_i).size)
    se_naive = float(np.sqrt((e @ e / max(n - nc - nk, 1)) / s_tp))
    sc = np.bincount(cell_i, weights=r_tp * e)
    G = n_cells
    se_clust = float(np.sqrt((sc @ sc) / (s_tp * s_tp) * (G / max(G - 1, 1))))
    return {"ok": True, "b": b, "pct": float(np.expm1(b)),
            "se_naive": se_naive, "se_clust": se_clust,
            "ci95lo": b - 1.96 * se_naive, "ci95hi": b + 1.96 * se_naive,
            "ci95lo_c": b - 1.96 * se_clust, "ci95hi_c": b + 1.96 * se_clust,
            "n": n, "cells": n_cells, "chunks": nk, "post": sorted(post),
            "pre": sorted(pre) if pre is not None else "all-but-post",
            "conv": f"rounds {ry_r}/{rtp_r}" + conv_flag}


def twfe_wd(panel: pd.DataFrame, tmask: pd.Series, post: set, pre: set | None,
            sub: pd.Series | None = None) -> dict:
    """Weekday-only (5-day chunk) TWFE on the wd variant: y = log1p_wd. The fall-semester
    surge + the re-plan both live in weekday flow — the attribution instrument for B1."""
    p = panel[panel["var"] == 0]
    if pre is not None:
        p = p[p["ym"].isin(post | pre)]
    if sub is not None:
        p = p[sub.loc[p.index]]
    tmask = tmask.loc[p.index]
    n = len(p)
    if n < 100:
        return {"ok": False, "error": f"wd panel too small (n={n})"}
    y = p["log1p_wd"].values
    cell_i = p["cell_i"].values.astype(np.int64)
    yms = sorted(p["ym"].unique())
    cmap = {w: i for i, w in enumerate(yms)}
    ch_i = np.array([cmap[w] for w in p["ym"].values], dtype=np.int64)
    nc, nk = int(cell_i.max()) + 1, len(yms)
    tol = 1e-8 * max(1.0, float(np.sqrt(np.mean(y ** 2))))
    r_y, ry_r, ry_ok = _demeans(y, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol)
    tp = (tmask.values * p["ym"].isin(post).values.astype("float64"))
    r_tp, rtp_r, rtp_ok = _demeans(tp, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol)
    s_tp = float(r_tp @ r_tp)
    if s_tp < 1e-6:
        return {"ok": False, "error": "degenerate"}
    b = float(r_tp @ r_y / s_tp)
    conv_flag = ""
    if not (ry_ok and rtp_ok):
        r_y2, _, _ = _demeans(y, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol / 100)
        r_tp2, _, _ = _demeans(tp, cell_i, ch_i, np.bincount(cell_i), np.bincount(ch_i), tol / 100)
        s_tp2 = float(r_tp2 @ r_tp2)
        b2 = float(r_tp2 @ r_y2 / s_tp2) if s_tp2 > 1e-6 else b
        if abs(b2 - b) > 1e-4:
            conv_flag = f"  [CONV-FLAG: b moved {b2-b:+.5f} under tighter tolerance]"
            b, r_y, r_tp, s_tp = b2, r_y2, r_tp2, s_tp2
    e = r_y - b * r_tp
    n_cells = int(np.unique(cell_i).size)
    se_naive = float(np.sqrt((e @ e / max(n - nc - nk, 1)) / s_tp))
    sc = np.bincount(cell_i, weights=r_tp * e)
    G = n_cells
    se_clust = float(np.sqrt((sc @ sc) / (s_tp * s_tp) * (G / max(G - 1, 1))))
    return {"ok": True, "b": b, "pct": float(np.expm1(b)),
            "se_naive": se_naive, "se_clust": se_clust,
            "ci95lo": b - 1.96 * se_naive, "ci95hi": b + 1.96 * se_naive,
            "ci95lo_c": b - 1.96 * se_clust, "ci95hi_c": b + 1.96 * se_clust,
            "n": n, "cells": n_cells, "chunks": nk, "post": sorted(post),
            "pre": sorted(pre) if pre is not None else "all-but-post",
            "conv": f"rounds {ry_r}/{rtp_r}" + conv_flag}


def hgb_cf(panel_full: pd.DataFrame, tmask: pd.Series, post: set, nboot: int = 400) -> dict:
    """HGB counterfactual: fit on the pre chunks, predict post, TE = treated-control residual
    gap, 400-iter cell bootstrap (v1's ladder step 2, adapted to the single-year panel)."""
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor
    except Exception as e:
        return {"ok": False, "error": f"HGB unavailable: {e!r}"}
    df = panel_full[panel_full["var"] == 1].copy()
    df["month_i"] = df["ym"].str[5:7].astype(int).astype("float32")
    df["post"] = df["ym"].isin(post).astype("float32")
    df["treated"] = tmask.loc[df.index].astype("float32")
    lvl = df[df["post"] == 0].groupby("cell_i")["log1p"].mean()
    df["lvl_pre"] = df["cell_i"].map(lvl).fillna(df["log1p"].mean()).astype("float32")
    fit = df[df["post"] == 0]
    test = df[df["post"] == 1]
    if len(fit) < 1000 or len(test) < 200:
        return {"ok": False, "error": f"pre/post too small for HGB ({len(fit)}/{len(test)})"}
    X = ["month_i", "lvl_pre"]
    model = HistGradientBoostingRegressor(max_iter=400, max_depth=4, learning_rate=0.05,
                                          max_features=1.0, random_state=42)
    model.fit(fit[X].values, fit["log1p"].values)
    test = test.assign(resid=test["log1p"].values - model.predict(test[X].values))
    gap = float(test[test["treated"] == 1]["resid"].mean() - test[test["treated"] == 0]["resid"].mean())
    random.seed(7)
    cells = test["cell_i"].unique()
    boots = []
    for _ in range(nboot):
        s = set(random.choices(cells, k=len(cells)))
        tt = test[test["cell_i"].isin(s)]
        if len(tt[tt["treated"] == 1]) == 0 or len(tt[tt["treated"] == 0]) == 0:
            continue
        boots.append(tt[tt["treated"] == 1]["resid"].mean() - tt[tt["treated"] == 0]["resid"].mean())
    if not boots:
        return {"ok": False, "error": "bootstrap degenerate"}
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"ok": True, "gap": gap, "pct": float(np.expm1(gap)),
            "ci95lo": float(lo), "ci95hi": float(hi), "n_test": int(len(test)),
            "mae": float(np.abs(test["resid"]).mean())}


def owner_rule(b: float, lo: float, hi: float) -> str:
    """The owner's 3-band rule (2026-11-29) on the measured % change = expm1(TE)."""
    pct, plo, phi = np.expm1(b), np.expm1(lo), np.expm1(hi)
    if not TREATMENT_IS_SERVICE_CHANGE:
        return ("NOT APPLICABLE - no W/R service changed at these stations (PLAN 8.12); "
                f"placebo comparison  [point {pct:+.1%}; cell-cluster 95% {plo:+.1%} .. {phi:+.1%}, "
                "which understates station-level uncertainty]")

    def band(p: float) -> int:
        return 1 if p <= 0.10 else (2 if p < 0.25 else 3)

    bpt, blpt, bhpt = band(pct), band(plo), band(phi)
    if bpt == 1 and bhpt == 1:
        v = "BAND 1 (<=10%): drop the ~$31M G bound — the 8st case lives or dies on the 5-6 min/day time savings vs through-rider delay"
    elif bpt == 1 and bhpt == 3:
        v = "point BAND 1 but the range spans to band 3 — NOT decisive at the CI level; await the R side + pooled + 2025 placebo"
    elif bpt == 2 and blpt == 2 and bhpt == 2:
        v = "BAND 2 (10-25%): f_new = 0.5 is an aggressive ceiling — scale G down proportionally; combine modest induced demand + the time savings"
    elif bpt == 2:
        v = "point BAND 2 (range spans): treat f_new = 0.5 as an aggressive ceiling at the point estimate"
    elif bpt == 3 and blpt == 3:
        v = "BAND 3 (>=25%): G stands as a realistic bound — the latent-demand case is a clear YES"
    elif bpt == 3:
        v = "point BAND 3 (range spans down): G plausible at the point estimate; the range admits lower bands"
    else:
        v = "see bands"
    return f"{v}  [point {pct:+.1%}; 95% {plo:+.1%} .. {phi:+.1%}]"


def fmt_twfe(name: str, r: dict, rule: bool = False) -> str:
    if not r.get("ok"):
        return f"   {name}: PENDING/FAILED ({r.get('error')})"
    s = (f"   {name}: TE = {r['b']:+.4f} log-riders = {r['pct']:+.1%} "
         f"(naive 95% {r['ci95lo']:+.4f}..{r['ci95hi']:+.4f}; cell-cluster 95% {r['ci95lo_c']:+.4f}..{r['ci95hi_c']:+.4f}) "
         f"n={r['n']:,} cells={r['cells']:,} chunks={r['chunks']} {r.get('conv','')}")
    if rule:
        s += f"\n        OWNER-RULE: {owner_rule(r['b'], r['ci95lo_c'], r['ci95hi_c'])}"
    return s


def fmt_hgb(name: str, r: dict) -> str:
    if not r.get("ok"):
        return f"   {name}: PENDING/FAILED ({r.get('error')})"
    return (f"   {name}: HGB gap = {r['gap']:+.4f} log-riders = {r['pct']:+.1%} "
            f"(cell-boot 95% {r['ci95lo']:+.4f}..{r['ci95hi']:+.4f}) n_test={r['n_test']:,} mae={r['mae']:.3f}")


def _mask(panel: pd.DataFrame, bset: set) -> pd.Series:
    return (panel["o"].isin(bset) | panel["d"].isin(bset))


def run_side(side: str, spec: dict, args) -> list[str]:
    lines = [f"SECTION {side.upper()}  (2026 file: {os.path.basename(spec['file2026'])})"]
    ok26, why26 = file_gate(spec, 2026)
    ok25, why25 = file_gate(spec, 2025)
    if not ok26:
        lines.append(f"  2026: PENDING — {why26}")
        lines.append(f"  2025 twin: {'PENDING — ' + why25 if not ok25 else 'ready (2026 gate first)'}")
        return lines
    pcsv = f"{OUT}/latent_panel_v2_{side}.csv"
    if args.fast and os.path.exists(pcsv):
        panel = pd.read_csv(pcsv)
        print(f"  ({side}: reused saved panel {len(panel):,} rows)", flush=True)
    else:
        df = load_raw(spec["file2026"])
        mm = df.groupby("ym").agg(rows=("y", "size"), dates=("date", "nunique"),
                                  first=("date", "min"), last=("date", "max")).reset_index()
        lines.append(f"  2026: {len(df):,} rows loaded (deduped). In-file months (one 7-day window each):")
        for r in mm.itertuples():
            lines.append(f"    {r.ym}: {r.rows:>11,} rows  {r.dates} dates  {r.first}..{r.last}")
        missing = YMS(2026) - set(mm["ym"])
        if missing:
            lines.append(f"  !! in-file months missing: {sorted(missing)} — 2026 section PARTIAL")
        panel = build_panel(df, spec, 2026)
        panel.to_csv(pcsv, index=False)
    n_full = int((panel["var"] == 1).sum())
    lines.append(f"  panel: {n_full:,} cell-chunks ({panel['cell_i'].nunique():,} cells x "
                 f"{panel['ym'].nunique()} chunks; {panel.loc[panel['var']==1,'treated'].sum():,} treated-cell-chunks, "
                 f"{panel.loc[panel['var']==1,'control'].sum():,} control)")
    m_treat = (panel["treated"] == 1)
    m_ctrl = (panel["control"] == 1)
    m_rem = (panel["removed"] == 1)
    bsets = {k: v for k, v in spec["buckets"].items()}
    labels = spec["bucket_label"]
    lines.append("  [2026 TWFE — Frisch-Waugh 2-way FE: cell + chunk; % = expm1(TE)]")
    for sname, sp in SPECS:
        for bkey, bset in bsets.items():
            if sname not in FULL_BATTERY and bkey not in ("B1", "pooled", "removed"):
                continue
            r = twfe_fwl(panel, _mask(panel, bset), sp["post"], sp["pre"])
            lines.append(fmt_twfe(f"{sname}/{labels[bkey]}", r,
                                  rule=(sname == "main" and bkey in spec["rule_buckets"])))
        if sname == "main":
            # fake-treatment placebo: SPLIT the control cells into two pseudo-arms within the
            # control-only sample. (A control-vs-all-others run would just be the sign-flipped
            # main estimate — its implicit comparator IS the treated arm; that is worthless.)
            sub_c = (panel["control"] == 1)
            tmask_fake = sub_c & (panel["cell_i"] % 2 == 0)
            r = twfe_fwl(panel, tmask_fake, sp["post"], sp["pre"], sub=sub_c)
            lines.append(fmt_twfe("main/FAKE-treat (control split into 2 pseudo-arms)", r))
    lines.append("  [2026 weekday-only (5-day chunks) — the fall-semester robustness row]")
    for bkey in ("B1", "pooled"):
        if bkey in bsets:
            r = twfe_wd(panel, _mask(panel, bsets[bkey]), SPEC_MAIN["post"], None)
            lines.append(fmt_twfe(f"wd/{labels[bkey]}", r,
                                  rule=(bkey in spec["rule_buckets"])))
    if not args.no_hgb:
        lines.append("  [2026 HGB counterfactual — fit pre (Jan-Aug), predict Sep+Oct]")
        for bkey in ("B1", "pooled"):
            if bkey in bsets:
                lines.append(fmt_hgb(f"main/{labels[bkey]}",
                                     hgb_cf(panel, _mask(panel, bsets[bkey]), SPEC_MAIN["post"])))
    # ---- 2025 twin (the no-re-plan control)
    if ok25:
        df25 = load_raw(spec["file2025"])
        panel25 = build_panel(df25, spec, 2025)
        m_treat25 = (panel25["treated"] == 1)
        lines.append(f"  2025 TWIN: {len(df25):,} rows loaded; panel {int((panel25['var']==1).sum()):,} cell-chunks "
                     f"({panel25['cell_i'].nunique():,} cells x {panel25['ym'].nunique()} chunks) — the no-re-plan control")
        lines.append("  [2025 placebo TWFE — same structure, MUST land ~0 for attribution]")
        for sname, sp in SPECS:
            sp25 = {"post": {y.replace("2026", "2025") for y in sp["post"]},
                    "pre": {y.replace("2026", "2025") for y in sp["pre"]} if sp["pre"] else None}
            for bkey, bset in bsets.items():
                if sname not in FULL_BATTERY and bkey not in ("B1", "pooled", "removed"):
                    continue
                r = twfe_fwl(panel25, _mask(panel25, bset), sp25["post"], sp25["pre"])
                lines.append(fmt_twfe(f"{sname}/{labels[bkey]} (2025)", r,
                                      rule=(sname == "main" and bkey in spec["rule_buckets"])))
            sub_c25 = (panel25["control"] == 1)
            tmask_fake25 = sub_c25 & (panel25["cell_i"] % 2 == 0)
            r = twfe_fwl(panel25, tmask_fake25, sp25["post"], sp25["pre"], sub=sub_c25)
            lines.append(fmt_twfe(f"{sname}/FAKE-treat (control split, 2025)", r))
    else:
        lines.append(f"  2025 twin: PENDING — {why25} (fired 2026-11-29; the attribution control lands with it)")
    return lines


def run_pooled(args) -> list[str]:
    lines = ["SECTION POOLED (W+R, cross-side)"]
    okw, whyw = file_gate(SIDES["w"], 2026)
    okr, whyr = file_gate(SIDES["r"], 2026)
    if not (okw and okr):
        lines.append(f"  PENDING — W: {whyw}; R: {whyr}")
        return lines
    dw = load_raw(SIDES["w"]["file2026"])
    dr = load_raw(SIDES["r"]["file2026"])
    d = pd.concat([dw, dr], ignore_index=True)
    key = d["date"].str.cat([d["hour_of_day"].astype(str), d["o"].astype(str), d["d"].astype(str)], sep="|")
    ndup = len(d) - key.nunique()
    d = d.drop_duplicates(subset=["date", "hour_of_day", "o", "d"], keep="first").reset_index(drop=True)
    lines.append(f"  W {len(dw):,} + R {len(dr):,} -> {len(d):,} rows after cross-side dedupe ({ndup} shared keys, keep-first)")
    panel = build_panel(d, POOLED, 2026)
    panel.to_csv(f"{OUT}/latent_panel_v2_pooled.csv", index=False)
    m_treat = (panel["treated"] == 1)
    lines.append(f"  panel: {int((panel['var']==1).sum()):,} cell-chunks ({panel['cell_i'].nunique():,} cells; "
                 f"{m_treat.sum():,} treated)")
    lines.append("  [2026 pooled TWFE]")
    for sname, sp in SPECS:
        for bkey, bset in POOLED["buckets"].items():
            if sname not in FULL_BATTERY and bkey not in ("B1", "pooled"):
                continue
            r = twfe_fwl(panel, _mask(panel, bset), sp["post"], sp["pre"])
            lines.append(fmt_twfe(f"{sname}/{POOLED['bucket_label'][bkey]}", r,
                                  rule=(sname == "main" and bkey in POOLED["rule_buckets"])))
        sub_cp = (panel["control"] == 1)
        tmask_fakep = sub_cp & (panel["cell_i"] % 2 == 0)
        r = twfe_fwl(panel, tmask_fakep, sp["post"], sp["pre"], sub=sub_cp)
        lines.append(fmt_twfe(f"{sname}/FAKE-treat (control split)", r))
    ok25w, w25 = file_gate(SIDES["w"], 2025)
    ok25r, r25 = file_gate(SIDES["r"], 2025)
    if ok25w and ok25r:
        lines.append("  [2025 pooled placebo]")
        dw25 = load_raw(SIDES["w"]["file2025"])
        dr25 = load_raw(SIDES["r"]["file2025"])
        d25 = pd.concat([dw25, dr25], ignore_index=True)
        d25 = d25.drop_duplicates(subset=["date", "hour_of_day", "o", "d"], keep="first").reset_index(drop=True)
        panel25 = build_panel(d25, POOLED, 2025)
        for sname, sp in SPECS:
            sp25 = {"post": {y.replace("2026", "2025") for y in sp["post"]},
                    "pre": {y.replace("2026", "2025") for y in sp["pre"]} if sp["pre"] else None}
            for bkey, bset in POOLED["buckets"].items():
                if sname not in FULL_BATTERY and bkey not in ("B1", "pooled"):
                    continue
                r = twfe_fwl(panel25, _mask(panel25, bset), sp25["post"], sp25["pre"])
                lines.append(fmt_twfe(f"{sname}/{POOLED['bucket_label'][bkey]} (2025)", r,
                                      rule=(sname == "main" and bkey in POOLED["rule_buckets"])))
    else:
        lines.append(f"  2025 pooled twin: PENDING — W: {w25}; R: {r25}")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="reuse saved side panels if present")
    ap.add_argument("--sides", default="w,r")
    ap.add_argument("--no-hgb", action="store_true")
    args = ap.parse_args()
    sides = [s for s in (x.strip() for x in args.sides.split(",")) if s in SIDES]
    t0 = time.time()
    print(f"== v2 latent-ML: FIRST-ORDER add-service DID on the star-slice ({'+'.join(sides)}) ==", flush=True)
    rep = []
    rep.append("v2 latent-ML report — the mid-2026 re-plan's FIRST-ORDER add-service response (star-slice DID)")
    rep.append(f"generated {time.strftime('%Y-%m-%d %H:%M %Z')}")
    if not TREATMENT_IS_SERVICE_CHANGE:
        rep.append("!! PLAN 8.12: no W/R service changed at the 'treated' stations - every estimate below is a "
                   "placebo comparison (analysis/service_continuity.py, analysis/placebo_in_space.py).")
    rep.append("Owner decision rule (2026-11-29, verbatim): <=10% drop the ~$31M G bound (case = time savings only) · "
               "10-25% f_new=0.5 is an aggressive ceiling (scale G proportionally, combine with time savings) · "
               ">=25% G stands (latent-demand case = clear yes).")
    rep.append("B1 = {34 St-Herald, Times Sq, Lex-59} = the 'extra line pattern at an ALREADY-SERVED mid-corridor stop' bucket = THE 8st analog.")
    for side in sides:
        rep += run_side(side, SIDES[side], args)
        rep.append("")
    if {"w", "r"} <= set(sides):
        rep += run_pooled(args)
        rep.append("")
    rep.append("-" * 78)
    rep.append("CAVEATS: TE is in log1p-riders units (pct = expm1(TE); exact for large flows, ~1pp-low for tiny ones).")
    rep.append("One 7-day Monday-anchored window per chunk; the re-plan effective date is unknown in (07/10, 10/05] —")
    rep.append("the main spec (Sep+Oct) is safe under every candidate; the Jul/Aug chunks straddle. The fall-semester")
    rep.append("(NYU) surge hits midtown (B1) and the 8st/14st/Canal controls differently — the weekday row + the")
    rep.append("2025 twin are the attribution instruments. Star files capture o-in-anchors OR d-in-anchors (partner")
    rep.append("stops beyond the anchor set included); cell status is decided by the ANCHOR endpoint. Duplicate rows =")
    rep.append("puller resume artifacts (deduped keep-first). SE: naive + cell-cluster-robust (the honest one).")
    rep.append(f"elapsed {time.time()-t0:.0f}s")
    with open(f"{OUT}/latent_ml_v2_report.txt", "w") as f:
        f.write("\n".join(rep) + "\n")
    print("\n".join(rep), flush=True)
    print(f"\nwrote {OUT}/latent_ml_v2_report.txt", flush=True)


if __name__ == "__main__":
    main()
