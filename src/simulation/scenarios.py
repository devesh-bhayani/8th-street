#!/usr/bin/env python
"""
Phase 4 — scenarios: the A–F intervention menu (plus G, the combined lever)
run over the measured corridor + the 982,968-cell demand surface.

This is the locked session-15/17 design, restated in PLAN 8.6 Next-1:
ONE heavy pass per (day type) over the demand shapes, producing per-option
cost-component values; every scenario then re-argmins and re-aggregates
vectorized, and the assumption-space sweeps (stop penalty, walk penalty, p_campus,
through scale, latent split, VoT, equity) are cheap re-computations.

The scenario menu (2025 = baseline year; the data picks the winner)
--------------------------------------------------------------------
  A   status quo — the measured 2025 rep-day world, measured entrance labels.
  B   N stops at 8 St-NYU — the limited N pattern gains the 8 St bit
      (the limited pattern becomes times/34/14/8/canal; the 4-trip
      northbound sliver already stops there).
  C   N lower-local — local through the whole lower section (8st, prince,
      canal, hall, whitehall all called; the southern terminus extends
      8 St -> Whitehall). The strongest N variant.
  D   R/W headway x0.5 — local frequency doubled on the R and W (the
      Wolk-INVERSE: give the stop's riders more service WITHOUT adding the
      stop's network cost).
  E   shuttle — E_as: the existing NYU Route E/W exactly as published
      (session 11: hub waits 10/10/17/27 min by day class, ZERO winter-
      break service, a ~5.8-h summer hole, 5-min ride 715B->14th&Irving);
      E_rs: "massively re-serviced" (5-min headways, all day classes, no
      holes) — a service EXPANSION, not the current bus.
  F   Wolk-style kill — the R and W no longer stop at 8 St-NYU. The 8 St
      station loses the local service its riders actually use; pass-through
      R/W segments get the NEGATIVE inscost (removing the stop saves one
      stop penalty — the Wolk benefit side).
  G   B + F combined — "the 8 St stop moves to the N": the N stops at 8 St
      AND the R/W drop it. The coherent package answer to the lever question.

How a scenario is expressed (choice.py's Hooks vocabulary, verbatim)
---------------------------------------------------------------------
  ride_delta {(route, from, to): minutes}     — B/C: N segments; F/G: R/W.
  headway_override {(route, key, dir): gaps}  — B/C: new-stop keys -> all-N.
  headway_mult {route: factor}                — D: {R: 0.5, W: 0.5}.
  kill_keys {(route, key)}                    — F/G: every 8 St key of R/W.
  shuttle {day_type -> (wait_gaps, ride_min)} — E: the last-mile option.
A real hooked ChoiceModel reproduces the same per-cell costs as this module
(run_scenarios self-tests the two against each other on the showcase cells).

B/C ride accounting (a documented refinement over the session-15 note)
----------------------------------------------------------------------
choice.py's docstring adds the full inscost to the segment mean. That
over-counts by the local share: the segment mean mixes LIMITED and LOCAL N
samples, and only the limited trips change pattern under B/C. We measure
the split instead (per (a,b) segment, per dir):
    m_X(a->b) = m_base + f_limited * inscost_X(a->b)
  * f_limited = the fraction of the segment's sample trips that do NOT call
    8 St in the measured world (the pattern that changes under B/C).
    Weekday N: 218 of 222 rep-day trips are limited; weekend N: 100% local
    -> f_limited = 0, so B/C make NO running change on weekends (the
    measured truth: weekend N already runs local). BUT B/C are NOT
    weekend no-ops overall: the LABEL channel (the endpoint label gains N,
    verified 2026-11-02 against the rep-day world: 100% of 213 weekend
    trips/dir already stop at 8 St) reveals the measured weekend N to
    8 St-dest riders whose '(R,W)' label hides it - a signage effect,
    not new physical service (sample 8 St-dest OD: 16 -> 22 options,
    best 38.3 -> 34.2 min).
  * a segment whose 8 St (etc.) ENDPOINT is a new stop has f_limited = 0 in
    the measured world (limited trips never called that endpoint) -> B/C/A
    agree on its ride: the docstring rule "a new stop that IS the segment
    endpoint adds nothing (its dwell belongs to the station)". When the
    local pool is empty there too (the weekday sliver is 100% northbound,
    so dir-1 8 St segments have no measured sample) the counterfactual
    running is proxied by the REVERSE-direction same-block samples (the
    14 St<->8 St block is 0.67 min flat in both directions).
  * inscost_X(a->b) = (number of NEW stops strictly BETWEEN a and b) x p
    where the span is MEASURED (fraction of local trips calling a,b that
    pass s in between; a scheduled timetable makes the fraction ~0 or ~1)
    and p = ONE stop penalty (dwell + braking + acceleration), measured
    from the published timetable by measure_stop_penalty(): the local R/W
    vs the express N/Q dep->dep on the same Broadway block (34 St <-> 14 St,
    two local stops between), weekday 06-22 h, halved. 2025 rep day:
    ~0.72 min/stop (43 s). The same p prices an ADDED stop (B/C/G, N) and
    a REMOVED stop (F/G, R/W). run_scenarios sweeps it.
    (2026-12-04 fix: the session-15 rule was dwell + slowdown with dwell =
    the per-line planned-dwell median at TIMEPOINT stations (N 120 s, R/W
    60-90 s: holds at Canal/34 St/terminals, not a minor local stop) and
    a slowdown that compared the local a->s half-leg with the limited
    a->b whole leg (always negative) and then divided those minutes by 60
    as if they were seconds - the slowdown term was ~-0.05 min and the
    stop cost was the dwell alone.)
  * headway: every N now calls the new stops -> the effective wait there =
    the ALL-N headway, proxied by the N headway at 14 St (every N calls it;
    rep-day weekday: dir0 n=109 / dir1 n=111 gaps, E[wait] ~4.2/4.2 min).
    Applied to the 8 St node key AND every complex key at the newly-served
    station, in BOTH dirs, even where the measured world had no gap at all
    (dir-1 8 St: the limited N gets its first southbound 8 St service).
    Keys the limited N already calls (canal/Q01, 14 St, times, 34 St) are
    unchanged — the base headway there is already all-N.
  * route-label augmentation (the session-18 gap, closed here): the MTA
    entrance label at 8 St reads "(R,W)" — it omits the N by design of the
    status quo. Under B/C/G the label gains N at every complex on the
    newly-served station, so cells at those endpoints see the N option:
    8 St = complex 16 (B, C, G); + 17 Prince St, 20 City Hall, 635
    Whitehall (C). 14 St (602/607) and canal (623) already carry N.
F: the kill set = {(R|W, k): k an 8 St key} (the 8 St node + complex 16 —
  the only complexes at R21 in the entrances file); any option whose ride or
  wait touches a killed key is infeasible. Pass-through R/W segments
  (8 St strictly between a and b, tested on the measured R/W trips) get
  base - p (the same measured stop penalty as B/C/G).
E: an extra LAST-MILE option for campus riders and the Silver stream:
  alight C -> walk(C->hub) + shuttle wait + shuttle ride + walk(door),
  best = min(subway best, shuttle best). hub = 715 Broadway (walk matrix:
  0.93 min from 8 St, 8.64 from 14 St, 9.18 from W4, 3.42 from the Silver
  door). Ride = 5 min 715B->14th&Irving (wknd Route W: 24 min); the final
  walk = the building's 14 St-AP walk (14th&Irving is 2-4 blocks from the
  14 St entrances — the session-11 note). As-is is infeasible in the
  winter-break archetype (zero service) and brutal in summer (27-min hub
  wait); re-serviced = 5-min headways (E[wait] = 2.5) all season.

Waits: the first-train strategy (2026-12-04)
--------------------------------------------
The option list is unchanged (choice.py's single-route options), but a
rider facing several routes on ONE platform boards whichever comes first:
the common-lines optimal strategy (Chriqui-Robillard 1975; Spiess-Florian
1989), at the origin and again at the transfer node. With each route's
measured wait w_r = E[H_r]/2 (= alpha*H_r, alpha 0.5) and onward cost c_r,
lines are sorted by c_r and the attractive set is the prefix minimizing
    E = (1 + sum c_r/w_r) / sum 1/w_r
(the set's wait is 1/sum(1/w_r); route r carries the share
(1/w_r)/sum(1/w_s)). One route alone gives exactly w + c, the old cost.
"One platform" = the same GTFS base stop id at the key in the measured
rep-day world (R20 = the BMT 14 St platforms N/Q/R/W share cross-
platform; at Canal the R/W board at R23, the limited N/Q at Q01), per
direction. strategy_cost() below is the per-shape reference;
run_scenarios.best_costs vectorizes the same rule (self-tested against
it). run_scenarios --waits single restores the per-option minimum.

Caveats (inherited from corridor v2 / choice — all cancel in deltas unless
noted)
---------------------------------------------
  * all times are PUBLISHED (planned) — no delays, crowding, or bunching;
    the scenario delta is the clean scheduled effect.
  * day-level expected waits (hour filtering only in the Monte-Carlo pass;
    the day-vs-peak wait difference is ~10-20% on the BMT locals — covered
    by the 8 am showcase MC per scenario).
  * legs into zero-arr stops (8st/14st/49st) = dep->dep - 50 s: a constant
    0-20 s bias, IDENTICAL in every scenario — cancels in deltas.
  * through-stream seasonality = the coarse 2025-target index proxy (swept
    0.8-1.2); origin door walks = 0 (scenario-invariant, cancel in deltas);
    1 min walk costs 2 min riding (swept 1-3).
  * the in-year re-issues of the 8.4 GB 2026 file and the Q01 limited-
    platform correction (2025 limited N/Q stopped at Q01 all year) mean the
    rep-day mid-March-2025 BMT world is the baseline; F/L/7-style in-year
    variability is NOT in the world (documented in the dictionary).
"""
from __future__ import annotations

