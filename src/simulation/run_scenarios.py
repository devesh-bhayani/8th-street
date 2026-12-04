#!/usr/bin/env python
"""
Phase 4 — run_scenarios: the A-G intervention menu over the measured
corridor (rep-day 2025 service world) and the 982,968-cell demand surface,
with the assumption-space sweeps, self-tests, and the report.

Scenario menu (2025 = baseline; the data picks the winner)
----------------------------------------------------------
  A   status quo (measured rep-day world)
  B   N stops at 8 St-NYU (limited pattern gains the 8 St bit)
  C   N lower-local (8st+prince+hall+whitehall all local)
  D   R/W headway x0.5 (frequency doubled at every R/W stop)
  E_as   shuttle as published (session-11: zero winter break, summer hole)
  E_rs   shuttle massively re-serviced (5-min, all season)
  F   Wolk-style: R/W no longer stop 8 St
  G   B+F combined: "the 8 St stop moves to the N"

Pipeline
--------
  1  corridor v2 (~100 s) + ScenarioLayer per day type
  2  demand 982,968 cells -> deduped shapes (cost is shape-level: choice
     computes day-level means; the hour enters only in the MC pass)
  3  per (scen, stop penalty): scenario adjustment tables (memoized)
  4  ONE option pass per (day type, scen, stop penalty) -> flat component
     matrix [w1, s1, w2e, s2, tpen, kind] + the platform codes the first-
     train strategy groups on; the pass is wp/pm-INDEPENDENT (walks and the
     p_campus mix are applied at sweep time)
  5  self-tests BEFORE the long passes: base anchors (session-23 known-
     good) + scenario-vs-hooked-ChoiceModel option equivalence
  6  vectorized first-train strategy cost per (scen, dt, wp, p_mult, stop
     penalty) (--waits single: the old per-option argmin) + the E shuttle
     last-mile overlay (target-dest shapes) + the F/G 8st-endpoint
     service-substitution fallback
  7  welfare aggregation per (scen, arch, grid): delta minutes/day and $
     (season factors, student shares, through-scale, VoT), the latent
     streams (B/C/G, reported at the canonical f_new = center of the
     sweep - the res rows carry no f_new dimension), the Silver door
     stream, the 8am lever table
  8  operating-cost ledger (NTD 2024 NYCT heavy-rail cost per car-hour x
     the car-hours each scenario adds or saves) + the D capacity check
  9  outputs: data/processed/scenarios_results.csv,
     data/processed/scenarios_meta.json, reports/scenarios_report.txt

Cost model (Wolk-style, identical world in every scenario -> like-for-like
deltas): 1 min walk = wp min riding (swept 1-3), wait = E[H]/2 per route,
combined over the routes of one platform by the first-train strategy
(scenarios.py "Waits"), running = measured published times, one stop =
the measured stop penalty (scenarios.measure_stop_penalty, swept). Last mile: a campus rider (p = base[ap]*p_mult,
base 8st .50/14st .20/w4 .15/canal .10) adds wp*building_walk; origin door
walks = 0 (scenario-invariant, cancel in deltas); canal has no walkshed
buildings so its last mile = 0.

Usage: ./.venv/bin/python src/simulation/run_scenarios.py [--quick]
       [--n8st-variant ctf|weekend|raw] [--waits shared|single]

Session-33 additions: --n8st-variant selects the source for the 8st/prince
night-bias re-baseline (the 4-trip 10pm local pool that B/C/G's direct 8 St
alight rides; 42.29 min measured vs ~33 all-day — the owner's ~33-min
weekday estimate): ctf = the all-day local counterfactual (canonical),
weekend = the measured all-day weekend N local (36.35, sensitivity), raw =
pre-session-33 behavior. The silver door stream now speaks CLOCK TIME (wp
1.0) against the owner's observed ~60 min; the system-welfare grid keeps wp
2 (owner instruction: personal calibration separate from system welfare).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.join(PROJECT, "src"))

from simulation.corridor import Corridor, WALK_APS  # noqa: E402
from simulation.choice import ChoiceModel, COMPLEX_ID_TO_AP  # noqa: E402
from simulation import scenarios as S  # noqa: E402

ARCHES = ["sem_wd", "break_wd", "summer_wd", "weekend"]
WD_ARCHES = [a for a in ARCHES if a != "weekend"]
P_BASE = {"8st": 0.50, "14st": 0.20, "w4": 0.15, "canal": 0.10, "": 0.0}
# stop-penalty sweep (seconds) around the measured value: 30 s = a bare
# dwell, 120 s = the pre-2026-12-04 default (the N's TIMEPOINT dwell)
STOP_SWEEP_S = (30.0, 60.0, 90.0, 120.0)
# operating cost: NTD 2024 agency profile, MTA New York City Transit (NTD
# ID 20008), heavy rail: operating expenses $6,500,549,691 over 22,030,472
# vehicle (car) revenue hours = $295.07 per car-hour (fully allocated - an
# upper bound on the marginal cost of a car-hour)
OE_PER_CAR_HOUR = 295.07
CARS_PER_TRAIN = 10       # 600-ft B-Division consist of 60-ft cars
BROADWAY_LOCAL_TPH_MAX = 24.0  # signal-limited practical max (assumption)
DTYPES = ("weekday", "weekend")
ALIGHTS = ["8st", "14st", "w4"]
ALIGHT_LABEL = {  # entrance labels (stops.txt) at the alight stations
    "8st": ["R", "W"],
    "14st": ["L", "N", "Q", "R", "W", "4", "5", "6"],
    "w4": ["B", "D", "F", "M", "W", "4", "5", "6"],
}
KNOWN_ANCHORS = {  # known-good anchors (weekday, 8am, o_walk 0, d_walk raw)
    "14st_8st": 10.72,   # 8am direct R (wait 3.90 + ride 0.67 + dwalk 3.08)
    # session-29 owner-branch anchors from the REAL New Utrecht origin (the
    # v1 49 St placeholder was retired - riders.py SILVER note): per branch
    # x alight, m.choose, 8am, d_walk = raw alight walk (x2 by wp 2):
    "silverD_w4": 53.21,    # D 71 St direct; 8st/14st are UNSERVED for the D
    "silverN_8st": 50.14,   # N 18 Av -> 8 St via xfer N->R@canal
    "silverN_14st": 55.35,  # N 18 Av direct
    "hw_N_dir0": 14.17, "hw_R_dir0": 7.90, "hw_R_dir1": 7.80,
    "hw_W_dir0": 9.90, "hw_W_dir1": 9.83,
}


def log(msg):
    print(f"[run] {msg}", flush=True)


def make_grid(quick: bool = False, p_s: float = 45.0):
    """p_s = the measured stop penalty (s): the headline grid point."""
    return {
        "stop_s": [p_s] if quick else sorted({p_s, *STOP_SWEEP_S}),
        "wp": [2.0] if quick else [1.0, 2.0, 3.0],
        "pm": [1.0] if quick else [0.5, 1.0, 2.0],
        "scale": [1.0] if quick else [0.8, 1.0, 1.2],
        "vot": [10.0] if quick else [5.0, 10.0, 15.0, 20.0],
        "f_new": [0.5] if quick else [0.25, 0.5, 0.75],
    }


def uses_stop(scen: str) -> bool:
    spec = S.SCENARIOS[scen]
    return bool(spec["new_N_stops"] or spec["kill"])


def st_grid(scen: str, grid: dict) -> list:
    return grid["stop_s"] if uses_stop(scen) else [None]


def annual_weight(arch: str) -> float:
    """annual avg = (5*mean(wd archetypes) + 2*weekend)/7, per archetype"""
    return 2.0 / 7.0 if arch == "weekend" else 5.0 / 7.0 / 3.0


def center(vals: list, want: float) -> float:
    """The central assumption where the grid contains it, else the first
    grid value (quick-mode single-value grids). 2026-11-02: in full mode
    grid[...][0] is the MINIMUM corner (wp 1, pm 0.5, vot $5, f_new 0.25),
    so every 'default' consumer silently reported corner values; the
    canonical point is wp 2, p_campus x1, scale 1.0, VoT $10, f_new 0.5."""
    return want if any(abs(v - want) < 1e-9 for v in vals) else vals[0]


# --------------------------------------------------------------------------- #
# demand weights                                                               #
# --------------------------------------------------------------------------- #
def shape_weights(tab: pd.DataFrame, meta: dict):
    """Per original shape_id: rides per archetype (targets at their own
    archetype; through x the 2025 season factor; scale applied later) and
    student-rides (the fare-class student share of the target complex)."""
    sids = tab["shape_id"].to_numpy()
    f_season = meta["through_season_factors"]
    stu_map = {cid: v["overall"] for cid, v in meta.get("student_share", {}).items()}
    rides = tab["rides"].to_numpy()
    kind = tab["kind"].to_numpy()
    dt = tab["dt"].to_numpy()
    arch = tab["archetype"].to_numpy()
    rides_arch = {}
    for a in ARCHES:
        dt_want = "weekend" if a == "weekend" else "weekday"
        w = np.where((kind == "target") & (arch == a), rides,
                     np.where((kind == "through") & (dt == dt_want),
                              rides * f_season[a], 0.0))
        rides_arch[a] = pd.Series(w, index=sids).groupby(level=0).sum()
    stu_rides = np.zeros(len(tab))
    for cid, v in stu_map.items():
        sel = (tab["dest"] == cid) & (tab["kind"] == "target")
        if sel.any():
            stu_rides[sel.to_numpy()] = tab.loc[sel, "rides"].to_numpy() * v
    return rides_arch, pd.Series(stu_rides, index=sids).groupby(level=0).sum()


# --------------------------------------------------------------------------- #
# options pass                                                                 #
# --------------------------------------------------------------------------- #
def set_labels(row, aug):
    o_set = list(row["origin_routes"])
    d_set = list(row["dest_routes"])
    if aug:
        if row["o_key"] in aug:
            o_set = list(set(o_set) | {"N"})
        if row["d_key"] in aug:
            d_set = list(set(d_set) | {"N"})
    return o_set, d_set


def options_pass(layer, sview, scen, tab):
    """One pass over a day-type's shapes: per-option cost COMPONENTS
    [w1, s1, w2e, s2, tpen, kind] (w2e = w2 if r1!=r2 else 0 — the choice.py
    transfer rule) + the option identity arrays. Pure dict-lookup hot loop;
    wp/pm/walks are applied later, so the pass is (scen, dwell)-level."""
    aug = layer.augment.get(scen)
    n = len(sview)
    nopts = np.zeros(n, dtype=np.int32)
    blocks, r1a, r2a, nodea, dira, p1a, p2a = [], [], [], [], [], [], []
    E = layer.base._E
    for i in range(n):
        row = sview.iloc[i]
        o_set, d_set = set_labels(row, aug)
        opts = layer.options(row["o_key"], row["d_key"], scen, o_set, d_set,
                             0.0, 0.0, 1.0, tab)
        m = len(opts)
        nopts[i] = m
        if m:
            c = np.empty((m, 6))
            for j, o in enumerate(opts):
                c[j] = (o["w1"], o["s1"], o["w2"] if o["r1"] != o["r2"]
                        else 0.0, o["s2"], o["tpen"], o["kind"])
            blocks.append(c)
            r1a.extend(o["r1"] for o in opts)
            r2a.extend(o["r2"] for o in opts)
            nodea.extend(o["node"] for o in opts)
            dira.extend(o["dir"] for o in opts)
            # platform codes for the first-train strategy: r1 at the origin
            # key, r2 at the transfer node (-1 for direct options)
            ok = E(row["o_key"])
            p1a.extend(layer.plat_code(o["r1"], ok) for o in opts)
            p2a.extend(layer.plat_code(o["r2"], E(("N", o["node"])))
                       if o["kind"] == 1 else -1 for o in opts)
    comp = (np.vstack(blocks).astype(np.float32) if blocks
            else np.zeros((0, 6), dtype=np.float32))
    r1 = np.array(r1a, dtype=object)
    node = np.array(nodea, dtype=object)
    rcode = {rt: k for k, rt in enumerate(layer.c.routes)}
    ncode = {nd: k for k, nd in enumerate(S.NODE_BASE_STOPS)}
    return dict(nopts=nopts, off=np.r_[0, np.cumsum(nopts)].astype(np.int64),
                comp=comp,
                r1=r1,
                r2=np.array(r2a, dtype=object),
                node=node,
                dir=np.array(dira, dtype=np.int8),
                r1c=np.array([rcode[x] for x in r1a], dtype=np.int64),
                nodec=np.array([-1 if x is None else ncode[x] for x in nodea],
                               dtype=np.int64),
                p1=np.array(p1a, dtype=np.int64),
                p2=np.array(p2a, dtype=np.int64))


def _group_starts(*cols):
    """Segment starts of a frame already sorted on cols."""
    n = len(cols[0])
    chg = np.zeros(n, dtype=bool)
    chg[0] = True
    for c in cols:
        chg[1:] |= c[1:] != c[:-1]
    return np.flatnonzero(chg)


def _common_lines_groups(gcols, w, c, kw: float = 1.0):
    """Vectorized ScenarioLayer.common_lines over groups: rows sorted by
    (group, c, w); E = min over prefixes of (1 + cumsum c/w) / cumsum 1/w,
    the cumsums run row-by-row inside each group (exact, no cross-group
    cancellation); kw = the weight on waiting (1 = like riding). Returns
    (index of each group's first sorted row into the INPUT arrays, E per
    group)."""
    order = np.lexsort((w, c) + tuple(reversed(gcols)))
    gs = [g[order] for g in gcols]
    ws, cs = w[order], c[order]
    starts = _group_starts(*gs)
    sizes = np.diff(np.r_[starts, len(ws)])
    m = int(sizes.max())
    gid = np.repeat(np.arange(len(starts)), sizes)
    pos = np.arange(len(ws)) - np.repeat(starts, sizes)
    inv = np.zeros((len(starts), m))
    cw = np.zeros((len(starts), m))
    inv[gid, pos] = 1.0 / ws
    cw[gid, pos] = cs / ws
    S_ = np.cumsum(inv, axis=1)
    T_ = np.cumsum(cw, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        E_ = (kw + T_) / S_
    E_[np.arange(m)[None, :] >= sizes[:, None]] = np.inf
    return order[starts], E_.min(axis=1)


def strategy_base(pass_res, wp: float, n: int, kw: float = 1.0) -> np.ndarray:
    """Per shape: the first-train strategy cost without the last-mile term
    (ScenarioLayer.strategy_cost, vectorized; o/d walks are 0 in the pass).
    inf where the shape has no option."""
    comp = pass_res["comp"].astype(np.float64)
    out = np.full(n, np.inf)
    if not len(comp):
        return out
    w1, s1, w2e, s2, tpen, kind = (comp[:, k] for k in range(6))
    shp = np.repeat(np.arange(n), pass_res["nopts"])
    r1, dr = pass_res["r1c"], pass_res["dir"].astype(np.int64)
    node, p1, p2 = pass_res["nodec"], pass_res["p1"], pass_res["p2"]
    c2 = wp * tpen + s2
    # stage 1 - second boarding at the node: groups (shape, r1, dir, node,
    # r2 platform) over true transfers; zero waits are lone lines
    tr = (kind == 1) & (w2e > 0)
    k_shp, k_r1, k_dr, k_val, k_src = [], [], [], [], []
    if tr.any():
        it = np.flatnonzero(tr)
        first, e2 = _common_lines_groups(
            [shp[it], r1[it], dr[it], node[it], p2[it]], w2e[it], c2[it], kw)
        src = it[first]
        k_shp.append(shp[src]); k_r1.append(r1[src]); k_dr.append(dr[src])
        k_val.append(s1[src] + e2); k_src.append(src)
    lone = (kind == 1) & ~tr
    for msk, val in ((lone, s1 + c2), (kind == 0, s1)):
        if msk.any():
            ii = np.flatnonzero(msk)
            k_shp.append(shp[ii]); k_r1.append(r1[ii]); k_dr.append(dr[ii])
            k_val.append(val[ii]); k_src.append(ii)
    k_shp, k_r1, k_dr = (np.concatenate(x) for x in (k_shp, k_r1, k_dr))
    k_val, k_src = np.concatenate(k_val), np.concatenate(k_src)
    # stage 2 - continuation of each boarded (shape, r1, dir) = the min
    order = np.lexsort((k_val, k_dr, k_r1, k_shp))
    st = _group_starts(k_shp[order], k_r1[order], k_dr[order])
    sel = order[st]
    b_shp, b_c, b_src = k_shp[sel], k_val[sel], k_src[sel]
    b_w1, b_p1, b_dr = w1[b_src], p1[b_src], k_dr[sel]
    # stage 3 - origin: groups (shape, r1 platform, dir); zero waits alone
    pos = b_w1 > 0
    if pos.any():
        ip = np.flatnonzero(pos)
        first, e1 = _common_lines_groups([b_shp[ip], b_p1[ip], b_dr[ip]],
                                         b_w1[ip], b_c[ip], kw)
        np.minimum.at(out, b_shp[ip][first], e1)
    if (~pos).any():
        iz = np.flatnonzero(~pos)
        np.minimum.at(out, b_shp[iz], b_c[iz])
    return out


def best_costs(pass_res, sview, wp: float, pm: float,
               dw_mean: np.ndarray, p_base: np.ndarray, waits: str = "shared",
               kw: float = 1.0):
    """Per shape at sweep point (wp, pm): cost = the first-train strategy
    cost (waits='shared') or the old per-option argmin (waits='single') of
    wp*tpen + w1 + s1 + w2e + s2, plus the last-mile wp*dw_mean*p_base*pm."""
    dw_eff = wp * dw_mean * p_base * pm
    n = len(sview)
    if waits == "shared":
        base = strategy_base(pass_res, wp, n, kw)
        return dict(cost=np.where(np.isfinite(base), base + dw_eff, np.inf),
                    nopts=pass_res["nopts"])
    off, comp = pass_res["off"], pass_res["comp"]
    cost = np.full(n, np.inf)
    wait = np.zeros(n)
    ride = np.zeros(n)
    kind = np.zeros(n, dtype=np.int8)
    for i in range(n):
        a, b = off[i], off[i + 1]
        if b == a:
            continue
        c = comp[a:b]
        v = wp * c[:, 4] + dw_eff[i] + c[:, 0] + c[:, 1] + c[:, 2] + c[:, 3]
        j = int(np.argmin(v))
        cost[i] = v[j]
        wait[i] = c[j, 0] + c[j, 2]
        ride[i] = c[j, 1] + c[j, 3]
        kind[i] = c[j, 5]
    return dict(cost=cost, wait=wait, ride=ride, kind=kind,
                nopts=pass_res["nopts"])


# --------------------------------------------------------------------------- #
# last-mile overlays                                                            #
# --------------------------------------------------------------------------- #
def alight_best(layer, sview, scen, tab, wp, aps, which="dest",
                waits="shared", kw=1.0):
    """Best TRANSIT cost to each alight station C for every row of sview,
    cached per unique (other-endpoint key, label-set, wp) on the layer —
    NOT recomputed per shape. which='dest': o -> C; which='origin': C -> d.
    Returns {ap: array(n)} of min cost (inf where infeasible)."""
    cache = getattr(layer, "_alc", None)
    if cache is None:
        cache = layer._alc = {}
    aug = layer.augment.get(scen)
    n = len(sview)
    out = {ap: np.full(n, np.inf) for ap in aps}
    for i in range(n):
        row = sview.iloc[i]
        if which == "dest":
            o_set, _ = set_labels(row, aug)
            ck, cl = row["o_key"], tuple(o_set)
        else:
            _, d_set = set_labels(row, aug)
            ck, cl = row["d_key"], tuple(d_set)
        key = (which, ck, cl, wp, scen, waits, kw)
        ent = cache.get(key)
        if ent is None:
            ent = {}
            for ap in aps:
                nkey = layer.base._E(("N", ap))
                lab = list(ALIGHT_LABEL[ap])
                if (scen in ("B", "C", "G")) and ap == "8st" \
                        and "N" not in lab:
                    lab.append("N")
                if which == "dest":
                    opts = layer.options(ck, nkey, scen, list(cl), list(lab),
                                         0.0, 0.0, wp, tab)
                    okey = ck
                else:
                    opts = layer.options(nkey, ck, scen, list(lab), list(cl),
                                         0.0, 0.0, wp, tab)
                    okey = nkey
                ent[ap] = (layer.strategy_cost(opts, okey, wp, kw)
                           if waits == "shared" else
                           min((o["cost"] for o in opts), default=np.inf))
            cache[key] = ent
        for ap in aps:
            out[ap][i] = ent[ap]
    return out


def e_lastmile_delta(layer, sview, scen, arch, variant, wp, pm, dw_mean,
                     p_base, tab, waits="shared"):
    """Per shape: p * min(0, min_C[shuttle_C] - wp*dw_mean) — the E last-
    mile swap for the campus-rider fraction. 0 where the shuttle does not
    run (as-is winter break), the day types differ, or the shape has no
    campus mix. shuttle_C = best transit o->C + wp*walk(C->hub) + wait(arch)
    + ride(arch) + wp*u14 building walk (14th&Irving sits 2-4 blocks from
    the 14 St entrances — session-11)."""
    n = len(sview)
    sh = S.load_shuttle(variant)
    ent = sh.get(arch)
    if ent is None or layer.dt != ent[0]:
        return np.zeros(n)
    _, gaps, ride_min = ent
    wait = float(np.mean(gaps)) / 2.0
    u14 = layer.base.bldg_mean_walk.get("14st", 0.0)
    walk = layer.base.c.walk_matrix
    hub_i = WALK_APS.index("hub")
    p = p_base * pm
    eligible = (p > 0) & np.isfinite(p)
    if not eligible.any():
        return np.zeros(n)
    sub = alight_best(layer, sview, scen, tab, wp, ALIGHTS, "dest", waits)
    cand = None
    for ap in ALIGHTS:
        term = (sub[ap] + wp * walk[WALK_APS.index(ap), hub_i] + wait
                + ride_min + wp * u14)
        cand = term if cand is None else np.minimum(cand, term)
    out = np.zeros(n)
    out[eligible] = p[eligible] * np.minimum(0.0, cand[eligible]
                                             - wp * dw_mean[eligible])
    return out


def eightst_fallback(layer, sview, scen, wp, pm, dw_mean, p_base, tab,
                     cur_cost, waits="shared", kw=1.0):
    """F/G service-substitution for 8st-endpoint shapes: a rider who cannot
    get subway to/from 8 St alights (dest-side) or first boards (origin-side)
    at 14st/w4 and walks the last stretch (14st->8st 6.06 min per the walk
    matrix). cost = min(existing best, min_C[sub_C + wp*walk + 8st-side last
    mile]). Weekend 8st keeps fully-local N -> untouched."""
    n = len(sview)
    if layer.dt == "weekend":
        return cur_cost
    out = cur_cost.copy()
    walk = layer.base.c.walk_matrix
    e8 = layer.base._E(("N", "8st"))
    i8 = WALK_APS.index("8st")
    o8 = (sview["o_key"].to_numpy() == e8) | (sview["o_st"].to_numpy() == "8st")
    d8 = (sview["d_key"].to_numpy() == e8) | (sview["d_st"].to_numpy() == "8st")
    if d8.any():
        sub = alight_best(layer, sview[d8].reset_index(drop=True), scen, tab,
                          wp, ["14st", "w4"], "dest", waits, kw)
        last = wp * (dw_mean * p_base * pm)[d8]
        cand = None
        for ap in ("14st", "w4"):
            t = sub[ap] + wp * walk[WALK_APS.index(ap), i8] + last
            cand = t if cand is None else np.minimum(cand, t)
        out[np.where(d8)[0]] = np.minimum(out[np.where(d8)[0]], cand)
    if o8.any():
        sub = alight_best(layer, sview[o8].reset_index(drop=True), scen, tab,
                          wp, ["14st", "w4"], "origin", waits, kw)
        cand = None
        for ap in ("14st", "w4"):
            t = wp * walk[i8, WALK_APS.index(ap)] + sub[ap]
            cand = t if cand is None else np.minimum(cand, t)
        out[np.where(o8)[0]] = np.minimum(out[np.where(o8)[0]], cand)
    return np.where(np.isfinite(out), out, np.inf)


# --------------------------------------------------------------------------- #
# operating cost                                                                #
# --------------------------------------------------------------------------- #
def operating_ledger(corridor, p_s: float) -> dict:
    """Car-hours each scenario adds (+) or saves (-) per day, priced at the
    NTD 2024 NYCT heavy-rail cost per car-hour (fully allocated). From the
    rep-day world: weekday = 1 service day, weekend = 2 (Sat + Sun).
      D:   (1/hw_mult - 1) x the R/W trips' running hours (frequency x2 =
           every trip run twice; first->last call of each trip)
      B/C/G: + p per new stop a trip of the N newly calls (a new stop lying
           between two consecutive BMT nodes the trip calls, BMT order)
      F/G: - p per R/W trip that called 8 St
      E:   the shuttle is NYU's bus, not costed here (0).
    Train-hours x CARS_PER_TRAIN = car-hours."""
    from simulation.corridor import BMT_NODES
    order = {n: i for i, n in enumerate(BMT_NODES)}
    days = {"weekday": 1.0, "weekend": 2.0}
    p_h = p_s / 3600.0

    def world(dt, rt):
        t = corridor.worlds.get(dt, {}).get(rt)
        return t if t is not None and len(t) else None

    def run_h(t):
        tot = 0.0
        for kd, ka in zip(t["kdep"], t["karr"]):
            kd, ka = np.asarray(kd, float), np.asarray(ka, float)
            if np.isfinite(kd).any() and np.isfinite(ka).any():
                lo, hi = np.nanmin(kd), np.nanmax(ka)
                if hi > lo:
                    tot += (hi - lo) / 60.0
        return tot

    out = {}
    for scen, spec in S.SCENARIOS.items():
        per_dt = {}
        for dt, ndays in days.items():
            train_h, detail = 0.0, {}
            for rt, mult in spec["hw_mult"].items():
                t = world(dt, rt)
                if t is not None:
                    h = (1.0 / mult - 1.0) * run_h(t)
                    train_h += h
                    detail[f"{rt}_added_train_h"] = round(h / ndays, 2)
            if spec["new_N_stops"]:
                t = world(dt, "N")
                n_new = 0
                if t is not None:
                    for nodes in t["nodes"]:
                        called = [order[x] for x in nodes if x in order]
                        for a, b in zip(called, called[1:]):
                            lo, hi = min(a, b), max(a, b)
                            n_new += sum(1 for x in spec["new_N_stops"]
                                         if lo < order[x] < hi)
                train_h += n_new * p_h
                detail["N_new_stop_calls"] = round(n_new / ndays, 1)
            if spec["kill"]:
                n_k = 0
                for rt in ("R", "W"):
                    t = world(dt, rt)
                    if t is not None:
                        n_k += sum(1 for nodes in t["nodes"] if "8st" in nodes)
                train_h -= n_k * p_h
                detail["RW_8st_calls_removed"] = round(n_k / ndays, 1)
            car_h = train_h / ndays * CARS_PER_TRAIN
            per_dt[dt] = dict(car_h_per_day=round(car_h, 1),
                              usd_per_day=round(car_h * OE_PER_CAR_HOUR, 0),
                              **detail)
        annual = (5.0 * per_dt["weekday"]["usd_per_day"]
                  + 2.0 * per_dt["weekend"]["usd_per_day"]) / 7.0 * 365.0
        out[scen] = dict(per_day=per_dt, usd_per_year=round(annual, 0))
    return out


def rw_peak_tph(corridor) -> dict:
    """R+W trains per hour past 14 St by direction (weekday rep day): the
    Broadway LOCAL track load that D would double."""
    e14 = corridor._enc(("N", "14st"))
    out = {}
    for d in (0, 1):
        hrs = []
        for rt in ("R", "W"):
            km = corridor._keymat("weekday", rt, d)
            if km["n"] == 0:
                continue
            e, idx, kmax = km["enc"], np.arange(km["kmax"]), km["kmax"]
            p = e == e14
            pos = np.where(p, idx[None, :], kmax).min(axis=1)
            has = p.any(axis=1)
            dep = km["dep"][np.where(has)[0], pos[has]]
            hrs.extend(((dep[np.isfinite(dep)] % 1440) // 60).astype(int))
        cnt = np.bincount(np.asarray(hrs, dtype=int), minlength=24) if hrs \
            else np.zeros(24, dtype=int)
        h = int(np.argmax(cnt))
        out[f"dir{d}"] = dict(peak_hour=h, base_tph=int(cnt[h]),
                              d_tph=int(2 * cnt[h]))
    return out


# --------------------------------------------------------------------------- #
# self-tests                                                                    #
# --------------------------------------------------------------------------- #
def run_selftests(corridor, layers, shapes_all, meta):
    res = {}
    lw = layers["weekday"]
    m = lw.base
    # (a) base anchors (session-23 known-good)
    a = {}
    dw16 = m.dest_walk("16")
    ch = m.choose(("N", "14st"), ("N", "8st"),
                  ["L", "N", "Q", "R", "W", "4", "5", "6"], ["R", "W"],
                  8, 0.0, dw16)
    a["14st_8st"] = (ch[1], f"{ch[0][0]} {ch[0][1]}") if ch else (None, None)
    # (a2) session-29 owner-branch anchors: the real New Utrecht origin
    # (two branches from the SILVER spec in the demand meta). o_walk stays
    # 0 here - the connector is a rider-side constant the stream adds, not
    # part of the choice-model anchor; d_walk = raw alight walk (x2 by wp 2)
    for br in meta["silver"]["branches"]:
        ck = m.resolve(br["origin_complex"], br["origin_name"])
        for ap in ALIGHTS:
            ch = m.choose(ck, ("N", ap), list(br["routes"]),
                          ALIGHT_LABEL[ap], 8, 0.0, m.alight_walk(ap))
            a[f"silver{br['label'][0]}_{ap}"] = (
                (ch[1], f"{ch[0][0]} {ch[0][1]}") if ch else (None, None))
    for rt, d in (("N", 0), ("R", 0), ("R", 1), ("W", 0), ("W", 1)):
        h = m._head.get((rt, d), {}).get(m._E(("N", "8st")))
        a[f"hw_{rt}_dir{d}"] = (float(np.mean(h)), None) \
            if h is not None and len(h) else (None, None)
    res["anchors"] = {k: (round(v[0], 2) if v[0] is not None else None)
                      for k, v in a.items()}
    ok = True
    for k, v in a.items():
        if k in KNOWN_ANCHORS:
            ok &= v[0] is not None and abs(v[0] - KNOWN_ANCHORS[k]) < 0.05
    # the D branch alights ONLY at w4: the w4 node base stops [A32, D20]
    # exclude the 8/6 Av lines' W4/Union-Sq platform stops, so a D->W/R
    # transfer at W 4 St is inexpressible (dictionary gotcha #7); the N
    # branch likewise cannot reach w4 (N never calls it)
    ok &= a["silverD_w4"][0] is not None
    ok &= a["silverD_8st"][0] is None
    ok &= a["silverD_14st"][0] is None
    ok &= a["silverN_w4"][0] is None
    res["anchors_ok"] = bool(ok)
    # (b) scenario vs real hooked model. Every REAL option must be present in
    # the scenario layer with matching cost/wait/ride; scenario extras must
    # be the N-new-stop family (the measured-world-absent segments the
    # proxy creates, e.g. dir-1 8st endpoints under B/C/G — the real hooked
    # model literally cannot express those: Hooks adjust/kill existing
    # segments only).
    showcase = [(("N", "14st"), ("N", "8st")), (("C", "64"), ("N", "8st")),
                (("C", "74"), ("N", "8st"))]  # owner origin branches
    through = shapes_all[(shapes_all["dt"] == "weekday")
                         & (shapes_all["d_st"] == "")
                         & (shapes_all["o_st"] == "")].head(1)
    if len(through):
        tr = through.iloc[0]
        showcase.append((tr["o_key"], tr["d_key"]))
    bad_total, detail = 0, {}
    for scen in ("B", "C", "F", "G"):
        for dt in DTYPES:
            layer = layers[dt]
            p_st = layer.stop_pen["p_s"]
            tab120 = layer.tables(scen, p_st)
            mref = ChoiceModel(corridor, layer.hooks(scen, p_st),
                               day_type=dt, verbose=False)
            aug = layer.augment.get(scen)
            E = layer.base._E
            bad = 0
            for okey, dkey in showcase:
                o_set = ["L", "N", "Q", "R", "W", "4", "5", "6"]
                d_set = ["R", "W"]
                if okey in (("C", "64"), ("C", "74")):  # owner branch origins
                    o_set = ["D"] if okey == ("C", "64") else ["N"]
                if aug:
                    # aug holds ENCODED keys; the showcase endpoints are
                    # logical tuples, so compare encoded forms (idempotent)
                    if E(okey) in aug:
                        o_set = list(set(o_set) | {"N"})
                    if E(dkey) in aug:
                        d_set = list(set(d_set) | {"N"})
                mine = layer.options(okey, dkey, scen, o_set, d_set,
                                     0.0, 0.0, 2.0, tab120)
                ref = mref.options_for(okey, dkey, o_set, d_set, None,
                                       0.0, 0.0)
                # choice.py's same-route-transfer skip is dead code (its
                # `op[0][1]` indexes a CHARACTER of the "direct"/"transfer"
                # string), so ref carries redundant same-route transfers
                # that the layer (whose working rule drops them) does not.
                # They are strictly dominated (direct + wp*tpen, identical
                # running) and can never be argmin-chosen; normalize ref to
                # the same canonical set before comparing.
                directs = {(op[1], op[4]) for op, *_ in ref
                           if op[0] == "direct"}
                ref = [t for t in ref if not (
                    t[0][0] == "transfer" and t[0][1] == t[0][2]
                    and (t[0][1], t[0][4]) in directs)]
                refk = {(1 if op[0] == "transfer" else 0, op[1], op[2],
                         op[3], op[4]) for op, *_ in ref}
                mby = {(o["kind"], o["r1"], o["r2"], o["node"], o["dir"]): o
                       for o in mine}
                for op, c, w, r, tp in ref:
                    o2 = mby.get((1 if op[0] == "transfer" else 0, op[1],
                                  op[2], op[3], op[4]))
                    if o2 is None:
                        bad += 1
                        continue
                    # choice.py reports w1 as the transfer "wait" component
                    # (w2 lives in the cost, compared above); the layer's
                    # w1 is the same quantity for both option kinds
                    if not (np.isclose(o2["cost"], c, rtol=1e-6, atol=1e-9)
                            and np.isclose(o2["w1"], w, rtol=1e-6, atol=1e-9)
                            and np.isclose(o2["s1"] + o2["s2"], r,
                                           rtol=1e-6, atol=1e-9)):
                        bad += 1
                for key, o2 in mby.items():
                    if key not in refk and "N" not in (o2["r1"], o2["r2"]):
                        bad += 1  # extra that is not an N-new-stop option
            bad_total += bad
            detail[f"{scen}/{dt}"] = bad
    res["equivalence_mismatches"] = bad_total
    res["equivalence_detail"] = detail
    # (c) first-train strategy: the vectorized pass (strategy_base) must
    # equal the per-shape reference (ScenarioLayer.strategy_cost), and can
    # never cost MORE than the best single option (a lone route is w + c)
    sv = shapes_all[shapes_all["dt"] == "weekday"].head(1500) \
        .reset_index(drop=True)
    worst, above = 0.0, 0
    for scen in ("A", "B", "D", "F"):
        tabx = lw.tables(scen, None)
        pr = options_pass(lw, sv, scen, tabx)
        vec = strategy_base(pr, 2.0, len(sv))
        aug = lw.augment.get(scen)
        for i in range(len(sv)):
            row = sv.iloc[i]
            o_set, d_set = set_labels(row, aug)
            opts = lw.options(row["o_key"], row["d_key"], scen, o_set, d_set,
                              0.0, 0.0, 2.0, tabx)
            ref = lw.strategy_cost(opts, row["o_key"], 2.0)
            single = min((o["cost"] for o in opts), default=np.inf)
            if np.isfinite(ref) != np.isfinite(vec[i]):
                worst = np.inf
            elif np.isfinite(ref):
                worst = max(worst, abs(ref - vec[i]))
                above += int(ref > single + 1e-9)
    res["strategy_max_abs_diff_min"] = float(worst)
    res["strategy_above_single"] = int(above)
    res["strategy_ok"] = bool(worst < 1e-3 and above == 0)
    res["ok"] = bool(res["anchors_ok"] and bad_total == 0
                     and res["strategy_ok"])
    return res


# --------------------------------------------------------------------------- #
# report                                                                       #
# --------------------------------------------------------------------------- #
def write_report(path, meta_out, res, lever, showcase_cells, silver_rows,
                 latent_summary, runtime_s, grid, quick):
    L = []
    w = L.append
    w("8TH STREET STOP - PHASE 4 SCENARIO RUN")
    w("measured corridor (rep-day 2025 world) + 982,968-cell demand surface")
    w(f"built {meta_out['built']}   runtime {runtime_s/60:.1f} min"
      f"   git {meta_out.get('git_tip', '?')}"
      f"   n8st-variant {meta_out.get('n8st_variant', 'ctf')}"
      f"{'   [QUICK MODE]' if quick else ''}")
    w("")
    w("SCENARIO MENU (2025 = baseline; the data picks the winner)")
    for s in S.SCENARIO_ORDER:
        w(f"  {s:6s} {S.SCENARIOS[s]['name']}")
    w("")
    # headline grid point: the central assumptions (wp 2, p_campus x1,
    # scale 1.0, VoT $10/h) where the grid contains them, else the grid's
    # first values (quick-mode single-value grids). 2026-11-02: the header
    # previously hardcoded the quick-mode values while the row selection
    # used grid[...][0] (the minimum corner) in full mode.
    wp_h, pm_h = center(grid["wp"], 2.0), center(grid["pm"], 1.0)
    sc_h, vo_h = center(grid["scale"], 1.0), center(grid["vot"], 10.0)
    sp = meta_out["stop_penalty"]
    st_h = sp["p_s"]
    w(f"WAITS: {meta_out['waits']} ("
      + ("first train among the routes of one platform - scenarios.py 'Waits'"
         if meta_out["waits"] == "shared" else
         "each option waits for its own route - the pre-2026-12-04 model")
      + ")")
    w(f"STOP PENALTY: {st_h:.1f} s/stop, measured: (R/W local - N/Q express) "
      f"dep->dep per local stop, weekday 06-22 h")
    for b, v in sp["blocks"].items():
        dd = "; ".join(f"{k} local {x['local_min']:.2f} (n={x['n_local']}) vs "
                       f"express {x['express_min']:.2f} (n={x['n_express']}) "
                       f"-> {x['p_min'] * 60:.0f} s"
                       for k, x in v["per_dir"].items() if x["p_min"] is not None)
        w(f"  {b:11s} {v['p_min'] * 60:5.1f} s   [{dd}]"
          + ("   <- used" if b == "34st-14st" else "   (cross-check)"))
    w(f"  sweep {', '.join(f'{x:g}' for x in grid['stop_s'])} s; the same "
      f"value prices an added (B/C/G) and a removed (F/G) stop")
    w("")
    w(f"HEADLINE WELFARE (grid point: stop penalty {st_h:g} s, wp {wp_h:g}, "
      f"p_campus x{pm_h:g}, through-scale {sc_h:g}, VoT ${vo_h:g}/h; "
      f"annualized (5*mean(wd)+2*we)/7)")
    hdr = (f"  {'scen':6s}{'arch':10s}{'dmin/day':>12s}{'$/day':>9s}"
           f"{'student $/day':>15s}{'latent $/day':>14s}{'annual $':>12s}")
    w(hdr)
    w("  " + "-" * (len(hdr) - 2))
    def fmt_row(r):
        dw_def = st_h if uses_stop(r.scenario) else "na"
        if (abs(r.wp - wp_h) < 1e-9
                and abs(r.p_mult - pm_h) < 1e-9
                and abs(r.through_scale - sc_h) < 1e-9
                and abs(r.vot - vo_h) < 1e-9
                and str(r.stop_s) == str(dw_def)):
            annual = (r.dusd_per_day * annual_weight(r.archetype)
                      + r.latent_usd_per_day
                      * (5.0 / 7.0 if r.archetype != "weekend" else 0.0))
            w(f"  {r.scenario:6s}{r.archetype:10s}{r.dmin_per_day:12.0f}"
              f"{r.dusd_per_day:9.0f}{r.dstu_usd_per_day:15.0f}"
              f"{r.latent_usd_per_day:14.0f}{annual:12.0f}")
    for r in res.itertuples():
        fmt_row(r)
    w("")
    # ---- existing riders vs operating cost (the headline grid point)
    led = meta_out["operating_ledger"]
    w("NET OF OPERATING COST (existing riders, headline grid point; operating")
    w(f"cost = car-hours added (+) or saved (-) x ${OE_PER_CAR_HOUR:.2f}/car-hour,")
    w("NTD 2024 MTA NYCT heavy rail, fully allocated; "
      f"{CARS_PER_TRAIN}-car trains; $M/yr)")
    hdr2 = (f"  {'scen':6s}{'riders $M/yr':>14s}{'car-h/wkday':>13s}"
            f"{'op cost $M/yr':>15s}{'net $M/yr':>11s}{'break-even VoT':>16s}")
    w(hdr2)
    w("  " + "-" * (len(hdr2) - 2))
    for scen in S.SCENARIO_ORDER:
        dw_def = st_h if uses_stop(scen) else "na"
        rr = res[(res["scenario"] == scen) & (abs(res["wp"] - wp_h) < 1e-9)
                 & (abs(res["p_mult"] - pm_h) < 1e-9)
                 & (abs(res["through_scale"] - sc_h) < 1e-9)
                 & (abs(res["vot"] - vo_h) < 1e-9)
                 & (res["stop_s"].astype(str) == str(dw_def))]
        if not len(rr):
            continue
        aw = rr["archetype"].map(annual_weight)
        usd_yr = float((rr["dusd_per_day"] * aw).sum()) * 365.0
        min_yr = float((rr["dmin_per_day"] * aw).sum()) * 365.0
        op = led[scen]["usd_per_year"]
        # break-even VoT: the value of time at which the rider minutes pay
        # for the operating cost (only when one side gains and one pays)
        if op > 0 and min_yr > 0:
            be = f"${op / (min_yr / 60.0):,.0f}/h"
        elif op < 0 and min_yr < 0:
            be = f"${op / (min_yr / 60.0):,.0f}/h"
        else:
            be = "--"
        w(f"  {scen:6s}{usd_yr / 1e6:14.1f}"
          f"{led[scen]['per_day']['weekday']['car_h_per_day']:13.0f}"
          f"{op / 1e6:15.1f}{(usd_yr - op) / 1e6:11.1f}{be:>16s}")
    cap = meta_out["capacity_rw_14st"]
    kw2 = meta_out.get("sensitivity_wait_x2") or {}
    if kw2:
        w("  waiting valued at 2x riding (USDOT out-of-vehicle rule), riders $M/yr: "
          + ", ".join(f"{k} {v['usd_per_year'] / 1e6:+.1f}" for k, v in kw2.items()
                      if k != "A"))
    w("  break-even VoT: the value of an hour at which the rider time just pays")
    w("  the operating cost (F/G: the hour value below which the cost saving")
    w("  outweighs the riders' loss). For scale: USDOT BCA guidance (2025")
    w("  update, 2023 $) values personal travel time at $19.40/h.")
    w("  D capacity: R+W trains/hour past 14 St on the Broadway local track, "
      "weekday peak hour: " + "; ".join(
          f"{k} {v['base_tph']} -> {v['d_tph']} under D ({v['peak_hour']:02d}h)"
          for k, v in cap.items())
      + " - check signal and terminal capacity before treating D as buildable")
    w("")
    w("8AM LEVER COMPARISON (expected wait at 8 St per lever, min; shuttle =")
    w("session-11 715B-hub median; the 8am MC showcase is in scenarios_meta)")
    w("  " + f"{'lever':26s}" + "".join(f"{s:>8s}" for s in S.SCENARIO_ORDER))
    for line, row in lever.items():
        w("  " + f"{line:26s}" + "".join(
            f"{v:8.2f}" if v is not None else f"{'--':>8s}" for v in row))
    w("")
    w("SHOWCASE CELLS (cost min, o/d walks excluded)")
    for name, rows in showcase_cells.items():
        w(f"  {name}:")
        for s, v in rows.items():
            w(f"    {s:6s} {v}")
    w("")
    w("SILVER DOOR STREAM (owner commute, 1 rider/day, weekday, wp 1 = CLOCK")
    w("TIME; home = 18th Ave & 72nd St, New Utrecht/Bay Ridge; two origin")
    w("branches, each with its measured connector walk; door-to-door =")
    w("connector + transit + final walk to the Silver Center door at face")
    w("value (the 2x rule is the system-welfare valuation, not this stream);")
    w("BEST = min across branches; 'today' = the anchor branch the owner rides")
    w("(session 33 calibration vs the owner's observed ~60-min commute)")
    for r in silver_rows:
        w("  " + "   ".join(str(x) for x in r))
    w("")
    w("LATENT STREAMS (B/C/G: the N gains 8st on weekday day)")
    for r in latent_summary:
        w("  " + "   ".join(str(x) for x in r))
    w("")
    w("CAVEATS (read before quoting any number)")
    for c in meta_out["caveats"]:
        w("  - " + c)
    w("")
    w(f"SELF-TESTS: ok={meta_out['selftest'].get('ok')} "
      f"anchors_ok={meta_out['selftest'].get('anchors_ok')} "
      f"mismatches={meta_out['selftest'].get('equivalence_mismatches')}")
    with open(path, "w") as f:
        f.write("\n".join(L) + "\n")


# --------------------------------------------------------------------------- #
# main                                                                         #
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true",
                    help="reduced grid + top shapes only (dev loop)")
    ap.add_argument("--n8st-variant", choices=["ctf", "weekend", "raw"],
                    default="ctf",
                    help="session-33 8st/prince night-bias rebaseline source: "
                         "ctf = all-day local counterfactual (R/W weekday "
                         "spans, the Brooklyn composite) - canonical, matches "
                         "the owner's ~33 min; weekend = measured all-day "
                         "weekend N local (36.35) - sensitivity; raw = "
                         "pre-session-33 (the 4-trip 10pm pool, 42.29)")
    ap.add_argument("--waits", choices=["shared", "single"], default="shared",
                    help="shared = the first-train strategy over the routes "
                         "of one platform (canonical since 2026-12-04); "
                         "single = the pre-fix per-option minimum (each "
                         "option waits for its own route)")
    args = ap.parse_args()
    t0 = time.time()

    # ------------------------------------------------------------- corridor
    log("building corridor v2 (measured rep-day world) ...")
    t1 = time.time()
    corridor = Corridor(verbose=True)
    log(f"corridor built in {time.time() - t1:.0f}s")
    stop_pen = S.measure_stop_penalty(corridor)
    p_s = stop_pen["p_s"]
    log(f"stop penalty (measured, timetable): {p_s:.1f} s/stop "
        + "; ".join(f"{b}: {v['p_min'] * 60:.1f} s" for b, v in
                    stop_pen["blocks"].items() if v["p_min"] is not None))
    grid = make_grid(args.quick, p_s)
    log(f"grid: {grid}   waits: {args.waits}")
    wp_c, pm_c = center(grid["wp"], 2.0), center(grid["pm"], 1.0)
    sc_c, vo_c = center(grid["scale"], 1.0), center(grid["vot"], 10.0)
    fn_c = center(grid["f_new"], 0.5)

    meta = S.load_meta()
    tab, m0 = S.load_demand(corridor)
    tab, shapes_all = S.load_shapes(tab)
    shapes_all = shapes_all.reset_index(drop=True)
    if args.quick:
        keep = []
        for dt in DTYPES:
            idx = shapes_all.index[shapes_all["dt"] == dt]
            keep.extend(int(i) for i in
                        shapes_all.loc[idx].sort_values("rides",
                                                        ascending=False).index[:3000])
        shapes_all = shapes_all.loc[sorted(set(keep))].reset_index(drop=True)
        log(f"quick mode: {len(shapes_all):,} shapes")

    shapes = {}
    for dt in DTYPES:
        sv = shapes_all[shapes_all["dt"] == dt].reset_index(drop=True).copy()
        sv["sid"] = sv["shape_id"]
        shapes[dt] = sv
        log(f"  {dt}: {len(sv):,} shapes, {sv['rides'].sum():,.0f} riders/day")

    rides_arch, stu_by_sid = shape_weights(tab, meta)
    log(f"weights ready: {len(shapes_all):,} shapes, "
        f"{tab['rides'].sum():,.0f} rides/day total")

    # ---------------------------------------------------------- layers
    t1 = time.time()
    layers = {dt: S.ScenarioLayer(corridor, dt, verbose=True,
                                  n8src=args.n8st_variant) for dt in DTYPES}
    log(f"layers in {time.time() - t1:.1f}s (n8st-variant={args.n8st_variant})")

    # ------------------------------------------------------ self-tests
    # (run BEFORE the long passes: the fidelity gate must fail fast)
    t1 = time.time()
    selftest = run_selftests(corridor, layers, shapes_all, meta)
    log(f"self-tests in {time.time() - t1:.1f}s: ok={selftest['ok']} "
        f"anchors_ok={selftest['anchors_ok']} "
        f"mismatches={selftest['equivalence_mismatches']} "
        f"{selftest['equivalence_detail']} strategy: max|vec-ref|="
        f"{selftest['strategy_max_abs_diff_min']:.2e} min, above-single="
        f"{selftest['strategy_above_single']}")
    if not selftest["ok"]:
        log("WARNING: self-test gate FAILED - the scenario primitives are not")
        log("like-for-like with the real hooked model; do not quote results.")

    # ------------------------------------------------- adjustment tables
    t1 = time.time()
    tables = {}
    for dt, layer in layers.items():
        for scen in S.SCENARIO_ORDER:
            for dw in st_grid(scen, grid):
                tables[(dt, scen, dw)] = layer.tables(scen, dw)
    log(f"tables in {time.time() - t1:.1f}s ({len(tables)} built)")

    # ------------------------------------------------------ options passes
    t1 = time.time()
    pass_cache, n_pass = {}, 0
    for dt, layer in layers.items():
        for scen in S.SCENARIO_ORDER:
            for dw in st_grid(scen, grid):
                t1p = time.time()
                pass_cache[(dt, scen, dw)] = options_pass(
                    layer, shapes[dt], scen, tables[(dt, scen, dw)])
                pr = pass_cache[(dt, scen, dw)]
                n_pass += 1
                log(f"  pass {dt:8s} {scen:5s} stop={str(dw):>5s}: "
                    f"{time.time() - t1p:.1f}s  {int(pr['nopts'].sum()):,} options"
                    f"  unserved={int((pr['nopts'] == 0).sum()):,}")
    log(f"option passes done in {time.time() - t1:.0f}s ({n_pass} passes)")

    # -------------------------------------------------------- best costs
    t1 = time.time()
    best = {}
    for dt, layer in layers.items():
        sview = shapes[dt]
        dw_mean = sview["dw_mean"].to_numpy(float)
        p_base = sview["ap"].map(P_BASE).to_numpy(float)
        for scen in S.SCENARIO_ORDER:
            for dw in st_grid(scen, grid):
                for wp in grid["wp"]:
                    for pm in grid["pm"]:
                        bc = best_costs(pass_cache[(dt, scen, dw)], sview,
                                        wp, pm, dw_mean, p_base, args.waits)
                        cost = bc["cost"]
                        if S.SCENARIOS[scen]["kill"]:
                            cost = eightst_fallback(layer, sview, scen, wp, pm,
                                                    dw_mean, p_base,
                                                    tables[(dt, scen, dw)],
                                                    bc["cost"], args.waits)
                        best[(scen, dt, wp, pm, dw)] = dict(
                            bc, cost=cost)
    log(f"best-cost assembly in {time.time() - t1:.0f}s")

    # ------------------------------------------------------------- welfare
    t1 = time.time()
    res_rows = []
    e_delta_cache = {}
    for scen in S.SCENARIO_ORDER:
        spec = S.SCENARIOS[scen]
        for arch in ARCHES:
            for dw in st_grid(scen, grid):
                for wp in grid["wp"]:
                    for pm in grid["pm"]:
                        for scale in grid["scale"]:
                            for vot in grid["vot"]:
                                dmin = dstu = 0.0
                                for dt in DTYPES:
                                    sview = shapes[dt]
                                    sid = sview["sid"].to_numpy()
                                    ra = rides_arch[arch].reindex(sid).fillna(
                                        0.0).to_numpy() * scale
                                    sa = stu_by_sid.reindex(sid).fillna(
                                        0.0).to_numpy() * scale
                                    b = best[(scen, dt, wp, pm, dw)]
                                    # A never depends on dwell -> dw key None
                                    ba = best[("A", dt, wp, pm, None)]
                                    cs, ca = b["cost"].copy(), ba["cost"]
                                    if spec["shuttle"]:
                                        ck = (scen, dt, arch, wp, pm)
                                        if ck not in e_delta_cache:
                                            e_delta_cache[ck] = e_lastmile_delta(
                                                layers[dt], sview, scen, arch,
                                                spec["shuttle"], wp, pm,
                                                sview["dw_mean"].to_numpy(float),
                                                sview["ap"].map(P_BASE).to_numpy(
                                                    float),
                                                tables[(dt, scen, dw)],
                                                args.waits)
                                        cs = cs + e_delta_cache[ck]
                                    # infeasibility rules: A infeasible -> 0
                                    # benefit (no WTP evidence for captured
                                    # demand); S infeasible -> lose the full
                                    # current cost (documented lower bound)
                                    with np.errstate(invalid="ignore"):
                                        delta = np.where(
                                            np.isfinite(ca) & np.isfinite(
                                                cs),
                                            ca - cs,
                                            np.where(np.isfinite(ca),
                                                     -ca, 0.0))
                                    dmin += float((ra * delta).sum())
                                    dstu += float((sa * delta).sum())
                                res_rows.append(dict(
                                    scenario=scen, archetype=arch,
                                    stop_s=("na" if dw is None else dw),
                                    wp=wp, p_mult=pm, through_scale=scale,
                                    vot=vot,
                                    dmin_per_day=dmin,
                                    dstu_min_per_day=dstu,
                                    dusd_per_day=dmin * vot / 60.0,
                                    dstu_usd_per_day=dstu * vot / 60.0))
    res = pd.DataFrame(res_rows)
    log(f"welfare aggregation in {time.time() - t1:.0f}s "
        f"({len(res):,} result rows)")

    # ------------------------------ sensitivity: waiting valued at 2x riding
    # (USDOT BCA guidance values walking/waiting/transfer time at twice the
    # in-vehicle rate). Headline grid point only; existing riders; E is
    # skipped (its shuttle overlay waits are not re-weighted).
    sens_kw2 = {}
    if args.waits == "shared":
        t1 = time.time()
        kw = 2.0
        bk = {}
        for dt, layer in layers.items():
            sview = shapes[dt]
            dwm = sview["dw_mean"].to_numpy(float)
            pb = sview["ap"].map(P_BASE).to_numpy(float)
            for scen in S.SCENARIO_ORDER:
                if S.SCENARIOS[scen]["shuttle"]:
                    continue
                st = p_s if uses_stop(scen) else None
                c = best_costs(pass_cache[(dt, scen, st)], sview, wp_c, pm_c,
                               dwm, pb, "shared", kw)["cost"]
                if S.SCENARIOS[scen]["kill"]:
                    c = eightst_fallback(layer, sview, scen, wp_c, pm_c, dwm,
                                         pb, tables[(dt, scen, st)], c,
                                         "shared", kw)
                bk[(scen, dt)] = c
        for scen in S.SCENARIO_ORDER:
            if S.SCENARIOS[scen]["shuttle"]:
                continue
            per_arch = {}
            for arch in ARCHES:
                dmin = 0.0
                for dt in DTYPES:
                    sid = shapes[dt]["sid"].to_numpy()
                    ra = rides_arch[arch].reindex(sid).fillna(0.0).to_numpy() * sc_c
                    ca, cs = bk[("A", dt)], bk[(scen, dt)]
                    with np.errstate(invalid="ignore"):
                        delta = np.where(np.isfinite(ca) & np.isfinite(cs), ca - cs,
                                         np.where(np.isfinite(ca), -ca, 0.0))
                    dmin += float((ra * delta).sum())
                per_arch[arch] = dmin
            yr_min = sum(per_arch[a] * annual_weight(a) for a in ARCHES) * 365.0
            sens_kw2[scen] = dict(min_per_day=per_arch, min_per_year=yr_min,
                                  usd_per_year=yr_min * vo_c / 60.0)
        log(f"wait-x2 sensitivity in {time.time() - t1:.0f}s: " + ", ".join(
            f"{k} ${v['usd_per_year'] / 1e6:+.1f}M/yr" for k, v in sens_kw2.items()))

    # ---------------------------------------------------------- latent
    # B/C/G weekday-day latent: session-11 S-stream hourly counts x the 8st
    # OD partner mix (shares from the demand table); per partner benefit =
    # (1-f_new)*max(0, alt_A - new_S) + f_new*max(0, WTP90 - new_S) with
    # WTP90 = the p90 of served partners' current cost (unserved partners:
    # the shifted part is 0 - documented proxy).
    t1 = time.time()
    sstream = meta["latent_hourly"]
    sview = shapes["weekday"]
    o8 = (sview["o_st"].to_numpy() == "8st")
    d8 = (sview["d_st"].to_numpy() == "8st")
    rides_wd = sview["rides"].to_numpy()
    sstream_daily = {s: (float(np.sum([sstream[s][str(h)][0] for h in range(6, 22)])),
                         float(np.sum([sstream[s][str(h)][1] for h in range(6, 22)])))
                     for s in sstream}
    lat_rows = []
    for scen in ("B", "C", "G"):
        for sname, (tot_board, tot_alight) in sstream_daily.items():
            hourly_b = np.array([sstream[sname][str(h)][0] for h in range(6, 22)])
            hourly_a = np.array([sstream[sname][str(h)][1] for h in range(6, 22)])
            for arch in WD_ARCHES:
                for dw in grid["stop_s"]:
                    for wp in grid["wp"]:
                        for pm in grid["pm"]:
                            for vot in grid["vot"]:
                                for fn in grid["f_new"]:
                                    b = best[(scen, "weekday", wp, pm, dw)]
                                    ba = best[("A", "weekday", wp, pm, None)]
                                    cs, ca = b["cost"], ba["cost"]
                                    dmin_lat = 0.0
                                    for mm, nside in ((o8, hourly_b),
                                                      (d8, hourly_a)):
                                        cm, nm, rm = ca[mm], cs[mm], rides_wd[mm]
                                        if not np.isfinite(cm).any() \
                                                and not np.isfinite(nm).any():
                                            continue
                                        wtp90 = float(np.percentile(
                                            cm[np.isfinite(cm)], 90)) \
                                            if np.isfinite(cm).any() else 0.0
                                        with np.errstate(invalid="ignore"):
                                            ben = np.where(
                                                np.isfinite(cm)
                                                & np.isfinite(nm),
                                                (1 - fn) * np.maximum(
                                                    0.0, cm - nm)
                                                + fn * np.maximum(
                                                    0.0, wtp90 - nm),
                                                np.where(np.isfinite(nm),
                                                         fn * np.maximum(
                                                             0.0, wtp90 - nm),
                                                         0.0))
                                        wr = rm / max(float(rm.sum()), 1e-9)
                                        dmin_lat += float(np.sum(wr * ben)) \
                                            * float(nside.sum())
                                    lat_rows.append(dict(
                                        scenario=scen, s_stream=sname,
                                        archetype=arch, stop_s=dw, wp=wp,
                                        p_mult=pm, vot=vot, f_new=fn,
                                        latent_min_per_day=dmin_lat,
                                        latent_usd_per_day=dmin_lat * vot / 60.0))
    latent = pd.DataFrame(lat_rows)
    res["latent_min_per_day"] = 0.0
    res["latent_usd_per_day"] = 0.0
    if len(latent):
        # f_new is a share, not a partition: the res rows carry NO f_new
        # dimension, so each row's latent is the canonical (center) value,
        # NOT a sum over the sweep (the benefit is linear in f_new, so a
        # sum over {0.25, 0.5, 0.75} would triple-count it: 3x the center).
        piv = (latent[latent["f_new"] == fn_c]
               .groupby(["scenario", "archetype", "stop_s", "wp",
                         "p_mult", "vot"], as_index=False)[
                   ["latent_min_per_day", "latent_usd_per_day"]].sum())
        lat_map = {}
        for r in piv.itertuples():
            lat_map[(r.scenario, r.archetype, r.stop_s, r.wp, r.p_mult,
                      r.vot)] = (r.latent_min_per_day, r.latent_usd_per_day)
        res["latent_min_per_day"] = [
            lat_map.get((r.scenario, r.archetype, r.stop_s, r.wp, r.p_mult,
                          r.vot), (0.0, 0.0))[0]
            for r in res.itertuples()]
        res["latent_usd_per_day"] = [
            lat_map.get((r.scenario, r.archetype, r.stop_s, r.wp, r.p_mult,
                          r.vot), (0.0, 0.0))[1]
            for r in res.itertuples()]
    log(f"latent streams done in {time.time() - t1:.1f}s ({len(latent):,} rows)")

    # ------------------------------------------------------ 8am lever
    lever = {}
    for line in ("N", "R", "W", "Q"):
        row = []
        for scen in S.SCENARIO_ORDER:
            stab = tables[("weekday", scen,
                           p_s if uses_stop(scen) else None)]
            hs = [layers["weekday"].headway(line, d,
                                            layers["weekday"].base._E(("N", "8st")),
                                            scen, stab) for d in (0, 1)]
            hs = [h for h in hs if h is not None]
            row.append(float(np.mean(hs)) if hs else None)
        lever[line] = row
    lever["shuttle (as-is)"] = [10.0 if s != "E_rs" else None
                                for s in S.SCENARIO_ORDER]
    lever["shuttle (re-serviced)"] = [2.5 if s != "E_as" else None
                                      for s in S.SCENARIO_ORDER]
    log("8am lever table done")

    # -------------------------------------------------------- showcase
    silver = meta["silver"]
    showcase_cells = {}
    for name, okey, dkey in (("14st->8st (8am cell)", ("N", "14st"),
                             ("N", "8st")),
                            ("8st->14st", ("N", "8st"), ("N", "14st")),
                            ("silver D 71st->8st (8am cell)", ("C", "64"),
                             ("N", "8st")),
                            ("silver N 18av->8st (8am cell)", ("C", "74"),
                             ("N", "8st"))):
        rows = {}
        for scen in S.SCENARIO_ORDER:
            stab = tables[("weekday", scen,
                           p_s if uses_stop(scen) else None)]
            # 14st->8st uses the stops.txt labels (the real 602->16 cell);
            # the silver cell uses the choice-__main__ anchor call;
            # 8st->14st is the same pair with the ORIENTATION flipped
            # (o = 8st label, d = 14st label). 2026-11-02: the flipped cell
            # previously reused the 14st->8st pair, which kept N out of the
            # 14st DEST label under G and mis-reported the cell UNSERVED
            # (the engine itself was unaffected - the welfare grid uses the
            # per-row demand labels, not these hardcoded showcase labels).
            owner_br = next((b for b in silver["branches"]
                             if b["origin_complex"] == okey[1]), None) \
                if okey[0] == "C" else None
            if owner_br is not None:
                o_set, d_set = list(owner_br["routes"]), list(ALIGHT_LABEL["8st"])
            elif dkey == ("N", "8st"):
                o_set, d_set = ["L", "N", "Q", "R", "W", "4", "5", "6"], ["R", "W"]
            else:
                o_set, d_set = ["R", "W"], ["L", "N", "Q", "R", "W", "4", "5", "6"]
            aug = layers["weekday"].augment.get(scen)
            if aug:
                # aug holds ENCODED keys; the showcase endpoints are logical
                # tuples, so compare encoded forms (_E is idempotent)
                E = layers["weekday"].base._E
                if E(okey) in aug:
                    o_set = list(set(o_set) | {"N"})
                if E(dkey) in aug:
                    d_set = list(set(d_set) | {"N"})
            dwalk = (layers["weekday"].base.alight_walk("8st")
                     if owner_br is not None
                     else layers["weekday"].base.dest_walk("16")
                     if dkey == ("N", "8st") else 0.0)
            opts = layers["weekday"].options(okey, dkey, scen, o_set, d_set,
                                             0.0, dwalk, 2.0, stab)
            if opts:
                b = min(opts, key=lambda o: o["cost"])
                # first-train strategy cost (o walk 0; the d walk added)
                opts0 = layers["weekday"].options(okey, dkey, scen, o_set,
                                                  d_set, 0.0, 0.0, 2.0, stab)
                strat = layers["weekday"].strategy_cost(opts0, okey, 2.0) \
                    + 2.0 * dwalk
                rows[scen] = (f"cost={b['cost']:.2f} best={b['r1']}"
                              f"{'->' + b['r2'] if b['r2'] else ''}"
                              f"{'@' + b['node'] if b['node'] else ''} "
                              f"(wait {b['w1'] + (b['w2'] if b['r1'] != b['r2'] else 0):.1f}"
                              f" ride {b['s1'] + b['s2']:.1f})"
                              f"   first-train strategy cost={strat:.2f}")
            else:
                rows[scen] = "UNSERVED"
        showcase_cells[name] = rows
    log("showcase cells done")

    # -------------------------------------------------------- silver stream
    # Owner's real commute (session 29): two branches from 18th Ave &
    # 72nd St, New Utrecht - D @ 71 St (complex 64) + N @ 18 Av (complex
    # 74). Session 33 (owner calibration against the observed ~60-min
    # door-to-door): this stream speaks CLOCK TIME - wp = 1.0 (1 min walk
    # costs 1 min; the 2x rule is a WELFARE valuation for the system grid,
    # not the owner's clock). cost = o_walk + transit + d_walk at face
    # value, so the numbers are comparable to the owner's lived ~60 min.
    # The system-welfare grid keeps wp 2 (owner instruction: personal
    # calibration separate from system welfare). Per branch: lw.options
    # with o_walk = the measured connector (6.8 / 7.9 min, scenario-
    # invariant) and d_walk = the RAW alight walk (x wp = 1.0; the v1
    # stream passed wp*ow AND wp - a wp^2 double-count, fixed session 29).
    # Analytic best per branch; the reported personal number = the better
    # branch. MC = the real hooked model on that best option (also
    # walk_penalty=1.0), hour-filtered; for the owner cell the analytic
    # best is a measured segment in every scenario (the base reach carries
    # the 4 local sliver trips for the N 18av->8st leg, re-baselined by
    # the session-33 night-bias fix), so the MC realizes it.
    lw = layers["weekday"]
    silver_rows = []
    for scen in S.SCENARIO_ORDER:
        wp = 1.0  # session 33: clock time (the welfare grid keeps wp_c = 2)
        dw = p_s if uses_stop(scen) else None
        stab = tables[("weekday", scen, dw)]
        per_branch, bits = {}, []
        for br in silver["branches"]:
            ckey = lw.base.resolve(br["origin_complex"], br["origin_name"])
            costs = {}
            for ap in ALIGHTS:
                akey = lw.base._E(("N", ap))
                ow = lw.base.alight_walk(ap)
                d_set = list(ALIGHT_LABEL[ap])
                if (scen in ("B", "C", "G")) and ap == "8st" \
                        and "N" not in d_set:
                    d_set.append("N")
                opts = lw.options(ckey, akey, scen, list(br["routes"]),
                                  d_set, br["o_walk"], ow, wp, stab)
                if opts:
                    b = min(opts, key=lambda o: o["cost"])
                    costs[ap] = (b["cost"], b)
            per_branch[br["label"]] = (ckey, costs)
            if not costs:
                bits.append(f"{br['label']}: UNSERVED")
                continue
            bap = min(costs, key=lambda k: costs[k][0])
            cost, op = costs[bap]
            kind = "direct" if op["kind"] == 0 else \
                f"xfer {op['r1']}->{op['r2']}@{op['node']}"
            bits.append(f"{br['label']}: {bap} {cost:.1f} ({kind})")
        best_lab = None
        for br in silver["branches"]:
            ckey, costs = per_branch[br["label"]]
            if not costs:
                continue
            bap = min(costs, key=lambda k: costs[k][0])
            if best_lab is None or costs[bap][0] < \
                    per_branch[best_lab][1][
                        min(per_branch[best_lab][1],
                            key=lambda k: per_branch[best_lab][1][k][0])][0]:
                best_lab = br["label"]
        row = [f"{scen:5s} " + "   ".join(bits)]
        if best_lab:
            br = next(b for b in silver["branches"] if b["label"] == best_lab)
            ckey, costs = per_branch[best_lab]
            bap = min(costs, key=lambda k: costs[k][0])
            best_cost, best_op = costs[bap]
            tail = ""
            anchor = silver.get("anchor_branch")
            if anchor in per_branch and per_branch[anchor][1] \
                    and best_lab != anchor:
                acost = per_branch[anchor][1]
                aap = min(acost, key=lambda k: acost[k][0])
                tail = f"   today({anchor}): {acost[aap][0]:.1f}"
            row.append(f"BEST {best_lab} -> {bap} {best_cost:.1f} min"
                       f"{tail}")
            ow = lw.base.alight_walk(bap)
            mref = ChoiceModel(corridor, lw.hooks(scen, dw if dw is not None
                                                  else p_s),
                               day_type="weekday", walk_penalty=1.0,
                               verbose=False)  # wp 1 = clock time (session 33)
            akey = lw.base._E(("N", bap))
            # MC the LAYER's analytic best option directly (mc_cost takes the
            # option identity; no choose re-derivation). 2026-11-03: the v1
            # stream re-chose the best via the hooked model, but choice.py's
            # same-route-transfer skip is dead code (its op[0][1] indexes a
            # CHARACTER of the "direct"/"transfer" string), so the hooked
            # model also offers phantom same-route transfers (N->N@canal
            # under B: 4.5 min cheaper than the layer's best) whose second
            # leg - the N canal->8st sliver, a 4-trip night pool - has no
            # 8am/5pm samples, so the MC came out None and the row silently
            # lost its MC pass. The analytic best is the scenario number, so
            # the MC should describe it.
            op = (("direct" if best_op["kind"] == 0 else "transfer"),
                  best_op["r1"], best_op["r2"], best_op["node"],
                  best_op["dir"])
            mc_bits = []
            for hour in silver["hours"]:
                mc = mref.mc_cost((op, 0.0, 0.0, 0.0, 0.0), ckey, akey,
                                  hour, br["o_walk"], ow)
                if mc is not None:
                    mc_bits.append(
                        f"MC{hour:02d}h p50={np.median(mc):5.1f}"
                        f" p90={np.percentile(mc, 90):5.1f}")
            if mc_bits:
                row.append("   ".join(mc_bits))
        silver_rows.append(row)
    log("silver stream done")

    # ---------------------------------------------------- latent summary
    latent_summary = []
    if len(latent):
        for r in latent[(latent["vot"] == vo_c)
                        & (latent["f_new"] == fn_c)
                        & (latent["wp"] == wp_c)
                        & (latent["p_mult"] == pm_c)
                        & (latent["stop_s"] == p_s)].itertuples():
            latent_summary.append(
                [f"{r.scenario} {r.s_stream:9s} {r.archetype:9s} "
                 f"latent={r.latent_min_per_day:9.0f} min/day "
                 f"(${r.latent_usd_per_day:8.0f}/day)"])
    log("latent summary done")

    # ------------------------------------------- operating cost + capacity
    ledger = operating_ledger(corridor, p_s)
    cap = rw_peak_tph(corridor)
    log("operating ledger ($M/yr, + = cost): " + ", ".join(
        f"{k} {v['usd_per_year'] / 1e6:+.2f}" for k, v in ledger.items()))
    log(f"R+W peak tph past 14 St: {cap}")

    # -------------------------------------------------------------- out
    os.makedirs(os.path.join(PROJECT, "data", "processed"), exist_ok=True)
    os.makedirs(os.path.join(PROJECT, "reports"), exist_ok=True)
    res.to_csv(os.path.join(PROJECT, "data", "processed",
                            "scenarios_results.csv"), index=False)

    key_stats = {}
    for scen in S.SCENARIO_ORDER:
        r = res[(res["scenario"] == scen) & (res["vot"] == vo_c)
                & ((res["stop_s"].astype(str) == str(p_s))
                   | (res["stop_s"].astype(str) == "na"))]
        if not len(r):
            continue
        v = r["dusd_per_day"].to_numpy()
        key_stats[scen] = dict(n_points=int(len(v)),
                               min=float(np.min(v)), max=float(np.max(v)),
                               median=float(np.median(v)),
                               positive_share=float((v > 0).mean()))

    # base-A service coverage, from the pass cache (zero extra cost):
    # shapes with zero options in scenario A. They are structurally unserved
    # in EVERY scenario (A-G only touch 8st/N/R-W service), so they cancel
    # in scenario deltas; absolute levels are over the served set only.
    # Must be computed BEFORE the caveats list, which interpolates it.
    unserved = {}
    for dt in DTYPES:
        pr = pass_cache[(dt, "A", st_grid("A", grid)[0])]
        nsh = int((pr["nopts"] == 0).sum())
        if nsh:
            us_rides = float(shapes[dt].loc[pr["nopts"] == 0, "rides"].sum())
        else:
            us_rides = 0.0
        unserved[dt] = dict(n_shapes=nsh,
                            rides_per_day=us_rides,
                            share_of_rides=us_rides / max(
                                float(shapes[dt]["rides"].sum()), 1e-9))

    caveats = [
        "all times are PUBLISHED (planned) service - no delays, crowding, or bunching; the scenario delta is the clean scheduled effect",
        (f"session-33 8st night-bias rebaseline (n8st-variant = {args.n8st_variant}): "
         "8st/prince-endpoint N segment pools that are a <=12-trip night sliver of the "
         "measured local service (weekday: the 4-trip 10pm pool; 18Av->8st = 42.29 min "
         "measured) are re-baselined to the all-day counterfactual (ctf: R/W weekday "
         "all-day local spans + the Brooklyn composite, 18Av->8st = 33.9 min ~= the "
         "owner's ~33-min own estimate; weekend: the measured all-day weekend N local, "
         "36.35 min; raw: no re-baseline). Session-34 direction fix: the sliver is "
         "PAIR-SPECIFIC - slower on long Brooklyn->8st runs but faster on adjacent "
         "8st/prince blocks and the 8st->far-north through-blocks, so B/C/G costs move "
         "in BOTH directions (204 segments re-baselined on weekday dir0; 0 elsewhere); "
         "the base model (anchors, scenario A) and the R/W kill side (F) are untouched"),
        f"base-A service coverage: {unserved['weekday']['share_of_rides']:.1%} of weekday rides / {unserved['weekend']['share_of_rides']:.1%} of weekend rides are structurally unserved in EVERY scenario (the 424-complex demand grid spans all of NYC; the model is direct-or-one-transfer over the 11-node BMT corridor, and node keys like '34st' conflate the Herald/Penn station complexes, so a complex's own route label can fail to match its resolved key's measured callers) - these cancel in scenario deltas and only bound absolute levels; see DATA_DICTIONARY use_stops.json (Session 18: the 32-stop node slice alone left 95.8% unserved)",
        "day-level expected waits; the 8am/5pm Monte-Carlo showcase (mc_size 300, seed 20261030) is the hour-filtered view (the day-vs-peak wait difference is ~10-20% on the BMT locals)",
        ("waits (" + args.waits + "): " + (
            "riders board the FIRST train among the attractive routes of one platform (the common-lines optimal strategy, at the origin and at the transfer node; one platform = the same GTFS base stop id at the key, per direction). Each route's wait stays E[H]/2 and the set's wait is 1/sum(1/w), i.e. evenly interleaved services; independent random phasing would wait somewhat longer. Waiting is valued like riding (1x); USDOT guidance values out-of-vehicle time at 2x, which would raise D (a pure wait cut)"
            if args.waits == "shared" else
            "each option waits for its own route (pre-2026-12-04 model): a rider who could take the R or the W is charged the wait for one of them, which overstates waits wherever routes share a platform")),
        (f"one stop = {p_s:.1f} s, measured from the published timetable (scenarios.measure_stop_penalty: R/W local vs N/Q express on 34 St<->14 St); swept {', '.join(f'{x:g}' for x in grid['stop_s'])} s. The same value prices a stop the N gains (B/C/G) and a stop the R/W lose (F/G). Before 2026-12-04 the cost was the N's 120 s timetable-station dwell plus a slowdown term that came out ~-0.05 min (a half-leg compared with a whole leg, minutes divided by 60)"),
        (f"operating cost: car-hours x ${OE_PER_CAR_HOUR:.2f} (NTD 2024 NYCT heavy rail operating expense per vehicle revenue hour, fully allocated - an upper bound on the marginal cost), {CARS_PER_TRAIN}-car trains; D runs every R/W trip twice; B/C/G add p per new N call, F/G save p per R/W 8 St call. Capital (extra trainsets for D) is not counted. The 2x VoT for waiting time and crowding are not in the rider side"),
        "legs into zero-arrival stops (8st/14st/49st) use the corridor-v2 dep->dep - dwell synthesis (per-line medians): a constant bias identical in every scenario (cancels in deltas)",
        "through-stream seasonality = the coarse 2025-target index proxy (swept 0.8-1.2); origin door walks = 0 (scenario-invariant, cancel in deltas); 1 min walk = wp min riding (swept 1-3)",
        "B/C create dir-1 8st service the measured world lacks; where no local sample exists the running is proxied by the reverse-direction block (the 14st<->8st block is 0.67 min flat in both directions). The real hooked model cannot express these segments, so the self-test matches on the shared option set and classifies the extras (all N-new-stop family)",
        "rider options are LABEL-filtered: a route must be in the endpoint entrance label AND physically call it (choice.py options_for: measured service sets feasibility/running, the label sets what the rider knows). The 8 St label '(R,W)' hides the measured Q sliver (21 trips/dir) and N sliver (4 trips, dir0) from 8 St-dest riders in the base - so F (Wolk kill) leaves 8 St-dest riders with ZERO labeled subway options (the Q sliver was never in their option set; it only appears in label-less service-level views like the 8am lever table) and the documented 14st-alight + 6.06-min walk fallback applies. Verified 2026-11-02 on a sample 8 St-dest OD: A = 12 options (no direct N) -> F = 0. Also verified: 100% of rep-day weekend N stops at 8 St (213/213 trips/dir), so B/C's weekend benefit is a SIGNAGE-REVELATION effect (16 -> 22 options, best 38.3 -> 34.2 min), not new physical service",
        "E_as shuttle wait/ride = the published AY2026-27 715B-hub gap distribution (within-service; E[wait] ~8-16 min by day class, ZERO winter break, the ~5.8-h summer hole); a rider arriving during a no-service window is not modeled (best-case within service); the campus rider then walks 14th&Irving -> door (~8.98 min building mean) which is why E is dominated for the core campus (session-11)",
        "the latent streams (B/C/G) use the session-11 per-call levels (S1 night / S2 weekend-day / S3 weekday-day reference / S3shaped peak-weighted) x the 8st OD partner shares; f_new = the share of latent riders who are currently non-riders (their WTP proxied by the p90 of served partners' current cost); the reported latent (res column, headline, annual $) is at the canonical f_new = "
        f"{fn_c} (the res rows carry no f_new dimension, and summing the benefit over the f_new sweep would triple-count it); latent counts are NOT season-scaled (the S-stream is a weekday-day estimate) - an UPPER BOUND on the captured+new demand, not a point estimate",
        "F/G 8st-endpoint shapes that lose their last subway option get a documented service-substitution fallback: alight/first-board at 14st/w4 + walk (14st->8st 6.06 min)",
        "service-removal costs are counted at the rider's current cost (a lower bound on the true loss); captured demand where the baseline is unserved counts 0 (no WTP evidence)",
        "the rep-day mid-March-2025 BMT world is the baseline (the in-year 2026 re-issues and the Q01 limited-platform correction are documented in the dictionary)",
    ]
    sh_as = S.load_shuttle("as_is")
    # (unserved = base-A coverage, computed above before the caveats list)
    meta_out = dict(
        built=time.strftime("%Y-%m-%d %H:%M:%S"),
        version=("scenarios v1.2 (2026-12-04: measured stop penalty, "
                 "first-train waits, operating-cost ledger)"),
        git_tip=os.popen("git rev-parse --short HEAD").read().strip(),
        n8st_variant=args.n8st_variant,
        waits=args.waits,
        stop_penalty=stop_pen,
        operating_ledger=ledger,
        operating_cost_params=dict(
            oe_per_car_hour=OE_PER_CAR_HOUR, cars_per_train=CARS_PER_TRAIN,
            source="NTD 2024 Annual Agency Profile, MTA New York City Transit "
                   "(NTD ID 20008), heavy rail: OE $6,500,549,691 / VRH "
                   "22,030,472"),
        capacity_rw_14st=cap,
        sensitivity_wait_x2=sens_kw2,
        n8_rebaseline={dt: layers[dt].n8_rebaseline for dt in DTYPES},
        grid=grid, quick=bool(args.quick),
        n_cells=int(len(tab)), n_shapes=int(len(shapes_all)),
        shapes_per_dt={dt: int(len(shapes[dt])) for dt in DTYPES},
        riders_per_day=float(tab["rides"].sum()),
        unserved_base_A=unserved,
        selftest={k: str(v) for k, v in selftest.items()},
        shuttle_params={a: (None if v is None else dict(
            day_type=v[0], n_gaps=int(len(v[1])),
            e_wait_min=float(np.mean(v[1])) / 2.0,
            wait_med_min=float(np.median(v[1])),
            ride_min=float(v[2]))) for a, v in sh_as.items()}
        | {"re_serviced": dict(e_wait_min=2.5, ride_min=5.0,
                               all_season=True)},
        known_anchors={k: v for k, v in KNOWN_ANCHORS.items()},
        silver_spec=meta["silver"],
        key_stats=key_stats,
        caveats=caveats,
        runtime_s=time.time() - t0,
    )
    with open(os.path.join(PROJECT, "data", "processed",
                           "scenarios_meta.json"), "w") as f:
        json.dump(meta_out, f, indent=2, default=str)
    write_report(os.path.join(PROJECT, "reports", "scenarios_report.txt"),
                 meta_out, res, lever, showcase_cells, silver_rows,
                 latent_summary, time.time() - t0, grid, args.quick)
    log(f"total run time {time.time() - t0:.0f}s")
    log("wrote data/processed/scenarios_results.csv + scenarios_meta.json"
        " + reports/scenarios_report.txt")


if __name__ == "__main__":
    main()
