#!/usr/bin/env python
"""
Phase 4 — choice: discrete choice of the best subway option per demand cell.

Model (Wolk's RAPTOR-style expected-cost accounting; analytic for the mean,
Monte-Carlo for the distributions on showcase cells)
----------------------------------------------------
For each demand cell (origin complex O, destination complex D, hour h) the
option set is:
  * direct:     route r in O_routes ∩ D_routes
  * 1-transfer: r1 (serves O) -> corridor node X -> r2 (serves D), same
    direction; a same-route "transfer" (r1 == r2) is kept only when the
    direct O-D pair has no samples (the short-turn case).
Expected door-to-door cost of an option:
    walk_penalty × (origin_walk + transfer_walk + dest_walk)
    + wait(O, r1) + ride1 + [wait(X, r2) if r1 != r2] + ride2
where wait = E[H]/2 with H ~ the EMPIRICAL headway gaps measured by the
corridor and ride = mean of the empirical running-time samples, both
memoized per (route, direction) from the corridor keymats. Direction: dir 0
then dir 1; an option needs samples in the direction used. The mean is
computed at DAY level (hour filtering is applied in the Monte-Carlo pass;
the day/peak wait difference is ~10-20% on the BMT locals — documented
coarseness, same hour-filter semantics as corridor.pair_samples).

Endpoint resolution (choice layer — the corridor stays demand-agnostic)
-----------------------------------------------------------------------
  * complex 623 (Canal)  -> ("C", "623"): the entrances file gives
    R23/639/M20, the corridor adds Q01 (no entrance rows exist for it);
    per route the key resolves to the platform that route calls.
  * any other complex whose station name exactly matches a corridor node's
    platform stop_name ("14 St-Union Sq" -> 14st, "8 St-NYU" -> 8st,
    "W 4 St-Wash Sq" -> w4, "Prince St" -> prince, ...) -> the NODE key
    ("N", node). This bypasses the entrances-file collisions (602/607 both
    claim R20/R17; 12/445 complexes span two stations) and yields the full
    multi-platform node key.
  * fallback: the entrances-file complex key ("C", id) if present in the
    corridor; otherwise the endpoint is UNRESOLVED and the cell is counted
    unserved (never silently zeroed).
Walks: origin walk = 0 (the door-to-station walk is scenario-invariant and
cancels in every scenario delta — documented). Destination walk: for a
TARGET complex D the rider is a campus rider with prob p_campus(D)
(base 8st .50 / 14st .20 / w4 .15 / canal .10, swept) and then walks
t_building (walkshed_buildings.csv in_campus buildings); external
destinations walk 0. Silver stream (owner's commute): alight {8st, 14st,
w4} (+hub for shuttle E) with the 5x5 walk-matrix door walks (the Phase-1
verified 2.8/5.9/7.8 anchors).

Scenario hooks (scenarios.py fills these; scenario A = Hooks() empty)
---------------------------------------------------------------------
  ride_delta {(route, from, to): minutes}
      added to the ride mean of that segment. B/C: for an N segment whose
      span contains a NEW stop s (8st/prince/28st/23st for B, + hall for C),
      Δ += inscost_s = dwell_s + slowdown_s, both MEASURED from the feed
      (dwell from the local N trips that stop at s; slowdown = local trips'
      split a->s->b running minus limited trips' direct a->b running, same
      a-b endpoints). A new stop that IS the segment endpoint adds nothing
      (its dwell belongs to the station, not the segment); such segments
      already use the local/sliver trip samples — the only ones carrying
      the key — so B/C and A agree on the ride there and differ only in
      the headway (see below), which is exactly the benefit of the stop.
  headway_override {(route, key, dir): gap samples}
      B/C: every N now stops at the new stops -> the effective N headway
      there = the all-N headway, proxied by the N headway at 14st (every
      N call) at the same key.
  headway_mult {route: factor}
      D: {R: 0.5, W: 0.5} (service frequency doubled).
  kill_keys {(route, key)}
      F: R/W no longer stop 8st -> any ride segment or wait touching
      (R|W, 8st) is infeasible; pass-through segments get the NEGATIVE
      inscost (removing the stop saves dwell+slowdown; the slowdown
      component borrows the N local-vs-limited figure — same BMT track,
      documented).
  shuttle (scenario E): dict(day_type -> (wait_gaps, ride_minutes)) used
      as an extra last-mile option for campus riders and the Silver stream:
      alight C -> walk(C->hub) + shuttle wait + shuttle ride.

Key convention: logical tuples ("N", node_name) / ("C", complex_id)
everywhere in Python; corridor._enc() to "N:..." strings only at the numpy
boundary. All corridor sample means/gaps are day-level (see above).
"""
from __future__ import annotations