import ast
import json
import os
import sys
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __package__ in (None, ""):  # allow `python src/simulation/scenarios.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from simulation.corridor import Corridor, NODE_BASE_STOPS  # noqa: E402

# NOTE: choice.options_for iterates NODE_BASE_STOPS (11 nodes incl. w4) for
# the transfer leg; this module must use the same set or the option lists
# (and min-cost tie-breaks) diverge from the real hooked model. BMT_NODES
# (10 nodes, no w4) is the pattern-string node list only.
from simulation.choice import (  # noqa: E402
    ChoiceModel, Hooks, COMPLEX_ID_TO_AP, STRUCTURE)

SIM_DEMAND = os.path.join(PROJECT, "data", "processed", "sim_demand.csv")
SIM_META = os.path.join(PROJECT, "data", "processed", "sim_demand_meta.json")
DWELL_MEASURE = os.path.join(PROJECT, "data", "processed", "dwell_measure.json")
SHUTTLE_EVENTS = os.path.join(PROJECT, "data", "processed", "shuttle_events.csv")

# the 6 stations whose service changes under the scenarios -> the complexes
# at each (station_entrances.csv: one complex per base stop here)
STATION_COMPLEXES = {
    "8st": {"16"},
    "prince": {"17"},
    "hall": {"20"},
    "whitehall": {"635"},
    "canal": {"623"},
    "14st": {"602", "607"},
}