import os
import re

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sys
if __package__ in (None, ""):  # allow `python src/simulation/choice.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from simulation.corridor import Corridor, NODE_BASE_STOPS, WALK_APS  # noqa: E402

STOPS = os.path.join(PROJECT, "data", "raw", "gtfs_subway", "stops.txt")
WALKSHED = os.path.join(PROJECT, "data", "processed", "walkshed_buildings.csv")

# target complex id -> corridor AP (walk matrix / p_campus key)
COMPLEX_ID_TO_AP = {"16": "8st", "167": "w4", "602": "14st", "623": "canal"}

# which subway line family a route belongs to (transfer penalty)
STRUCTURE = {
    "N": "BMT", "Q": "BMT", "R": "BMT", "W": "BMT",
    "2": "BMT", "3": "BMT", "7": "BMT", "7X": "BMT", "L": "BMT",
    "1": "IRT", "6": "IRT", "6X": "IRT", "4": "IRT", "5": "IRT",
    "A": "IND", "C": "IND", "E": "IND", "B": "IND", "D": "IND",
    "F": "IND", "M": "IND", "FX": "IND",
}

_ROUTE_PAREN = re.compile(r"\([^()]*\)|\([^()]*$")


def _log(msg):
    print(f"[choice] {msg}", flush=True)


def normalize_station(name: str) -> str:
    """'14 St-Union Sq (L,N,Q,R,W,4,5,6)' -> '14 st-union sq' (first '/' part)."""
    if not name:
        return ""
    first = str(name).split("/")[0]
    first = _ROUTE_PAREN.sub("", first)
    return re.sub(r"\s+", " ", first).strip().lower()


class Hooks:
    """Scenario hooks. All maps keyed by logical tuples (see module doc)."""

    def __init__(self, ride_delta=None, headway_override=None,
                 headway_mult=None, kill_keys=None, shuttle=None):
        self.ride_delta_map = dict(ride_delta or {})
        self.headway_override_map = dict(headway_override or {})
        self.headway_mult_map = dict(headway_mult or {})
        self.kill_set = set(kill_keys or set())
        self.shuttle = shuttle  # dict: day_type -> (wait_gaps_array, ride_min)

    def ride_delta(self, route, frm, to):
        return self.ride_delta_map.get((route, frm, to), 0.0)

    def headway_override(self, route, key, dir_id):
        return self.headway_override_map.get((route, key, dir_id))

    def headway_mult(self, route):
        return self.headway_mult_map.get(route, 1.0)

    def kill(self, route, key):
        return (route, key) in self.kill_set