def log(msg):
    print(f"[scenarios] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# the menu                                                                     #
# --------------------------------------------------------------------------- #
SCENARIOS = {
    "A": {"name": "status quo",
          "new_N_stops": frozenset(), "hw_mult": {}, "kill": False,
          "shuttle": None},
    "B": {"name": "N stops at 8 St-NYU",
          "new_N_stops": frozenset({"8st"}), "hw_mult": {}, "kill": False,
          "shuttle": None},
    "C": {"name": "N lower-local (8st-prince-canal-hall-whitehall)",
          "new_N_stops": frozenset({"8st", "prince", "hall", "whitehall"}),
          "hw_mult": {}, "kill": False, "shuttle": None},
    "D": {"name": "R/W headway x0.5 (frequency doubled)",
          "new_N_stops": frozenset(), "hw_mult": {"R": 0.5, "W": 0.5},
          "kill": False, "shuttle": None},
    "E_as": {"name": "shuttle as-is (published AY2026-27 schedule)",
             "new_N_stops": frozenset(), "hw_mult": {}, "kill": False,
             "shuttle": "as_is"},
    "E_rs": {"name": "shuttle massively re-serviced (5-min, all season)",
             "new_N_stops": frozenset(), "hw_mult": {}, "kill": False,
             "shuttle": "re_serviced"},
    "F": {"name": "Wolk-style: R/W stop at 8 St-NYU eliminated",
          "new_N_stops": frozenset(), "hw_mult": {}, "kill": True,
          "shuttle": None},
    "G": {"name": "combined: N stops at 8 St AND R/W drop it",
          "new_N_stops": frozenset({"8st"}), "hw_mult": {}, "kill": True,
          "shuttle": None},
}
SCENARIO_ORDER = list(SCENARIOS)


def load_shuttle(variant: str) -> dict:
    """archetype -> (day_type, wait_gaps_min_array, ride_min) for the last-
    mile option, or None where the shuttle does not run.
    as_is: real gap distribution from the published 715B hub events
    (E[wait] = mean gap/2); winter break = no service (session 11);
    re_serviced: 5-min headways every day class."""
    if variant == "re_serviced":
        g5 = np.array([5.0] * 8)
        return {a: (("weekend" if a == "weekend" else "weekday"), g5, 5.0)
                for a in ("sem_wd", "break_wd", "summer_wd", "weekend")}
    ev = pd.read_csv(SHUTTLE_EVENTS)
    hub = ev[ev["stop"] == "715 Broadway (hub)"]
    gaps_by_dc = {}
    for dc, g in hub.groupby("day_class"):
        t = pd.to_datetime(g["clock"], format="%I:%M%p", errors="coerce")
        mm = np.sort((t.dt.hour * 60 + t.dt.minute).dropna().unique() % 1440)
        gaps = np.diff(mm)  # minutes-of-day differences = minutes
        # within-service headways only: do NOT close the window — the
        # last->first+24h wrap is the no-service hole (session-11: the
        # ~5.8-h summer hole), not a headway a rider waits through.
        gaps = gaps[(gaps > 0) & (gaps < 180)]
        gaps_by_dc[dc] = gaps if len(gaps) else np.array([30.0])
    amap = {
        "sem_wd": ("weekday", gaps_by_dc.get("Route E (Mon-Thu)", np.array([30.0])), 5.0),
        "summer_wd": ("weekday", gaps_by_dc.get("Route E (summer)", np.array([30.0])), 5.0),
        "weekend": ("weekend", gaps_by_dc.get("Route W (Sat-Sun)", np.array([30.0])), 24.0),
    }
    amap["break_wd"] = None  # zero winter-break service
    return amap


# --------------------------------------------------------------------------- #
# the stop penalty (measured once from the published timetable)               #
# --------------------------------------------------------------------------- #
STOP_BLOCKS = {  # block -> (north end, south end, the local stops between)
    "34st-14st": ("34st", "14st", ("28st", "23st")),     # the estimate
    "14st-canal": ("14st", "canal", ("8st", "prince")),  # cross-check
}


def measure_stop_penalty(corridor: Corridor, hours=range(6, 22)) -> dict:
    """p = (local - express dep->dep) / (local stops between), from the
    weekday rep-day world: the R/W (calling every local stop of the block)
    vs the N/Q (calling none of them) over the SAME two stations, trips
    departing the block's first station 06:00-21:59, per direction, then
    averaged over the two directions. dep->dep on both sides, so each side
    carries one dwell at the block's far station (cancels). The 34 St <->
    14 St block is the estimate (same platforms R17/R20 for both
    services); 14 St <-> Canal is reported as a cross-check only (the N/Q
    use the separate Q01 bridge platform there). Result in minutes."""
    cached = getattr(corridor, "_stop_penalty", None)
    if cached is not None:
        return cached
    enc = corridor._enc

    def block(day, rts, d, a, b, mids, local):
        vals = []
        for rt in rts:
            km = corridor._keymat(day, rt, d)
            if km["n"] == 0:
                continue
            e, idx, kmax = km["enc"], np.arange(km["kmax"]), km["kmax"]
            pa, pb = e == enc(("N", a)), e == enc(("N", b))
            posa = np.where(pa, idx[None, :], kmax).min(axis=1)
            posb = np.where(pb, idx[None, :], kmax).min(axis=1)
            ok = pa.any(axis=1) & pb.any(axis=1) & (posa < posb)
            calls = [(e == enc(("N", m))).any(axis=1) for m in mids]
            ok &= np.logical_and.reduce(calls) if local else \
                ~np.logical_or.reduce(calls)
            ii = np.where(ok)[0]
            da = km["dep"][ii, posa[ok]]
            db = km["dep"][ii, posb[ok]]
            keep = np.isfinite(da) & np.isfinite(db) & \
                np.isin((da % 1440) // 60, list(hours))
            vals.append((db - da)[keep])
        v = np.concatenate(vals) if vals else np.array([])
        return float(v.mean()) if len(v) else None, int(len(v))

    out = {"method": ("(R/W local - N/Q express) dep->dep / local stops "
                      "between, weekday rep day, departures 06:00-21:59, "
                      "mean of the two directions"), "blocks": {}}
    for name, (north, south, mids) in STOP_BLOCKS.items():
        per_dir = {}
        for d in (0, 1):  # dir 1 = southbound
            a, b = (north, south) if d == 1 else (south, north)
            loc, n_loc = block("weekday", ("R", "W"), d, a, b, mids, True)
            exp, n_exp = block("weekday", ("N", "Q"), d, a, b, mids, False)
            per_dir[f"dir{d}"] = dict(
                local_min=None if loc is None else round(loc, 4), n_local=n_loc,
                express_min=None if exp is None else round(exp, 4), n_express=n_exp,
                p_min=(None if loc is None or exp is None
                       else round((loc - exp) / len(mids), 4)))
        ps = [v["p_min"] for v in per_dir.values() if v["p_min"] is not None]
        out["blocks"][name] = dict(per_dir=per_dir,
                                   p_min=round(float(np.mean(ps)), 4) if ps else None)
    p = out["blocks"]["34st-14st"]["p_min"]
    if p is None or not (0.2 <= p <= 3.0):
        raise RuntimeError(f"stop penalty measurement failed or implausible: {p}")
    out["p_min"] = p
    out["p_s"] = round(p * 60.0, 1)
    corridor._stop_penalty = out
    return out


# --------------------------------------------------------------------------- #
# the scenario layer: one per (day type)                                       #
# --------------------------------------------------------------------------- #
class ScenarioLayer:
    """All scenario-adjusted primitives for ONE day type, measured from the
    corridor world. Tables are precomputed per (scenario, stop penalty) so the
    per-shape option pass is pure dict lookups."""

    def __init__(self, corridor: Corridor, day_type: str, verbose: bool = True,
                 n8src: str = "ctf"):
        self.c = corridor
        self.dt = day_type
        self.v = verbose
        # session 33: the 8st/prince night-bias rebaseline source —
        # 'ctf' (canonical all-day local counterfactual), 'weekend' (the
        # measured all-day weekend N local, sensitivity) or 'raw' (no
        # rebaseline, pre-session-33 behavior)
        self.n8src = n8src
        self.base = ChoiceModel(corridor, None, day_type=day_type, verbose=False)
        self._E = self.base._E
        self._tables = {}

        # complexes per station (kill set / label augmentation)
        self._complex_station_map = {
            cid: node for node, cids in STATION_COMPLEXES.items() for cid in cids}
        self.kill_keys = {("R", self._E(("N", "8st"))), ("W", self._E(("N", "8st")))}
        for cid in STATION_COMPLEXES["8st"]:
            ck = self._E(("C", cid))
            self.kill_keys |= {("R", ck), ("W", ck)}
        self.augment = {  # endpoint keys (node or complex) that gain an N label
            "B": {self._E(("N", "8st"))} | {self._E(("C", c)) for c in STATION_COMPLEXES["8st"]},
            "G": {self._E(("N", "8st"))} | {self._E(("C", c)) for c in STATION_COMPLEXES["8st"]},
            "C": {self._E(("N", n)) for n in ("8st", "prince", "hall", "whitehall")}
                 | {self._E(("C", c)) for n in ("8st", "prince", "hall", "whitehall")
                    for c in STATION_COMPLEXES[n]},
        }
        # the all-N headway proxy for new-stop keys = N at 14 St (every N calls it)
        self.hw_newstop = {}
        for d in (0, 1):
            h = self.base._head.get(("N", d), {}).get(self._E(("N", "14st")))
            self.hw_newstop[d] = (float(np.mean(h)) / 2.0
                                   if h is not None and len(h) else None)
        # per-line per-direction planned-dwell medians at TIMEPOINT stations
        # (seconds) - provenance only since 2026-12-04 (it was the old
        # default stop cost; see measure_stop_penalty)
        self.dwell_line = self._load_dwell_lines()
        # ONE measured stop penalty (dwell + braking + acceleration), min
        self.stop_pen = measure_stop_penalty(corridor)
        # platform labels for the first-train strategy: (route, key) -> the
        # base stop id the route calls MOST at that key on this day type's
        # rep day(s); a route the world never shows there (the N at Hall St
        # under C) inherits the stop of its trunk mates (routes it shares
        # a base stop with anywhere) at that key
        rks = {(rt, k): cnt for (dt, rt, k), cnt in
               getattr(corridor, "route_key_stops", {}).items() if dt == day_type}
        self._rks = rks
        stop_routes = {}
        for (rt, k), cnt in rks.items():
            for s in cnt:
                stop_routes.setdefault(s, set()).add(rt)
        self._mates = {}
        for rts in stop_routes.values():
            for rt in rts:
                self._mates.setdefault(rt, set()).update(rts)
        self._plat_label, self._plat_code = {}, {}
        self.n8_rebaseline = {}
        # measured N segment split (limited vs local) per dir, then the
        # session-33 night-bias rebaseline on the 8st/prince-endpoint
        # sliver pools (a no-op for 'raw'; dormant on the weekend layer
        # and on dir-1 — see _rebaseline_night_bias)
        self.n_seg = {d: self._rebaseline_night_bias(self._build_n_segments(d), d)
                      for d in (0, 1)}
        if self.v:
            for d in (0, 1):
                n = sum(s["n_l"] + s["n_loc"] for s in self.n_seg[d].values())
                log(f"  N {self.dt} dir{d}: {len(self.n_seg[d])} segments, "
                    f"{n} sample-trip-endpoints")
                if d in self.n8_rebaseline:
                    log(f"    8st/prince night-bias rebaseline ({self.n8src}): "
                        f"{len(self.n8_rebaseline[d])} segments replaced")

    def _load_dwell_lines(self) -> dict:
        try:
            dm = json.load(open(DWELL_MEASURE))
            A = dm["2025_bmt"]["A_line_dir"]
            out = {}
            for line in ("N", "R", "W"):
                for d in (0, 1):
                    v = A.get(f"{line}|dir{d}")
                    out[(line, d)] = float(v["med_s"]) if v else 50.0
            return out
        except Exception as e:
            log(f"  WARN: dwell table unreadable ({e}); Wolk 50 s fallback")
            return {(l, d): 50.0 for l in ("N", "R", "W") for d in (0, 1)}

    # ------------------------------------------------------------ N segments
    def _build_n_segments(self, d: int) -> dict:
        """(a_enc, b_enc) -> {n_l, n_loc, m_l, m_loc, m_base, f_l} for every
        (a,b) segment the N (dir d) has measured samples for. The limited
        class = trips NOT calling 8 St (the pattern that changes under B/C)."""
        c, E = self.c, self._E
        km = c._keymat(self.dt, "N", d)
        n, kmax = km["n"], km["kmax"]
        out = {}
        if n == 0:
            return out
        enc = km["enc"]
        idx = np.arange(kmax)
        p8 = enc == E(("N", "8st"))
        is_loc = p8.any(axis=1)
        present = enc == enc  # NaN padding: nan != nan, so != nan selects ALL
        keys = list(np.unique(enc[present]))
        for a in keys:
            pa = enc == a
            posa = np.where(pa, idx[None, :], kmax).min(axis=1).astype(float)
            posa[~pa.any(axis=1)] = np.nan
            for b in keys:
                if b == a:
                    continue
                pb = enc == b
                posb = np.where(pb, idx[None, :], kmax).min(axis=1).astype(float)
                posb[~pb.any(axis=1)] = np.nan
                ok = np.isfinite(posa) & np.isfinite(posb) & (posa < posb)
                if not ok.any():
                    continue
                ii = np.arange(n)[ok]
                vals = (km["arr"][ii, posb[ok].astype(int)]
                        - km["dep"][ii, posa[ok].astype(int)])
                vals = vals[np.isfinite(vals) & (vals > -5)]
                if not len(vals):
                    continue
                il = is_loc[ii]
                n_l = int((~il).sum())
                n_loc = int(il.sum())
                out[(a, b)] = dict(
                    n_l=n_l, n_loc=n_loc,
                    m_l=float(vals[~il].mean()) if n_l else None,
                    m_loc=float(vals[il].mean()) if n_loc else None,
                    m_base=float(vals.mean()),
                    f_l=(n_l / len(vals) if len(vals) else 0.0))
        return out

    # --------------------------------------- session 33: 8st re-baseline
    def _span_keymat(self, day: str, rt: str, d: int, fr: str, to: str,
                     only=None) -> tuple | None:
        """(n, mean running fr->to, min) for route rt (dir d) of the `day`
        service world over the trips that call fr before to — the _seg_mean
        equivalent, parameterized by route + day (session-33 ctf source;
        the N weekday keymat is what _seg_mean is hardwired to)."""
        km = self.c._keymat(day, rt, d)
        n, kmax = km["n"], km["kmax"]
        if n == 0:
            return None
        enc, idx = km["enc"], np.arange(kmax)
        pf, pt = enc == fr, enc == to
        posf = np.where(pf, idx[None, :], kmax).min(axis=1).astype(float)
        post = np.where(pt, idx[None, :], kmax).min(axis=1).astype(float)
        posf[~pf.any(axis=1)] = np.nan
        post[~pt.any(axis=1)] = np.nan
        ok = np.isfinite(posf) & np.isfinite(post) & (posf < post)
        if only is not None:
            ok &= only
        if not ok.any():
            return None
        ii = np.arange(n)[ok]
        vals = (km["arr"][ii, post[ok].astype(int)]
                - km["dep"][ii, posf[ok].astype(int)])
        vals = vals[np.isfinite(vals) & (vals > -5)]
        return (int(len(vals)), float(vals.mean())) if len(vals) else None

    def _canal_dwell(self, d: int) -> float:
        """Median published dwell (min) of the N at its canal call, dir d —
        the composite's stop term. Session-34 units fix: the keymat dep/arr
        are MINUTES-of-day, and the session-32 probe's /60 printed HOURS
        that were misread as a ~0-min pass-through (the 'N dwells 0.03 min
        at canal' fact was 0.03 h = ~2 min). The planning file in fact
        quantizes the N's canal call to a full 1-2 min dwell (d0: 102 of
        106 limited at exactly 2.0; the 4 locals at 1.0/1.0/1.0/2.0) — the
        measured per-line N level. The counterfactual is a LOCAL N (its
        canal call is a full local stop), so the LOCAL population's median
        is the correct term (dir0: 1.0 min); with no local samples (dir-1
        has none) it falls back to the all-trip median."""
        km = self.c._keymat(self.dt, "N", d)
        if km["n"] == 0:
            return 0.0
        enc, idx, kmax = km["enc"], np.arange(km["kmax"]), km["kmax"]
        pc = enc == self._E(("N", "canal"))
        pos = np.where(pc, idx[None, :], kmax).min(axis=1).astype(float)
        has = pc.any(axis=1)
        if not has.any():
            return 0.0
        ii = np.arange(km["n"])[has]
        vals = km["dep"][ii, pos[has].astype(int)] - km["arr"][ii, pos[has].astype(int)]
        vals = vals[np.isfinite(vals) & (vals >= 0)]
        is_loc = (enc == self._E(("N", "8st"))).any(axis=1)
        vloc = vals[is_loc[ii]]
        if len(vloc):
            return float(np.median(vloc))
        return float(np.median(vals)) if len(vals) else 0.0

    def _ctf_source(self, fr: str, to: str, d: int) -> tuple | None:
        """(ctf_min, source_label): the all-day running of the block in
        travel order fr->to, from the service that actually serves it all
        day. n8src='ctf': the R first (100% local lower-Manhattan, 117-119
        trips/dir, calls 8st/prince all day) with the W as fallback
        (whitehall<->C:1; the R ends at C:475 168 St) — the n>=30 gate
        keeps the W's 1-3 night Brooklyn trips out of the source; far
        endpoints neither serves (the Brooklyn-only origins) fall through
        to the composite = the limited-N all-day running x->canal + the
        local-population canal dwell (~1 min published, _canal_dwell) + the
        R's all-day local running canal->8st/prince (canal sits between x
        and 8st, so the terms sum to the all-day local running) — the
        composite is valid ONLY when the destination is the pattern station
        (8st/prince), i.e.
        fr is on its SOUTH side (the Brooklyn trunk): the 10pm locals pass
        through 8st/prince mid-route and ride on to 168 St, so segments
        8st->far-north exist too, and their path never runs through canal
        in that direction — for those, the R/W chain above is the only
        applicable source (session-34 fix: the composite was previously
        applied in both directions and returned None on the 8st->far-north
        half, the rebaseline's no-op bug). n8src='weekend':
        the N WEEKEND keymat span of the same pair (100% local, all-day,
        n=213 — the measured all-day local; the sensitivity variant)."""
        if self.n8src == "weekend":
            ent = self._span_keymat("weekend", "N", d, fr, to)
            return (ent[1], f"N-weekend n={ent[0]}") if ent else None
        for rt in ("R", "W"):
            ent = self._span_keymat(self.dt, rt, d, fr, to)
            if ent is not None and ent[0] >= 30:
                return ent[1], f"{rt}-weekday n={ent[0]}"
        if self._station_of_key(to) not in ("8st", "prince"):
            return None  # 8st->far-north block: R/W chain was the only source
        can = self._E(("N", "canal"))
        km = self.c._keymat(self.dt, "N", d)
        is_loc = (km["enc"] == self._E(("N", "8st"))).any(axis=1) if km["n"] else None
        e1 = self._span_keymat(self.dt, "N", d, fr, can,
                               only=None if is_loc is None else ~is_loc)
        e2 = self._span_keymat(self.dt, "R", d, can, to)
        if e1 is None or e2 is None:
            return None
        dw = self._canal_dwell(d)
        return (e1[1] + dw + e2[1],
                f"composite (limited-N n={e1[0]} + canal-dwell {dw:.2f}"
                f" + R n={e2[0]})")

    def _rebaseline_night_bias(self, segs: dict, d: int) -> dict:
        """Session 33 (owner green light): replace the night-biased local
        pool on the 8st/prince-endpoint N segments with the all-day
        counterfactual.

        WHY: the weekday N's local pool = 4 trips, ALL 10pm local service
        (18Av->8st = 42.29 min on n=4 — a night sliver ~9 min slower than
        the all-day local running, ~33 = the owner's own estimate; 36.35
        measured on the 100%-local weekend). B/C/G's direct 8 St alight
        rides exactly this pool, so the 10pm sliver mis-prices the
        scenario. (Session 29 documented it as dictionary gotcha #9 with a
        report-only sensitivity; session 33 implements it as the canonical
        counterfactual with --n8st-variant {ctf, weekend, raw}.)

        TRIGGER (fires only on the weekday layer in practice):
          * an endpoint is the 8st or prince station (the pattern-change
            stations; node AND complex keys, via _station_of_key)
          * n_l == 0 (the limited N never called 8st/prince, so every such
            segment pool is local-only)
          * n_loc <= 12 (a sliver pool — the weekend layer's 100%-local
            service has n_loc = 213 and fails; that pool IS the all-day
            truth, so no day_type special-casing is needed)
          * >= 75% of the local samples depart at night (first-dep hour in
            20:00-05:59)
        Direction 1 has ZERO 8st/prince-endpoint segments (no southbound N
        local calls 8st) so the method is a no-op there — and ride()'s
        reverse-direction proxy reads n_seg[0], so the d0 injection also
        fixes the d1 rides. Same-station hops (N:8st<->C:16, the
        zero-distance node/complex bookkeeping) are skipped: their value is
        a constant dwell-synthesis artifact, identical in every scenario
        (cancels in deltas); re-baselining them with the R's measured dwell
        would inject a fake delta.

        DIRECTION (session-34 fix): the 10pm locals pass through 8st/prince
        MID-ROUTE (Brooklyn -> ... -> 8st -> ... -> 168 St), so BOTH far->8st
        AND 8st->far-north pools exist in n_seg. Every step therefore uses
        the segment's OWN travel order (a before b, the _build_n_segments
        invariant) — the pattern station is either endpoint, and the ctf
        source is queried as (a, b), never inverted. (The session-33 build
        hardcoded the pattern station as the destination: far->8st segments
        were silently skipped by the posf<post gate, and 8st->far-north
        segments queried the reverse direction and got None from every
        source — 0 replacements, the silent no-op.)

        REPLACEMENT (both m_loc and m_base — for these segments the pool is
        local-only, so they are the same quantity): the all-day running per
        _ctf_source in the segment's own direction. Every replaced segment
        is recorded in self.n8_rebaseline[d] (source + sample sizes + old
        value) for the meta/report and logged. The base model is untouched
        (anchors and scenario A are byte-identical to pre-session-33)."""
        self.n8_rebaseline[d] = []
        if self.n8src == "raw":
            return segs
        c, E = self.c, self._E
        km = c._keymat(self.dt, "N", d)
        n, kmax = km["n"], km["kmax"]
        if n == 0:
            return segs
        enc, idx = km["enc"], np.arange(kmax)
        is_loc = (enc == E(("N", "8st"))).any(axis=1)
        night = np.isin(km["hours"], (20, 21, 22, 23, 0, 1, 2, 3, 4, 5))
        for (a, b), s in segs.items():
            if s["n_l"] != 0 or s["n_loc"] == 0 or s["n_loc"] > 12:
                continue
            sa, sb = self._station_of_key(a), self._station_of_key(b)
            if ("8st" not in (sa, sb)) and ("prince" not in (sa, sb)):
                continue
            near = a if sa in ("8st", "prince") else b
            far = b if near is a else a
            if self._station_of_key(far) == self._station_of_key(near):
                continue  # same-station bookkeeping hop (see docstring)
            # the segment's local samples, in the segment's OWN travel order
            # (a before b by construction; the pattern station may be either
            # endpoint — see DIRECTION in the docstring)
            pf, pt = enc == a, enc == b
            posf = np.where(pf, idx[None, :], kmax).min(axis=1).astype(float)
            post = np.where(pt, idx[None, :], kmax).min(axis=1).astype(float)
            posf[~pf.any(axis=1)] = np.nan
            post[~pt.any(axis=1)] = np.nan
            ok = np.isfinite(posf) & np.isfinite(post) & (posf < post) & is_loc
            if not ok.any():
                continue
            if float(night[ok].mean()) < 0.75:
                continue
            ent = self._ctf_source(a, b, d)
            if ent is None:
                log(f"  WARN 8st-rebaseline {self.dt} dir{d} {a}->{b}: "
                    f"no all-day source (n8src={self.n8src}); left as-is")
                continue
            ctf, src = ent
            old = s["m_loc"] if s["m_loc"] is not None else s["m_base"]
            s["m_loc"] = ctf
            s["m_base"] = ctf
            self.n8_rebaseline[d].append(
                dict(a=a, b=b, far=far, near=near, n=s["n_loc"],
                     old=round(old, 3) if old is not None else None,
                     new=round(ctf, 3), src=src))
        if self.v and self.n8_rebaseline[d]:
            for r in self.n8_rebaseline[d][:6]:
                log(f"    8st-rebaseline {self.dt} dir{d} {r['a']}->{r['b']}: "
                    f"{r['old']} -> {r['new']} min ({r['src']})")
            if len(self.n8_rebaseline[d]) > 6:
                log(f"    ... and {len(self.n8_rebaseline[d]) - 6} more")
        return segs

    # --------------------------------------------------------- span / slowdown
    def _span_newstops(self, d: int, a_enc: str, b_enc: str,
                        new_stops: frozenset) -> list:
        """New stops strictly BETWEEN a and b, tested on LOCAL N trips (the
        superset pattern; the schedule makes the fraction ~0 or ~1)."""
        if not len(new_stops):
            return []
        km = self.c._keymat(self.dt, "N", d)
        n, kmax = km["n"], km["kmax"]
        if n == 0:
            return []
        enc, idx, E = km["enc"], np.arange(kmax), self._E
        is_loc = (enc == E(("N", "8st"))).any(axis=1)
        pa, pb = enc == a_enc, enc == b_enc
        iia = np.arange(n)[is_loc & pa.any(axis=1) & pb.any(axis=1)]
        if not len(iia):
            return []
        posa = np.where(pa[iia], idx[None, :], kmax).min(axis=1)
        posb = np.where(pb[iia], idx[None, :], kmax).min(axis=1)
        lo = np.minimum(posa, posb)
        hi = np.maximum(posa, posb)
        out = []
        for s in new_stops:
            ps = np.where(enc[iia] == E(("N", s)), idx[None, :], kmax).min(axis=1)
            frac = float((np.isfinite(ps) & (ps > lo) & (ps < hi)).mean())
            if frac >= 0.5:
                out.append(s)
        return out

    def _seg_mean(self, d: int, fr: str, to: str, only=None) -> float | None:
        """Mean running fr->to for N (dir d) over the (optionally class-
        filtered) trips that call both; the choice._prep convention."""
        km = self.c._keymat(self.dt, "N", d)
        n, kmax = km["n"], km["kmax"]
        if n == 0:
            return None
        enc, idx = km["enc"], np.arange(kmax)
        pf, pt = enc == fr, enc == to
        posf = np.where(pf, idx[None, :], kmax).min(axis=1).astype(float)
        pos_t = np.where(pt, idx[None, :], kmax).min(axis=1).astype(float)
        posf[~pf.any(axis=1)] = np.nan
        pos_t[~pt.any(axis=1)] = np.nan
        ok = np.isfinite(posf) & np.isfinite(pos_t) & (posf < pos_t)
        if only is not None:
            ok &= only
        if not ok.any():
            return None
        ii = np.arange(n)[ok]
        vals = (km["arr"][ii, pos_t[ok].astype(int)]
                - km["dep"][ii, posf[ok].astype(int)])
        vals = vals[np.isfinite(vals) & (vals > -5)]
        return float(vals.mean()) if len(vals) else None

    # ------------------------------------------- first-train (common lines)
    def plat_label(self, rt: str, key_enc: str) -> str:
        """The base stop id route rt boards from at key (see __init__)."""
        lab = self._plat_label.get((rt, key_enc))
        if lab is not None:
            return lab
        cnt = self._rks.get((rt, key_enc))
        if not cnt:  # trunk-mate inheritance (the N at Hall St under C)
            cnt = {}
            for m in self._mates.get(rt, ()):
                for s, n in self._rks.get((m, key_enc), {}).items():
                    cnt[s] = cnt.get(s, 0) + n
        lab = (max(sorted(cnt), key=lambda s: cnt[s]) if cnt
               else f"solo:{rt}")  # no evidence -> its own platform
        self._plat_label[(rt, key_enc)] = lab
        return lab

    def plat_code(self, rt: str, key_enc: str) -> int:
        lab = self.plat_label(rt, key_enc)
        return self._plat_code.setdefault(lab, len(self._plat_code))

    @staticmethod
    def common_lines(lines, kw: float = 1.0) -> float:
        """Optimal attractive set over [(w, c), ...] (w > 0): lines sorted by
        (c, w); E = min over prefixes of (kw + sum c/w) / sum 1/w, kw = the
        weight on waiting time (1 = valued like riding)."""
        S = T = 0.0
        best = np.inf
        for w, c in sorted(lines, key=lambda t: (t[1], t[0])):
            S += 1.0 / w
            T += c / w
            best = min(best, (kw + T) / S)
        return best

    def strategy_cost(self, opts: list, o_key, wp: float,
                      kw: float = 1.0) -> float:
        """Expected cost of the first-train strategy over options() output
        (the per-shape reference for run_scenarios.best_costs; o/d walks
        must be 0 in opts, as in the option pass). Stage 1, transfer node:
        after alighting r1 at a node, board the first attractive r2 of one
        platform there (onward cost wp*tpen + s2; a zero wait - staying on
        board, or choice.py's sparse-node w2 = 0 - is a lone line). Stage
        2, continuation of r1 = min(direct ride, ride to a node + stage 1).
        Stage 3, origin: board the first attractive r1 of one platform
        (per direction). Best platform wins."""
        if not opts:
            return np.inf
        ok = self._E(o_key)
        cont, w1_of, stage1 = {}, {}, {}
        for o in opts:
            k1 = (o["r1"], o["dir"])
            w1_of[k1] = o["w1"]
            if o["kind"] == 0:
                cont[k1] = min(cont.get(k1, np.inf), o["s1"])
                continue
            w2 = o["w2"] if o["r1"] != o["r2"] else 0.0
            c2 = wp * o["tpen"] + o["s2"]
            if w2 <= 0.0:
                cont[k1] = min(cont.get(k1, np.inf), o["s1"] + c2)
                continue
            g = (k1, o["node"],
                 self.plat_code(o["r2"], self._E(("N", o["node"]))))
            ent = stage1.setdefault(g, [o["s1"], []])
            ent[1].append((w2, c2))
        for (k1, _node, _p), (s1, lines) in stage1.items():
            cont[k1] = min(cont.get(k1, np.inf),
                           s1 + self.common_lines(lines, kw))
        best = np.inf
        groups = {}
        for (r1, d), c in cont.items():
            w1 = w1_of[(r1, d)]
            if w1 <= 0.0:
                best = min(best, c)
                continue
            groups.setdefault((self.plat_code(r1, ok), d), []).append((w1, c))
        for lines in groups.values():
            best = min(best, self.common_lines(lines, kw))
        return best

    def _station_of_key(self, key_enc: str):
        if key_enc.startswith("N:"):
            return key_enc.split(":", 1)[1]
        return self._complex_station_map.get(key_enc.split(":", 1)[1])

    # --------------------------------------------------- precomputed scenario tables
    def tables(self, scen: str, stop_s: float | None = None) -> dict:
        """Per-(scenario, stop penalty) memoized adjustment tables:
          n_ride:   {d: {(a,b): m_X or None}}            — B/C/G N segments
          rw_ride: {(rt,d,a,b): m_X or None}            — F/G R/W segments
          hw_ov:   {(rt,key,d): wait}                   — B/C new-stop keys
          hw_kill: {(rt,key)}                           — F/G
        stop_s = the per-stop penalty in SECONDS (None -> the measured p).
        None entries for the scenario's inactive families (A, D, E)."""
        key = (scen, None if stop_s is None else round(float(stop_s), 4))
        if key in self._tables:
            return self._tables[key]
        spec = SCENARIOS[scen]
        tab = dict(n_ride={0: {}, 1: {}}, rw_ride={}, hw_ov={}, hw_kill=set())
        p_min = (self.stop_pen["p_min"] if stop_s is None
                 else float(stop_s) / 60.0)

        if spec["new_N_stops"]:
            for d in (0, 1):
                for (a, b), seg in self.n_seg[d].items():
                    m_base = seg["m_base"]
                    f_l = seg["f_l"]
                    end_new = self._station_of_key(a) in spec["new_N_stops"] \
                        or self._station_of_key(b) in spec["new_N_stops"]
                    if f_l <= 1e-9:
                        # no limited trips in this segment's pool: B/C/A agree
                        # unless an endpoint is a new stop (then the limited
                        # pool's counterfactual running == the local's)
                        if end_new and (seg["m_loc"] is not None
                                        or seg["m_l"] is not None):
                            tab["n_ride"][d][(a, b)] = (
                                seg["m_loc"] if seg["m_loc"] is not None
                                else seg["m_l"])
                        continue
                    if end_new:
                        # endpoint is a new stop: the limited's counterfactual
                        # running == the local's (same block, same in-between
                        # stops); the dwell belongs to the station, not the leg
                        tab["n_ride"][d][(a, b)] = (
                            seg["m_loc"] if seg["m_loc"] is not None
                            else seg["m_l"])
                        continue
                    span = self._span_newstops(d, a, b, spec["new_N_stops"])
                    ins = len(span) * p_min  # one stop penalty per new stop
                    tab["n_ride"][d][(a, b)] = m_base + f_l * ins
            # headway overrides: every key at a newly-served station, both
            # dirs, even where the measured world had no gap there (dir-1 8 St)
            for node in spec["new_N_stops"]:
                ks = {self._E(("N", node))} | {self._E(("C", c))
                                               for c in STATION_COMPLEXES[node]}
                for d in (0, 1):
                    if self.hw_newstop[d] is None:
                        continue
                    for k in ks:
                        tab["hw_ov"][("N", k, d)] = self.hw_newstop[d]
        if spec["kill"]:
            tab["hw_kill"] = set(self.kill_keys)
            e8 = self._E(("N", "8st"))
            for rt in ("R", "W"):
                for d in (0, 1):
                    reach = self.base._reach.get((rt, d), {})
                    km = self.c._keymat(self.dt, rt, d)
                    if km["n"] == 0:
                        continue
                    enc, idx, kmax = km["enc"], np.arange(km["kmax"]), km["kmax"]
                    p8 = enc == e8
                    # all (a,b) segments of this (rt,d)
                    present = enc == enc  # NaN padding (nan != nan selects all)
                    keys = list(np.unique(enc[present]))
                    for a in keys:
                        pa = enc == a
                        posa = np.where(pa, idx[None, :], kmax).min(axis=1).astype(float)
                        posa[~pa.any(axis=1)] = np.nan
                        for b in keys:
                            if b == a:
                                continue
                            pb = enc == b
                            posb = np.where(pb, idx[None, :], kmax).min(axis=1).astype(float)
                            posb[~pb.any(axis=1)] = np.nan
                            ok = np.isfinite(posa) & np.isfinite(posb) & (posa < posb)
                            base = reach.get(a, {}).get(b)
                            if base is None:
                                continue
                            if a == e8 or b == e8:
                                continue  # the kill removes these endpoints
                            if not ok.any():
                                continue
                            posa_i = np.where(pa, idx[None, :], kmax).min(axis=1)[ok]
                            posb_i = np.where(pb, idx[None, :], kmax).min(axis=1)[ok]
                            p8_i = np.where(p8, idx[None, :], kmax).min(axis=1)[ok]
                            lo = np.minimum(posa_i, posb_i)
                            hi = np.maximum(posa_i, posb_i)
                            inspan = np.isfinite(p8_i) & (p8_i > lo) & (p8_i < hi)
                            if inspan.mean() < 0.5:
                                continue
                            # the 8 St call is gone: one stop penalty saved
                            tab["rw_ride"][(rt, d, a, b)] = base[1] - p_min
        self._tables[key] = tab
        return tab

    # --------------------------------------------------------- scenario primitives
    def ride(self, rt: str, d: int, frm: str, to: str, scen: str,
             tab: dict) -> float | None:
        spec = SCENARIOS[scen]
        if spec["new_N_stops"] and rt == "N":
            v = tab["n_ride"][d].get((frm, to))
            if v is not None:
                return v
            # not in the scenario table: unchanged from base, UNLESS the
            # segment is a counterfactual endpoint segment (proxy below)
            spec_new = spec["new_N_stops"]
            end_new = self._station_of_key(frm) in spec_new or \
                self._station_of_key(to) in spec_new
            if end_new:
                seg = self.n_seg[d].get((frm, to))
                if seg is None:  # reverse-direction proxy (dir-1 8st etc.)
                    seg = self.n_seg[1 - d].get((to, frm))
                if seg is not None:
                    return seg["m_loc"] if seg["m_loc"] is not None else seg["m_l"]
                return None
            entry = self.base._reach.get((rt, d), {}).get(frm, {}).get(to)
            return entry[1] if entry else None
        if spec["kill"] and rt in ("R", "W"):
            v = tab["rw_ride"].get((rt, d, frm, to))
            if v is not None:
                return v
            if (rt, frm) in tab["hw_kill"] or (rt, to) in tab["hw_kill"]:
                return None
            entry = self.base._reach.get((rt, d), {}).get(frm, {}).get(to)
            return entry[1] if entry else None
        entry = self.base._reach.get((rt, d), {}).get(frm, {}).get(to)
        return entry[1] if entry else None

    def headway(self, rt: str, d: int, key: str, scen: str,
                tab: dict) -> float | None:
        spec = SCENARIOS[scen]
        if spec["kill"] and (rt, key) in tab["hw_kill"]:
            return None
        if spec["new_N_stops"] and rt == "N":
            if (rt, key, d) in tab["hw_ov"]:
                return tab["hw_ov"][(rt, key, d)]
        h = self.base._head.get((rt, d), {}).get(key)
        if h is None or not len(h):
            return None
        w = float(np.mean(h)) / 2.0
        if rt in spec["hw_mult"]:
            w *= spec["hw_mult"][rt]
        return w

    def hooks(self, scen: str, stop_s: float | None = None) -> Hooks:
        """A real choice.py Hooks instance implementing this scenario — for
        the run_scenarios self-test and the Monte-Carlo showcase pass."""
        tab = self.tables(scen, stop_s)
        ride_delta = {}
        for d in (0, 1):
            for (a, b), v in tab["n_ride"][d].items():
                base = self.base._reach.get(("N", d), {}).get(a, {}).get(b)
                m_base = base[1] if base else None
                if v is None or m_base is None:
                    continue
                if abs(v - m_base) > 1e-9:
                    ride_delta[("N", a, b)] = v - m_base
        for (rt, d, a, b), v in tab["rw_ride"].items():
            base = self.base._reach.get((rt, d), {}).get(a, {}).get(b)
            m_base = base[1] if base else None
            if v is None or m_base is None:
                continue
            if abs(v - m_base) > 1e-9:
                ride_delta[(rt, a, b)] = v - m_base
        # hw_ov values are expected WAITS (mean(gaps)/2 at the 14st proxy);
        # choice.py's headway() treats override entries as gap samples and
        # halves them again, so double them to stay like-for-like
        hw_override = {k: np.full(2, 2.0 * v)
                       for k, v in tab["hw_ov"].items()}
        hw_mult = dict(SCENARIOS[scen]["hw_mult"])
        kill = set(tab["hw_kill"])
        return Hooks(ride_delta=ride_delta, headway_override=hw_override,
                     headway_mult=hw_mult, kill_keys=kill)

    # ------------------------------------------------------------ the option pass
    def options(self, o_key, d_key, scen: str, o_set=None, d_set=None,
                o_walk: float = 0.0, d_walk: float = 0.0, wp: float = 2.0,
                tab: dict | None = None) -> list:
        """All feasible options for one shape under one scenario, with
        per-leg components. Mirrors choice.options_for EXACTLY (feasibility,
        the same-route-transfer skip, the w2=0 fallback for called-but-
        sparse keys) with ride/wait taken through the scenario primitives."""
        m = self.base
        o_key, d_key = m._E(o_key), m._E(d_key)
        tab = tab if tab is not None else self.tables(scen)
        allowed = lambda rt, s: (s is None or rt in s)
        opts = []
        for d in (0, 1):
            for rt in self.c.routes:
                if not allowed(rt, d_set) or not allowed(rt, o_set):
                    continue
                ride = self.ride(rt, d, o_key, d_key, scen, tab)
                wait = self.headway(rt, d, o_key, scen, tab)
                if ride is None or wait is None:
                    continue
                cost = wp * (o_walk + d_walk) + wait + ride
                opts.append({"kind": 0, "r1": rt, "r2": None, "node": None,
                             "dir": d, "w1": wait, "s1": ride, "w2": 0.0,
                             "s2": 0.0, "tpen": 0.0, "cost": cost})
            for node in NODE_BASE_STOPS:
                nkey = m._E(("N", node))
                r1s = []
                for rt in self.c.routes:
                    if not allowed(rt, o_set):
                        continue
                    s1 = self.ride(rt, d, o_key, nkey, scen, tab)
                    w1 = self.headway(rt, d, o_key, scen, tab)
                    if s1 is not None and w1 is not None:
                        r1s.append((rt, s1, w1))
                if not r1s:
                    continue
                r2s = []
                for rt in self.c.routes:
                    if not allowed(rt, d_set):
                        continue
                    s2 = self.ride(rt, d, nkey, d_key, scen, tab)
                    if s2 is None:
                        continue
                    w2 = self.headway(rt, d, nkey, scen, tab)
                    if w2 is None:
                        w2 = 0.0  # called but <2 gap samples (choice.py rule)
                    r2s.append((rt, s2, w2))
                for r1, s1, w1 in r1s:
                    for r2, s2, w2 in r2s:
                        if r1 == r2 and any(o["r1"] == r1 and o["kind"] == 0
                                             and o["dir"] == d for o in opts):
                            continue  # same-route transfer == direct (choice.py)
                        tpen = (m.transfer_same if STRUCTURE[r1] == STRUCTURE[r2]
                                else m.transfer_cross)
                        cost = (wp * (o_walk + tpen + d_walk) + w1 + s1
                                + (w2 if r1 != r2 else 0.0) + s2)
                        opts.append({"kind": 1, "r1": r1, "r2": r2,
                                     "node": node, "dir": d, "w1": w1,
                                     "s1": s1, "w2": w2, "s2": s2,
                                     "tpen": tpen, "cost": cost})
        return opts


# --------------------------------------------------------------------------- #
# the shape universe                                                           #
# --------------------------------------------------------------------------- #
def load_demand(corridor: Corridor, verbose: bool = True):
    """sim_demand.csv -> the servable cell table + the deduplicated shape
    universe. Cost is SHAPE-level (choice.py computes day-level means; the
    hour enters only in the MC pass), so 982,968 cells collapse to a few
    thousand shapes and the heavy option pass runs once per shape."""
    tab = pd.read_csv(SIM_DEMAND, dtype={"origin": str, "dest": str,
                                         "origin_name": str, "dest_name": str,
                                         "day_class": str}, low_memory=False)
    for col in ("origin_routes", "dest_routes"):
        tab[col] = tab[col].map(
            lambda s: tuple(ast.literal_eval(s)) if isinstance(s, str) else tuple(s))
    m = ChoiceModel(corridor, None, day_type="weekday", verbose=False)
    t0 = time.time()
    # resolve per unique (id, name) pair (~424 complexes): the old
    # groupby-apply both crashed on pandas 3.x (include_groups=False drops
    # the key columns the lambda referenced) and was ~1 min over 982k rows
    uo = tab[["origin", "origin_name"]].drop_duplicates()
    res_o = {tuple(r): m.resolve(*r)
             for r in uo.itertuples(index=False, name=None)}
    ud = tab[["dest", "dest_name"]].drop_duplicates()
    res_d = {tuple(r): m.resolve(*r)
             for r in ud.itertuples(index=False, name=None)}
    tab["o_key"] = [res_o[(o, n)]
                     for o, n in zip(tab["origin"], tab["origin_name"])]
    tab["d_key"] = [res_d[(o, n)]
                     for o, n in zip(tab["dest"], tab["dest_name"])]
    if verbose:
        uns = tab["o_key"].isna().sum() + tab["d_key"].isna().sum()
        log(f"resolved {len(tab):,} cells in {time.time() - t0:.0f}s; "
            f"unresolved endpoints: {uns:,.0f} cell-endpoints")
    tab = tab.dropna(subset=["o_key", "d_key"]).reset_index(drop=True)
    tab["o_key"] = tab["o_key"].map(m._E)
    tab["d_key"] = tab["d_key"].map(m._E)
    # destination walk (the p_campus part is applied at sweep time)
    tab["dw_mean"] = 0.0
    tab["ap"] = ""
    for cid, ap in COMPLEX_ID_TO_AP.items():
        sel = (tab["dest"] == cid) & (tab["kind"] == "target")
        if sel.any():
            tab.loc[sel, "dw_mean"] = m.bldg_mean_walk.get(ap, 0.0)
            tab.loc[sel, "ap"] = ap
    # which station each endpoint sits at (label augmentation + F kill)
    tab["o_st"] = ""
    tab["d_st"] = ""
    csm = {cid: node for node, cids in STATION_COMPLEXES.items() for cid in cids}
    tab.loc[tab["origin"].map(csm).notna(), "o_st"] = tab.loc[
        tab["origin"].map(csm).notna(), "origin"].map(csm)
    tab.loc[tab["dest"].map(csm).notna(), "d_st"] = tab.loc[
        tab["dest"].map(csm).notna(), "dest"].map(csm)
    # day type per cell: target archetypes carry their own; through by day class
    tab["dt"] = np.where(tab["day_class"].eq("weekend"), "weekend", "weekday")
    tab.loc[tab["kind"] == "target", "dt"] = np.where(
        tab.loc[tab["kind"] == "target", "archetype"].eq("weekend"),
        "weekend", "weekday")
    tab["student"] = 0.0
    return tab, m


def load_shapes(tab: pd.DataFrame, verbose: bool = True):
    """Deduplicate the servable cells into shapes:
    (o_key, d_key, o_label, d_label, ap, dw_mean, o_st, d_st, dt) with the
    per-shape rides = sum over its cells and the cell index map."""
    cols = ["o_key", "d_key", "origin_routes", "dest_routes", "ap",
            "dw_mean", "o_st", "d_st", "dt"]
    tab = tab.copy()
    tab["shape_id"] = tab.groupby(cols, sort=False).ngroup()
    shapes = tab.groupby(cols, sort=False).agg(
        rides=("rides", "sum")).reset_index()
    # both groupbys above share (cols, sort=False) -> same first-appearance
    # order, so the row position of `shapes` equals the ngroup id; make the
    # contract explicit (run_scenarios reindexes per-shape weights by it)
    shapes["shape_id"] = np.arange(len(shapes))
    # cell -> shape position (for the vectorized aggregation)
    order = tab.groupby("shape_id", sort=False)["rides"].agg(["count"])
    shapes["n_cells"] = order["count"].to_numpy()
    tab["shape_pos"] = tab.groupby("shape_id", sort=False).cumcount()
    if verbose:
        log(f"shapes: {len(shapes):,} from {len(tab):,} servable cells "
            f"({tab.groupby('dt')['rides'].sum().to_dict()})")
    return tab, shapes


def load_meta() -> dict:
    return json.load(open(SIM_META))