class ChoiceModel:
    """Discrete choice over the measured corridor, parameterized per scenario."""

    def __init__(self, corridor: Corridor, hooks: Hooks | None = None,
                 day_type="weekday", walk_penalty=2.0,
                 transfer_same=1.5, transfer_cross=3.0,
                 p_campus=None, mc_size=300, rng_seed=20261030, verbose=True,
                 node_stops_map=None, walk_aps=None):
        """`node_stops_map` (default NODE_BASE_STOPS = the 8st 10 nodes) and
        `walk_aps` (default WALK_APS = the 8st 5 APs) parameterize the two
        places the class is otherwise 8st-hardcoded: the name->node table
        (and the 1-transfer alight-node set in options_for) and the walk
        matrix indexing. Defaults reproduce the 8st behavior byte-for-byte;
        the L mirror passes L_NODE_STOPS / L_WALK_APS (24 each)."""
        self.c = corridor
        self.node_stops_map = node_stops_map or NODE_BASE_STOPS
        self.walk_aps = list(walk_aps) if walk_aps is not None else list(WALK_APS)
        self.hooks = hooks
        self.dt = day_type
        self.walk_penalty = walk_penalty
        self.transfer_same = transfer_same
        self.transfer_cross = transfer_cross
        self.p_campus = dict(p_campus) if p_campus else {
            "8st": 0.50, "14st": 0.20, "w4": 0.15, "canal": 0.10}
        self.mc_size = mc_size
        self.rng = np.random.default_rng(rng_seed)
        self.verbose = verbose

        # node stop names for the exact name->node match
        st = pd.read_csv(STOPS, dtype=str)
        name2node = {}
        for node, bases in self.node_stops_map.items():
            for b in bases:
                r = st[st["stop_id"] == b]
                if len(r):
                    name2node[normalize_station(r["stop_name"].iloc[0])] = node
        self.name2node = name2node
        if self.verbose:
            interesting = {k: v for k, v in sorted(name2node.items())
                           if v in ("8st", "w4", "14st", "canal", "prince",
                                    "hall", "28st", "23st")}
            _log(f"name2node (corridor stops): {interesting}")

        # walk matrix (n x n, minutes) indexed by AP name
        W = self.c.walk_matrix
        self.walk = {a1: {a2: float(W[i, j]) for j, a2 in enumerate(self.walk_aps)}
                     for i, a1 in enumerate(self.walk_aps)}

        # campus buildings: valid in_campus rows, walk minutes per AP
        wb = pd.read_csv(WALKSHED)
        wb = wb[wb["in_campus"] == True]  # noqa: E712
        apcol = {"8st": "t_8st", "w4": "t_w4", "14st": "t_u14", "hub": "t_hub"}
        self.bldg_aps = {}
        for ap, col in apcol.items():
            v = pd.to_numeric(wb[col], errors="coerce").dropna()
            v = v[(v >= 0) & (v <= 45)]
            if len(v):
                self.bldg_aps[ap] = v.to_numpy(float)
        self.bldg_mean_walk = {ap: float(v.mean()) for ap, v in self.bldg_aps.items()}
        self.n_bldg = {ap: int(len(v)) for ap, v in self.bldg_aps.items()}
        self.bldg_within15 = {ap: float((v <= 15).mean())
                              for ap, v in self.bldg_aps.items()}

        self._prep()
        if self.verbose:
            nk = sum(len(v) for v in self._reach.values())
            _log(f"prep {self.dt}: {len(self._reach)} (route,dir) tables, "
                 f"{nk} from-keys")

    # --------------------------------------------------------------- prep
    def _E(self, key):
        """Normalize a key (logical tuple, node name, or complex id) to the
        encoded string used for all internal dicts and hooks."""
        if isinstance(key, str):
            return key
        return self.c._enc(self.c._norm_key(key))

    def _prep(self):
        """Per (route, dir): called keys, day-level headway gaps per key, and
        a from-key reachability table {from: {to: (n, mean_running_min)}}.
        All keyed by ENCODED strings; sequence order is handled with integer
        position matrices only (key objects are never compared numerically)."""
        c = self.c
        self._called = {}
        self._reach = {}
        self._head = {}
        for rt in c.routes:
            if rt not in c.worlds.get(self.dt, {}):
                continue
            for d in (0, 1):
                km = c._keymat(self.dt, rt, d)
                n, kmax = km["n"], km["kmax"]
                if n == 0:
                    self._called[(rt, d)] = set()
                    self._reach[(rt, d)] = {}
                    self._head[(rt, d)] = {}
                    continue
                enc = km["enc"]
                present = enc != np.nan  # str != nan -> True; nan != nan -> False
                idx = np.arange(kmax)
                POS = np.where(present, idx[None, :], kmax)  # int position matrix
                self._called[(rt, d)] = set(enc.ravel())
                head = {}
                reach = {}
                for k in self._called[(rt, d)]:
                    pf = enc == k
                    posf = np.where(pf, idx[None, :], kmax).min(axis=1).astype(float)
                    posf[~pf.any(axis=1)] = np.nan
                    has = np.isfinite(posf)
                    ii = np.arange(n)[has]
                    pf_pos = posf[has].astype(int)
                    # headway gaps at k (sorted consecutive arrivals)
                    a = np.sort(km["arr"][ii, pf_pos])
                    gaps = np.diff(a)
                    gaps = gaps[(gaps > 0) & (gaps < 180)]
                    if len(gaps):
                        head[k] = gaps
                    # keys strictly after k on each calling trip (position ints)
                    depf = km["dep"][ii, pf_pos]          # (m,)
                    vals = km["arr"][ii] - depf[:, None]  # (m, kmax)
                    mask = (POS[ii] > pf_pos[:, None]) & np.isfinite(vals) & (vals > -5)
                    ka, va = enc[ii][mask], vals[mask]
                    if len(ka):
                        order = np.argsort(ka, kind="stable")
                        ka, va = ka[order], va[order]
                        change = np.r_[True, ka[1:] != ka[:-1]]
                        groups = np.split(np.arange(len(ka)), np.where(change)[0][1:])
                        sub = {}
                        for g in groups:
                            kk = ka[g[0]]
                            if kk != k:
                                sub[kk] = (int(len(g)), float(np.mean(va[g])))
                        reach[k] = sub
                self._reach[(rt, d)] = reach
                self._head[(rt, d)] = head

    # ----------------------------------------------------- key resolution
    def resolve(self, complex_id: str, complex_name: str):
        """Logical corridor key for a demand complex, or None if unresolvable."""
        if complex_id == "623":
            return ("C", "623")
        node = self.name2node.get(normalize_station(complex_name or ""))
        if node is not None:
            return ("N", node)
        if complex_id in self.c.complex_stops:
            return ("C", str(complex_id))
        return None

    # ------------------------------------------- scenario-adjusted primitives
    def ride(self, rt, d, frm, to):
        """Mean running time (min) for (rt, dir, from, to) or None if infeasible."""
        if self.hooks is not None and (self.hooks.kill(rt, frm)
                                       or self.hooks.kill(rt, to)):
            return None
        entry = self._reach.get((rt, d), {}).get(frm, {}).get(to)
        if entry is None:
            return None
        n, mean = entry
        if n == 0:
            return None
        base = mean
        if self.hooks is not None:
            base += self.hooks.ride_delta(rt, frm, to)
        return base

    def headway(self, rt, d, key):
        """Expected wait (E[H]/2, min) for route rt at key, or None."""
        if self.hooks is not None and self.hooks.kill(rt, key):
            return None
        h = None
        if self.hooks is not None:
            h = self.hooks.headway_override(rt, key, d)
        if h is None:
            h = self._head.get((rt, d), {}).get(key)
        if h is None or not len(h):
            return None
        if self.hooks is not None:
            h = h * self.hooks.headway_mult(rt)
        return float(np.mean(h)) / 2.0

    # ---------------------------------------------------------------- options
    def options_for(self, o_key, d_key, o_routes=None, d_routes=None, hour=None,
                    o_walk=0.0, d_walk=0.0):
        """All feasible options: list of (op, cost, wait, ride, transfer_pen).
        op = ("direct", r1, None, None, dir) or ("transfer", r1, r2, node, dir).
        Route service is MEASURED (which corridor routes call the endpoint
        keys), not the OD name's route label — the label is a coarse Socrata
        attribute: e.g. 8 St = "(R,W)" omits the N sliver that really stops.
        o/d_routes are accepted for API compat but only restrict when given."""
        opts = []
        o_key, d_key = self._E(o_key), self._E(d_key)
        o_set = set(o_routes) if o_routes else None
        d_set = set(d_routes) if d_routes else None
        allowed = lambda rt, s: (s is None or rt in s)
        for d in (0, 1):
            for rt in self.c.routes:
                if not allowed(rt, d_set) or not allowed(rt, o_set):
                    continue
                ride = self.ride(rt, d, o_key, d_key)
                wait = self.headway(rt, d, o_key)
                if ride is None or wait is None:
                    continue
                cost = self.walk_penalty * (o_walk + d_walk) + wait + ride
                opts.append((("direct", rt, None, None, d), cost, wait, ride, 0.0))
            for node in self.node_stops_map:
                nkey = self._E(("N", node))
                r1s = []
                for rt in self.c.routes:
                    if not allowed(rt, o_set):
                        continue
                    s1 = self.ride(rt, d, o_key, nkey)
                    w1 = self.headway(rt, d, o_key)
                    if s1 is not None and w1 is not None:
                        r1s.append((rt, s1, w1))
                if not r1s:
                    continue
                r2s = []
                for rt in self.c.routes:
                    if not allowed(rt, d_set):
                        continue
                    s2 = self.ride(rt, d, nkey, d_key)
                    if s2 is None:
                        continue
                    w2 = self.headway(rt, d, nkey)
                    if w2 is None:
                        w2 = 0.0  # stop called but <2 samples: no gap measurable
                    r2s.append((rt, s2, w2))
                for r1, s1, w1 in r1s:
                    for r2, s2, w2 in r2s:
                        if r1 == r2 and any(op[0][1] == r1 and op[0][2] is None
                                            and op[0][4] == d for op, *_ in opts):
                            continue  # same-route transfer == direct, already there
                        tpen = (self.transfer_same if STRUCTURE[r1] == STRUCTURE[r2]
                                else self.transfer_cross)
                        cost = (self.walk_penalty * (o_walk + tpen + d_walk)
                                + w1 + s1 + (w2 if r1 != r2 else 0.0) + s2)
                        opts.append((("transfer", r1, r2, node, d),
                                     cost, w1, s1 + s2, tpen))
        return opts

    def choose(self, o_key, d_key, o_routes, d_routes, hour,
               o_walk=0.0, d_walk=0.0):
        """Best option (min expected cost) or None if unserved."""
        opts = self.options_for(o_key, d_key, o_routes, d_routes, hour,
                                o_walk, d_walk)
        if not opts:
            return None
        return min(opts, key=lambda t: t[1])

    # ------------------------------------------------------- MC (showcase cells)
    def _segment_draws(self, rt, d, frm, to, hour, n, wait_at=None):
        """Resample one leg: draw from hour-filtered empirical samples.
        wait_at: key whose headway supplies the boarding wait (None = no wait)."""
        c = self.c
        km = c._keymat(self.dt, rt, d)
        if km["n"] == 0:
            return None
        idx = np.arange(km["kmax"])
        fk, tk = self._E(frm), self._E(to)
        pf = km["enc"] == fk
        pt = km["enc"] == tk
        posf = np.where(pf, idx[None, :], km["kmax"]).min(axis=1).astype(float)
        pos_t = np.where(pt, idx[None, :], km["kmax"]).min(axis=1).astype(float)
        posf[~pf.any(axis=1)] = np.nan
        pos_t[~pt.any(axis=1)] = np.nan
        ok = np.isfinite(posf) & np.isfinite(pos_t) & (posf < pos_t)
        if hour is not None:
            ok &= km["hours"] == hour
        if not ok.any():
            return None
        ii = np.arange(km["n"])[ok]
        vals = (km["arr"][ii, pos_t[ok].astype(int)]
                - km["dep"][ii, posf[ok].astype(int)])
        vals = vals[np.isfinite(vals) & (vals > -5)]
        if self.hooks is not None:
            vals = vals + self.hooks.ride_delta(rt, frm, to)
        if not len(vals):
            return None
        j = self.rng.integers(0, len(vals), n)
        out = vals[j].copy()
        if wait_at is not None:
            hkey = self._E(wait_at)
            # measured headway by default; a scenario override replaces it
            # only where it exists. 2026-11-03 (bug #14): the v1 form
            # (`override if hooks else measured`) sent a hooks model with an
            # UNOVERRIDDEN key straight to the 60-min fallback below - every
            # silver MC wait was inflated by ~30 min (analytic unaffected;
            # the analytic headway() method already had the right fallback)
            h = self._head.get((rt, d), {}).get(hkey)
            if self.hooks is not None:
                ov = self.hooks.headway_override(rt, hkey, d)
                if ov is not None and len(ov):
                    h = ov
            if h is None or not len(h):
                h = np.array([60.0])
            if self.hooks is not None:
                h = h * self.hooks.headway_mult(rt)
            H = h[self.rng.integers(0, len(h), n)]
            out += self.rng.uniform(0.0, 1.0, n) * H
        return out

    def mc_cost(self, chosen, o_key, d_key, hour, o_walk=0.0, d_walk=0.0):
        """Door-to-door distribution (min) for the chosen option, n = mc_size."""
        op = chosen[0]
        kind, r1, r2, node, d = op
        o_key, d_key = self._E(o_key), self._E(d_key)
        n = self.mc_size
        legs = []
        if kind == "direct":
            legs = [(r1, o_key, d_key, o_key)]
        else:
            legs = [(r1, o_key, self._E(("N", node)), o_key),
                    (r2, self._E(("N", node)), d_key, self._E(("N", node)))]
        tot = np.zeros(n)
        for rt, frm, to, wait_at in legs:
            v = self._segment_draws(rt, d, frm, to, hour, n, wait_at)
            if v is None:
                return None
            tot += v
        tpen = (self.transfer_same if (kind == "transfer"
                                      and STRUCTURE[r1] == STRUCTURE[r2])
                else self.transfer_cross if kind == "transfer" else 0.0)
        return tot + self.walk_penalty * (o_walk + tpen + d_walk)

    # ------------------------------------------------- demand-cell convenience
    def dest_walk(self, dest_cid, mc=False):
        """Destination walk (min) for a TARGET complex: p_campus campus rider."""
        ap = COMPLEX_ID_TO_AP.get(dest_cid)
        if ap is None or ap not in self.bldg_mean_walk:
            return 0.0
        p = self.p_campus.get(ap, 0.0)
        if p <= 0:
            return 0.0
        v = self.bldg_aps[ap]
        if mc:
            return p * float(self.rng.choice(v)) if len(v) else 0.0
        return p * self.bldg_mean_walk[ap]

    def campus_rider_walk(self, alight_ap, mc=False):
        """Full door walk for a campus rider alighting at `ap` (no p_campus mix)."""
        v = self.bldg_aps.get(alight_ap)
        if v is None or not len(v):
            return 0.0
        return float(self.rng.choice(v)) if mc else float(v.mean())

    def alight_walk(self, alight_ap):
        """Walk-matrix minutes alight AP -> campus (Silver stream)."""
        return self.walk.get(alight_ap, {}).get("campus", 0.0)

    def shuttle_option(self, alight_ap, day_type, mc=False):
        """Scenario E last mile: alight C -> hub -> shuttle -> campus door.
        Returns (wait_min, ride_min) components or None if no shuttle hook."""
        if self.hooks is None or self.hooks.shuttle is None:
            return None
        s = self.hooks.shuttle.get(day_type)
        if s is None:
            return None
        gaps, ride = s
        hub = self.walk.get(alight_ap, {}).get("hub")
        if hub is None:
            return None
        w = float(np.mean(gaps)) / 2.0 if not mc else float(
            self.rng.uniform(0.0, float(self.rng.choice(gaps))))
        return {"walk": hub, "wait": w, "ride": float(ride)}


if __name__ == "__main__":
    import ast
    import json
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sim_demand = os.path.join(PROJECT, "data", "processed", "sim_demand.csv")
    sim_meta = os.path.join(PROJECT, "data", "processed", "sim_demand_meta.json")

    corridor = Corridor(verbose=False)
    m = ChoiceModel(corridor, None, day_type="weekday")
    print("walkshed campus means:", {k: round(v, 2) for k, v in m.bldg_mean_walk.items()},
          "| within15:", {k: round(v, 2) for k, v in m.bldg_within15.items()},
          "| n:", m.n_bldg)
    print("walk matrix campus row:", {k: round(v, 2) for k, v in m.walk["campus"].items()})

    tab = pd.read_csv(sim_demand, dtype={"origin": str, "dest": str}, low_memory=False)
    for col in ["origin_routes", "dest_routes"]:
        tab[col] = tab[col].map(lambda s: ast.literal_eval(s) if isinstance(s, str) else s)
    meta = json.load(open(sim_meta))

    # 1) 14 St -> 8 St, weekday 8am, break archetype
    sub = tab[(tab["kind"] == "target") & (tab["archetype"] == "break_wd")
              & (tab["origin"] == "602") & (tab["dest"] == "16") & (tab["hour"] == 8)]
    for r in sub.itertuples(index=False):
        okey = m.resolve(r.origin, r.origin_name)
        dkey = m.resolve(r.dest, r.dest_name)
        dw = m.dest_walk(r.dest)
        ch = m.choose(okey, dkey, r.origin_routes, r.dest_routes, r.hour, 0.0, dw)
        if ch:
            op, cost, wait, ride, tpen = ch
            mc = m.mc_cost(ch, okey, dkey, r.hour, 0.0, dw)
            p50, p90 = (np.percentile(mc, [50, 90]) if mc is not None else (float("nan"),) * 2)
            print(f"14st->8st 8am: rides={r.rides:,.0f} best={op} cost={cost:.2f} "
                  f"(wait {wait:.2f} ride {ride:.2f} dwalk {dw:.2f}) MC p50={p50:.1f} p90={p90:.1f}")
            for op2, c2, w2, rd2, tp2 in m.options_for(okey, dkey, r.origin_routes,
                                                       r.dest_routes, r.hour, 0.0, dw)[:4]:
                print(f"    opt {op2} cost={c2:.2f}")

    # 2) Silver stream: owner origin -> campus, 8am & 5pm
    # (session-29 branch schema: D 71 St + N 18 Av; per-branch o_walk, mirroring
    # the run_scenarios silver-stream convention)
    alight_label = {  # entrance labels (stops.txt); mirrors run_scenarios.ALIGHT_LABEL
        "8st": ["R", "W"],
        "14st": ["L", "N", "Q", "R", "W", "4", "5", "6"],
        "w4": ["B", "D", "F", "M", "W", "4", "5", "6"],
    }
    for br in meta["silver"]["branches"]:
        ckey = m.resolve(br["origin_complex"], br["origin_name"])
        print(f"\nsilver origin {br['label']} ({br['origin_name']}) -> key {ckey}")
        for hour in (8, 17):
            for ap in ["8st", "14st", "w4"]:
                akey = ("N", ap)
                ow = m.alight_walk(ap)
                ch = m.choose(ckey, akey, list(br["routes"]), alight_label[ap],
                              hour, br["o_walk"], ow)
                if ch:
                    op, cost, wait, ride, tpen = ch
                    print(f"  {hour:02d}: alight {ap:5s} best={op[0]} {op[1]} via {op[3]} dir{op[4]} "
                          f"cost={cost:.2f} (wait {wait:.2f} ride {ride:.2f} walk {ow:.2f})")
                else:
                    print(f"  {hour:02d}: alight {ap:5s} UNSERVED")

    # 3) headway sanity at 8st (measured, day-level)
    for rt in ["N", "R", "W"]:
        for d in (0, 1):
            h = self_h = m._head.get((rt, d), {}).get(m._E(("N", "8st")))
            if h is not None and len(h):
                print(f"{rt} dir{d} 8st day headway: n={len(h)} med={np.median(h):.1f} mean={np.mean(h):.1f}")
