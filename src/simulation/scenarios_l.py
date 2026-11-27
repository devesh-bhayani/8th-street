#!/usr/bin/env python
"""
L mirror (Act Two, Part One) — the scenario engine.

Wolk-style expected-cost accounting through the 8st machine, for the 2026
L line (CorridorL world) and the 2026 L demand surface (riders_l):

Scenario menu (owner-approved scope)
------------------------------------
  A   status quo
  B   the L skips 3 Av — Wolk's stopthestop.com case (the reproduction
      target; dwell measured from the corridor, swept 20/50/90/120 s as
      Wolk swept 20-90)
  C1/2/3/5  limited pattern: skip the k least-used stops (usage = measured
      per-complex board+alight, sem_wd)
  D   L headway x2 (service frequency halved — every boarding wait doubles)
  G   B + D

Option set per demand cell (origin O, dest D; measured per-key
headways/rides from the corridor keymats via the parameterized ChoiceModel
prep, 24x24 walk matrix):
  * direct:   wait(O) + ride(O->D) - sum(dwell at killed stops strictly
               between O and D along the line)
  * alight-x: wait(O) + ride(O->x) + wp*walk(x->D) - sum(dwell between)
  * board-x:  wp*walk(O->x) + wait(x) + ride(x->D) - sum(dwell between)
  for every station x still served; the rider takes the min-cost option.
Under A the direct option always wins (the train beats the walk on any
span: ~7 m/s vs 1.34 m/s, wp >= 1) — self-checked cell by cell. Under
B/G a rider whose endpoint is a killed station is forced onto an
alight-x / board-x option — the 24-station generalization of Wolk's
"11k riders walk 173 m" term.

Welfare: per cell delta_min = best(A) - best(scen) — POSITIVE = the
scenario SAVES rider time = helps (the 8st project convention; the
session-38 build emitted the opposite sign and was inverted 2026-11-26:
its handoff's "+$1.05M/yr at the measured 50 s dwell" for B is a LOSS).
Per-day riders x delta x VoT/60; annualized (5*mean(3 wd archetypes) +
2*weekend)/7, the 8st rule. Super-complex cells (the 6 merged endpoints) count the full station
OD = the Wolk station-level upper bound (flagged, reported separately).
Cells infeasible in the baseline or the scenario are excluded and counted
(n_unserved), never silently zeroed (the 8st convention).

Outputs: data/processed/scenarios_l_results.csv + scenarios_l_meta.json
(Wolk reproduction table + the 24-stop removal ranking).
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.join(PROJECT, "src"))

from simulation.corridor_l import CorridorL, L_NODE_ORDER, L_NODE_COMPLEX  # noqa: E402
from simulation.choice import ChoiceModel  # noqa: E402
from simulation.riders_l import DEMAND_OUT, ARCHETYPES, L_COMPLEXES  # noqa: E402

RESULTS_OUT = os.path.join(PROJECT, "data", "processed", "scenarios_l_results.csv")
S_META_OUT = os.path.join(PROJECT, "data", "processed", "scenarios_l_meta.json")

N = len(L_NODE_ORDER)
POS = np.arange(N)  # route-order position (8av=0 .. canarsie=23)

SCENARIOS = {
    "A": {"kill": None, "hm": 1.0, "desc": "status quo"},
    "B": {"kill": ["3av"], "hm": 1.0, "desc": "L skips 3 Av (Wolk's case)"},
    "C1": {"kill": "least1", "hm": 1.0, "desc": "limited: skip 1 least-used stop"},
    "C2": {"kill": "least2", "hm": 1.0, "desc": "limited: skip 2 least-used stops"},
    "C3": {"kill": "least3", "hm": 1.0, "desc": "limited: skip 3 least-used stops"},
    "C5": {"kill": "least5", "hm": 1.0, "desc": "limited: skip 5 least-used stops"},
    "D": {"kill": None, "hm": 2.0, "desc": "L headway x2 (frequency halved)"},
    "G": {"kill": ["3av"], "hm": 2.0, "desc": "B + D"},
}


def log(msg):
    print(f"[scen_l] {msg}", flush=True)


def annual_weight(arch: str) -> float:
    """8st rule: (5*mean(3 wd archetypes) + 2*weekend)/7 per archetype."""
    return 2.0 / 7.0 if arch == "weekend" else 5.0 / 7.0 / 3.0


def load_demand() -> pd.DataFrame:
    """sim_demand_l.csv, kind 'L' only (v1 = single-line corridor); rides
    aggregated to (origin, dest, archetype) — the choice cost is day-level
    (the 8st convention: hour filtering is MC-pass only), so the hour
    dimension collapses to per-day pair totals."""
    t0 = time.time()
    tab = pd.read_csv(DEMAND_OUT, dtype={"origin": str, "dest": str},
                      low_memory=False)
    tab = tab[tab["kind"] == "L"]
    g = (tab.groupby(["origin", "dest", "archetype"], observed=True)
         .agg(rides=("rides", "sum"),
               super_bound=("super_bound", "max"),
               origin_name=("origin_name", "first"),
               dest_name=("dest_name", "first")).reset_index())
    log(f"demand: {len(g):,} (pair,archetype) cells from {len(tab):,} "
        f"hour cells in {time.time() - t0:.0f}s; "
        f"{g['rides'].sum():,.0f} riders/day")
    return g


def least_used_stops(demand: pd.DataFrame) -> list[str]:
    """L stations ranked by per-day board+alight (sem_wd), ascending — the
    C-sweep input. board(c) = sum rides(c->*), alight(c) = sum rides(*->c);
    the demand surface holds o != d, so the union is exactly board+alight."""
    sel = demand[demand["archetype"] == "sem_wd"]
    bynode = {}
    for node, c in L_NODE_COMPLEX.items():  # node name -> OD complex id
        sub = sel[sel["origin"].eq(c) | sel["dest"].eq(c)]
        bynode[node] = float(sub["rides"].sum())
    return sorted(bynode, key=bynode.get)


class LEngine:
    """Vectorized Wolk-style option accounting on the measured L corridor."""

    def __init__(self, corridor: CorridorL, day_type: str, wp: float = 2.0,
                 vot: float = 10.0, verbose: bool = True):
        self.c = corridor
        self.dt = day_type
        self.wp = wp
        self.vot = vot
        self.verbose = verbose

        # demand complex -> corridor node (every L complex holds exactly one
        # L stop; the 6 merged complexes resolve through their L stop)
        self.c2node = {}
        for c in L_COMPLEXES:
            for s in corridor.complex_stops.get(c, ()):
                if s in corridor.stop2node:
                    self.c2node[c] = corridor.stop2node[s]
                    break
            self.c2node.setdefault(c, None)
        miss = [c for c, v in self.c2node.items() if v is None]
        if miss:
            raise ValueError(f"unresolvable L complexes: {miss}")
        self.c2idx = {c: L_NODE_ORDER.index(n) for c, n in self.c2node.items()}

        # measured primitives via the (parameterized) ChoiceModel prep
        self.cm = ChoiceModel(corridor, None, day_type=day_type,
                              walk_penalty=wp, node_stops_map=None,
                              walk_aps=L_NODE_ORDER, verbose=False)
        self.ride, self.wait, self._dwells = {}, {}, {}
        for d in (0, 1):
            kmd = corridor._keymat(day_type, "L", d)
            enc = kmd["enc"]
            idx = np.arange(kmd["kmax"])
            R = np.full((N, N), np.inf)
            W = np.full(N, np.inf)
            D = np.zeros(N)
            for i, ni in enumerate(L_NODE_ORDER):
                ei = self.cm._E(("N", ni))
                reach = self.cm._reach.get(("L", d), {}).get(ei, {})
                for j, nj in enumerate(L_NODE_ORDER):
                    e = reach.get(self.cm._E(("N", nj)))
                    if e is not None and e[0] > 0:
                        R[i, j] = e[1]
                gaps = self.cm._head.get(("L", d), {}).get(ei)
                if gaps is not None and len(gaps) > 1:
                    W[i] = float(np.mean(gaps)) / 2.0
                pf = enc == ei
                has = pf.any(axis=1)
                if has.any():
                    pos = np.where(pf, idx[None, :], kmd["kmax"]).min(axis=1)
                    v = (kmd["dep"][has, pos[has].astype(int)]
                         - kmd["arr"][has, pos[has].astype(int)])
                    v = v[np.isfinite(v)]
                    # v is in MINUTES (keymat arr/dep are arr_min/dep_min) and
                    # all costs are minutes — no /60 (that would shrink the
                    # synthesis dwell 60x; the 8st anchor block does *60 for
                    # seconds display, which is the correct direction).
                    D[i] = float(np.median(v)) if len(v) else 0.0
            self.ride[d], self.wait[d], self._dwells[d] = R, W, D
        # (2, N) minutes — direction x station; cost terms and the verbose
        # line index it as self.dwell[dir, station]
        self.dwell = np.stack([self._dwells[0], self._dwells[1]])
        self.walk = np.asarray(self.c.walk_matrix, dtype=float)

        # direction convention: dir 0 = 8av->canarsie iff that terminus
        # pair has measured reach in dir 0 (exactly one dir can)
        r0 = np.isfinite(self.ride[0][0, N - 1])
        r1 = np.isfinite(self.ride[1][0, N - 1])
        if r0 == r1:
            raise ValueError("direction check failed: 8av->canarsie reachable "
                             f"both/neither (r0={r0}, r1={r1})")
        self.dir0_is_8av_can = bool(r0)
        if self.verbose:
            i3 = L_NODE_ORDER.index("3av")
            log(f"engine {day_type}: wp={wp} VoT=${vot} "
                f"dir0={'8av->canarsie' if self.dir0_is_8av_can else 'canarsie->8av'}; "
                f"wait med {np.nanmedian(self.wait[0]):.2f}/{np.nanmedian(self.wait[1]):.2f} min; "
                f"dwell med 3av {self.dwell[0][i3] * 60:.0f}/{self.dwell[1][i3] * 60:.0f} s")

    # ------------------------------------------------------------ cell arrays
    def cell_arrays(self, demand: pd.DataFrame, archetype: str):
        sel = demand[demand["archetype"] == archetype]
        io = np.array([self.c2idx[o] for o in sel["origin"]], dtype=int)
        id_ = np.array([self.c2idx[d] for d in sel["dest"]], dtype=int)
        rides = sel["rides"].to_numpy(float)
        sup = sel["super_bound"].to_numpy(bool)
        ok0 = (POS[io] < POS[id_]) == self.dir0_is_8av_can
        d = np.where(ok0, 0, 1)
        return sel, io, id_, rides, sup, d

    # ------------------------------------------------------------- evaluation
    def evaluate(self, demand: pd.DataFrame, archetype: str, kill_nodes,
                 hm: float = 1.0, dwell_s: float | None = None):
        """Per-cell best door-to-door cost (min) under the scenario config.

        kill_nodes: station names removed from the pattern (rides from/to
        them infeasible; spanning rides lose their dwell). hm: headway
        multiplier on every boarding wait. dwell_s: constant dwell (s)
        applied at every killed stop (the Wolk 20-90 s test) instead of
        the measured per-stop dwell.
        """
        sel, io, id_, rides, sup, d = self.cell_arrays(demand, archetype)
        n = len(sel)
        Ridx = (np.array([L_NODE_ORDER.index(s) for s in kill_nodes], dtype=int)
                if kill_nodes else np.zeros(0, dtype=int))
        killmask = np.zeros(N, dtype=bool)
        killmask[Ridx] = True

        # per-cell primitives, direction-resolved
        ride = np.where(d == 0, self.ride[0][io, id_], self.ride[1][io, id_])
        wait = np.where(d == 0, self.wait[0][io], self.wait[1][io])

        def dwellv(s):
            """per-cell dwell (min) at station s in the cell's direction"""
            return np.where(d == 0, self.dwell[0, s], self.dwell[1, s])

        def kill_dwell(s):
            if dwell_s is not None:
                return np.full(n, dwell_s / 60.0)
            return dwellv(s)

        # 1) direct
        c_direct = wait + ride
        for s in Ridx:
            lo, hi = np.minimum(POS[io], POS[id_]), np.maximum(POS[io], POS[id_])
            m = (lo < POS[s]) & (POS[s] < hi)
            c_direct = c_direct - np.where(m, kill_dwell(s), 0.0)
        c_direct = np.where(killmask[io] | killmask[id_], np.inf, c_direct)

        # 2) alight-x: (n, N) — ride O->x, then walk x->D. The row fancy
        # index must stay 1-D: R[io, :] is (n, N), but R[io[:, None], :]
        # is (n, 1, N) and would silently broadcast against (n, N) terms.
        ride_ax = np.where(d[:, None] == 0,
                           self.ride[0][io, :], self.ride[1][io, :])
        assert ride_ax.shape == (n, N), f"alight shape {ride_ax.shape}"
        wait_a = np.where(d[:, None] == 0, self.wait[0][io][:, None],
                          self.wait[1][io][:, None])
        wx = self.walk[:, id_].T  # (n, N): walk(x -> D_k) per cell
        dsum_ax = np.zeros((n, N))
        for s in Ridx:
            lo = np.minimum(POS[io][:, None], POS[None, :])
            hi = np.maximum(POS[io][:, None], POS[None, :])
            m = (lo < POS[s]) & (POS[s] < hi)  # (n, N)
            dsum_ax = dsum_ax + m * kill_dwell(s)[:, None]
        c_alight = wait_a + ride_ax + self.wp * wx - dsum_ax
        # infeasible if the alight station x is killed (no stop there) OR
        # the origin O is killed (the rider's boarding station no longer
        # stops — the ride O->x is not a real option anymore)
        c_alight = np.where(np.isfinite(ride_ax) & ~killmask[None, :]
                            & (~killmask[io])[:, None],
                            c_alight, np.inf)

        # 3) board-x: (n, N) — walk O->x, then ride x->D. R[:, id_] is
        # (N, n); transpose to (n, N) (the [None, :] variant is 3-D and
        # would silently broadcast).
        ride_xd = np.where(d[:, None] == 0,
                           self.ride[0][:, id_].T, self.ride[1][:, id_].T)
        assert ride_xd.shape == (n, N), f"board shape {ride_xd.shape}"
        wait_x = np.where(d[:, None] == 0,
                          self.wait[0][None, :],
                          self.wait[1][None, :])
        xo = self.walk[io]  # (n, N): walk(O_k -> x)
        dsum_xd = np.zeros((n, N))
        for s in Ridx:
            lo = np.minimum(POS[None, :], POS[id_][:, None])
            hi = np.maximum(POS[None, :], POS[id_][:, None])
            m = (lo < POS[s]) & (POS[s] < hi)  # (1,N)x(n,1) -> already (n, N)
            dsum_xd = dsum_xd + m * kill_dwell(s)[:, None]
        c_board = self.wp * xo + wait_x + ride_xd - dsum_xd
        # infeasible if the board station x is killed OR the destination D
        # is killed (the train no longer stops at D, so it cannot drop the
        # rider there — the ride x->D is not a real option anymore)
        c_board = np.where(np.isfinite(ride_xd) & ~killmask[None, :]
                           & (~killmask[id_])[:, None],
                           c_board, np.inf)

        # 4) headway scenario (D/G): every boarding wait scales
        if hm != 1.0:
            c_direct = np.where(np.isfinite(c_direct),
                                c_direct + (hm - 1.0) * wait, np.inf)
            c_alight = np.where(np.isfinite(c_alight),
                                c_alight + (hm - 1.0) * wait_a, np.inf)
            c_board = np.where(np.isfinite(c_board),
                               c_board + (hm - 1.0) * wait_x, np.inf)

        best = np.minimum(np.minimum(c_direct, c_alight.min(axis=1)),
                          c_board.min(axis=1))
        return dict(sel=sel, io=io, id_=id_, rides=rides, sup=sup, d=d,
                    best=best, c_direct=c_direct, wait=wait, ride=ride,
                    killmask=killmask, Ridx=Ridx)

    def baseline(self, demand: pd.DataFrame, archetype: str) -> dict:
        return self.evaluate(demand, archetype, kill_nodes=[])

    def delta(self, demand: pd.DataFrame, archetype: str, kill_nodes,
              hm: float = 1.0, dwell_s: float | None = None) -> dict:
        base = self.baseline(demand, archetype)
        sc = self.evaluate(demand, archetype, kill_nodes, hm, dwell_s)
        # 8st convention (positive = helps): time SAVED = baseline cost -
        # scenario cost. (Inverted 2026-11-26: the session-38 build emitted
        # scen - base, i.e. + = time ADDED; the handoff doc read its B
        # "+$1.05M/yr at the measured 50 s dwell" as a gain through the 8st
        # convention. Truth: at the measured 50 s dwell removing 3 Av is a
        # NET LOSS — through riders save 457 h/day, displaced 3av-endpoint
        # riders add 774 h/day, net -317 h/day. The sign flips to a gain at
        # assumed dwell >= ~80 s (wp 2) or at wp <= ~1.4. The canonical 8st
        # project convention is positive = helps; this engine now matches.)
        sc["delta"] = base["best"] - sc["best"]
        valid = np.isfinite(sc["best"]) & np.isfinite(base["best"])
        sc["n_unserved"] = int((~valid).sum())
        sc["rides"] = np.where(valid, sc["rides"], 0.0)
        sc["delta"] = np.where(valid, sc["delta"], 0.0)
        # decomposition: through cells (a killed stop strictly between the
        # endpoints) vs displaced cells (an endpoint is a killed station)
        through = np.zeros(len(sc["rides"]), dtype=bool)
        for s in sc["Ridx"]:
            lo, hi = np.minimum(sc["io"], sc["id_"]), np.maximum(sc["io"], sc["id_"])
            through |= (lo < POS[s]) & (POS[s] < hi)
        sc["through"] = through
        sc["displaced"] = (sc["killmask"][sc["io"]]
                           | sc["killmask"][sc["id_"]]) & ~through
        return sc


def run(demand: pd.DataFrame, eng_wd: LEngine, eng_we: LEngine,
        wp_list: list, dwell_list: list, vot: float = 10.0,
        usage_rank: list | None = None, quick: bool = False) -> pd.DataFrame:
    """Scenario x archetype x wp x dwell sweep."""
    usage_rank = usage_rank or []
    rows = []
    for scen, spec in SCENARIOS.items():
        if quick and scen not in ("A", "B", "D", "G"):
            continue
        for arch in ARCHETYPES:
            eng = eng_wd if arch != "weekend" else eng_we
            kill = spec["kill"]
            if isinstance(kill, str) and kill.startswith("least"):
                kill_nodes = usage_rank[:int(kill.replace("least", ""))]
            else:
                kill_nodes = kill or []
            dws = [None] if spec["kill"] is None else dwell_list
            for dw in dws:
                for wp in wp_list:
                    eng.wp = wp
                    sc = eng.delta(demand, arch, kill_nodes, spec["hm"], dw)
                    r, dm = sc["rides"], sc["delta"]
                    usd = dm * r * eng.vot / 60.0
                    rows.append(dict(
                        scenario=scen, archetype=arch,
                        day_type="weekend" if arch == "weekend" else "weekday",
                        wp=wp, dwell_s=(dw if dw is not None else "measured"),
                        n_cells=int(len(r)), n_unserved=sc["n_unserved"],
                        riders_per_day=float(r.sum()),
                        through_riders=float(r[sc["through"]].sum()),
                        displaced_riders=float(r[sc["displaced"]].sum()),
                        super_riders_per_day=float(r[sc["sup"]].sum()),
                        dmin_per_day=float((dm * r).sum()),
                        through_min_per_day=float((dm * r)[sc["through"]].sum()),
                        displaced_min_per_day=float((dm * r)[sc["displaced"]].sum()),
                        usd_per_day=float(usd.sum())))
    return pd.DataFrame(rows)


def wolk_repro(res: pd.DataFrame, arch: str = "sem_wd", wp: float = 2.0,
               dwell_s: float | None = None) -> dict:
    """The Wolk table for scenario B: through riders/hours, displaced
    riders/hours, net hours/day, $/day, $/yr."""
    want = ["measured"] if dwell_s is None else [dwell_s]
    sel = res[(res["scenario"] == "B") & (res["archetype"] == arch)
              & (res["wp"] == wp) & (res["dwell_s"].astype(str).isin(
                  ["measured"] if dwell_s is None else [str(dwell_s)]))]
    if not len(sel):
        return {}
    r = sel.iloc[0]
    # signed hours under the 8st convention: through > 0 = time saved,
    # displaced < 0 = time added (the wp-weighted walk cost). net = the
    # signed sum (negative = the removal adds rider time = a loss).
    th, dh = r["through_min_per_day"] / 60.0, r["displaced_min_per_day"] / 60.0
    return {
        "through_riders": round(r["through_riders"]),
        "through_hours_day_saved": round(th, 0),
        "displaced_riders": round(r["displaced_riders"]),
        "displaced_hours_day_added": round(-dh, 0),
        "net_hours_day": round(th + dh, 0),
        "net_note": "signed sum; negative = the removal ADDS rider time "
                    "(a net loss)",
        "usd_day": round(r["usd_per_day"], 0),
        "usd_year": round(r["usd_per_day"] * 365, 0),
        "dwell_used_s": r["dwell_s"],
        "super_riders_share": round(r["super_riders_per_day"] / max(r["riders_per_day"], 1), 3),
        "wolk_target": {"through_riders": 177000, "through_hours_day_saved": 2655,
                        "displaced_hours_day_added": 832, "net_hours_day": 1824,
                        "note": "stopthestop.com (Jan-Aug 2026 OD, full-network "
                                "RAPTOR routing). His through count includes "
                                "multi-line origins/destinations the L-endpoint "
                                "OD cannot — ours is the single-line lower "
                                "bound; super-complex cells inflate toward his. "
                                "Per-rider mechanics match (his walk 4.5 min "
                                "real vs ours 4.4; his through save 0.90 min vs "
                                "ours 0.83 at 50 s); the gap is population: "
                                "his through 177k / displaced 11k (ratio 0.062) "
                                "vs ours 32.9k / 5.3k (ratio 0.16)."},
    }


def removal_ranking(eng: LEngine, demand: pd.DataFrame, arch: str,
                    vot: float) -> pd.DataFrame:
    """The 24-stop removal sweep (our Wolk 298/356 analog): each L stop
    removed singly, measured dwell, wp = eng.wp. Sign = the 8st convention:
    positive usd = the removal SAVES rider time = a net system gain
    (negative = the removal costs riders; Wolk: 298/356 system stops would
    COST if cut). Result on the measured L: NONE of the 24 removals is
    net-positive at the measured dwell — the L is a healthy 4-min-headway /
    50-s-dwell line where Wolk-style surgery mostly hurts. The $0.00 first
    entry (bdjunction) is the defect-#3 data-gap artifact, not a gain."""
    rows = []
    for i, node in enumerate(L_NODE_ORDER):
        sc = eng.delta(demand, arch, [node], 1.0, None)
        r, dm = sc["rides"], sc["delta"]
        usd = dm * r * vot / 60.0
        c = L_NODE_COMPLEX[node]
        usage = float(demand[(demand["archetype"] == arch)
                             & (demand["origin"].eq(c) | demand["dest"].eq(c))]
                      ["rides"].sum())
        rows.append(dict(
            station=node, position=i + 1, usage_per_day=usage,
            through_riders=float(r[sc["through"]].sum()),
            displaced_riders=float(r[sc["displaced"]].sum()),
            dmin_per_day=float((dm * r).sum()),
            usd_per_day=float(usd.sum()),
            usd_year=float(usd.sum() * 365)))
    return pd.DataFrame(rows).sort_values("usd_per_day")


def main():
    t0 = time.time()
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--wp", default="1,2,3")
    ap.add_argument("--dwell", default="20,50,90,120")
    args = ap.parse_args()
    wp_list = [float(x) for x in args.wp.split(",")]
    dwell_list = [float(x) for x in args.dwell.split(",")]
    vot = 10.0

    corridor = CorridorL(verbose=True)
    demand = load_demand()
    usage_rank = least_used_stops(demand)
    log(f"least-used order: {usage_rank}")

    wp0 = 2.0 if 2.0 in wp_list else wp_list[0]
    eng_wd = LEngine(corridor, "weekday", wp=wp0, vot=vot)
    eng_we = LEngine(corridor, "weekend", wp=wp0, vot=vot)

    t1 = time.time()
    res = run(demand, eng_wd, eng_we, wp_list, dwell_list, vot=vot,
              usage_rank=usage_rank, quick=args.quick)
    log(f"scenario grid in {time.time() - t1:.0f}s ({len(res)} rows)")

    # self-check: under A the direct option must be the best (the train
    # beats the walk on any span); quantify the max violation. Cells with
    # no measured direct ride (inf — the bdjunction ghost endpoints, MTA
    # defect #3: zero L22 rows in the 2026 planning file) cannot be
    # checked and are masked, but logged; they ride the alight/board
    # walk bridge.
    for eng in (eng_wd, eng_we):
        a = eng.evaluate(demand, "sem_wd", kill_nodes=[])
        nodir = ~np.isfinite(a["c_direct"])
        chk = np.isfinite(a["c_direct"]) & np.isfinite(a["best"])
        viol_raw = np.where(chk, a["c_direct"] - a["best"], 0.0)
        viol = float(viol_raw[chk].max()) if chk.any() else 0.0
        log(f"self-check {eng.dt}: max (direct - best) under A = "
            f"{max(viol, 0):.4f} min over {int(chk.sum())} checked cells "
            f"({int(nodir.sum())} no-direct — ghost endpoints, defect #3; "
            f"served via alight/board) "
            f"({'OK' if viol < 0.5 else 'VIOLATION — investigate'})")

    # Wolk reproduction (B, sem_wd, wp 2): the 50 s point (which IS the
    # measured dwell — see notes.measured_dwell_grid). B has no 'measured'
    # row in res (its sweep is the constant dwell list), so fetch 50 s.
    wk = {}
    for dw in ([None, 50.0] if 50.0 not in dwell_list else [50.0]):
        w = wolk_repro(res, "sem_wd", 2.0, dw)
        if w:
            wk[f"dwell_{int(dw) if dw else 'measured'}s"] = w

    # all-archetype annualized B (5*mean(3 wd) + 2*we)/7, wp 2 — the
    # owner-facing headline figure, per dwell point of the sweep
    b_ann = {}
    for dw in sorted({str(x) for x in res[(res["scenario"] == "B") & (res["wp"] == 2.0)]["dwell_s"]}):
        sub = res[(res["scenario"] == "B") & (res["wp"] == 2.0)
                  & (res["dwell_s"].astype(str) == dw)]
        s = sub.groupby("archetype")["usd_per_day"].sum()
        ann = sum(annual_weight(a) * float(s.get(a, 0.0)) for a in ARCHETYPES)
        b_ann[f"dwell_{dw}s"] = {"usd_day_eq": round(ann, 0),
                                 "usd_year": round(ann * 365, 0)}

    eng2 = LEngine(corridor, "weekday", wp=2.0, vot=vot, verbose=False)
    rank = removal_ranking(eng2, demand, "sem_wd", vot)

    os.makedirs(os.path.dirname(RESULTS_OUT), exist_ok=True)
    res.to_csv(RESULTS_OUT, index=False)
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "v1-l-mirror",
        "project": "8th Street — Act Two, Part One: the L mirror (Wolk "
                   "reproduction through the 8st machine)",
        "sources": {
            "corridor": "data/processed/corridor_l_meta.json (CorridorL: the "
                        "measured 2026 L service world)",
            "demand": "data/processed/sim_demand_l.csv (kind L; the 2026 OD; "
                      "per-day pair-archetype totals; hour dimension "
                      "collapsed — day-level cost convention)",
        },
        "conventions": {
            "vot_usd_hr": vot,
            "walk_penalty_sweep": wp_list,
            "dwell_sweep_s": dwell_list,
            "annual_weight": "(5*mean(3 wd archetypes) + 2*weekend)/7 — 8st rule",
            "cost": "day-level means; origin walk 0 (scenario-invariant, cancels); "
                    "wait = E[H]/2 on measured headway gaps",
            "dwell_benefit": "through riders save the dwell(s) at killed stops "
                             "strictly between their endpoints (measured per "
                             "stop, or the sweep constant for B/G); killed "
                             "endpoints are forced onto alight-x/board-x "
                             "options over the 24 stations (24x24 OSM walk "
                             "matrix x wp)",
            "super_bound": "cells touching the 6 merged complexes count the "
                           "full station OD = the Wolk station-level upper "
                           "bound (reported separately in super_riders)",
        },
        "notes": {
            "sign_convention": ("8st project convention: POSITIVE usd/dmin = "
                                "the scenario SAVES rider time = helps (delta "
                                "= best(A) - best(scen)). The session-38 build "
                                "emitted the OPPOSITE sign (scen - base); the "
                                "handoff doc read its B numbers through the 8st "
                                "convention and reported 'removing 3 Av is a net "
                                "gain of ~$1.05M/yr at the measured 50 s dwell'. "
                                "Inverted 2026-11-26: at the measured 50 s dwell "
                                "(the 2026 planning file's own published value, "
                                "uniform in both directions) removing 3 Av is a "
                                "NET LOSS — through riders (32,937/day sem_wd) "
                                "save 50 s each = 457 h/day, but displaced "
                                "3av-endpoint riders (5,290/day) add ~8.8 min "
                                "each (the wp-2-weighted walk; 4.4 min real — "
                                "matching Wolk's own 4.5) = 774 h/day; net "
                                "-317 h/day = -$3,167/day sem_wd = "
                                "-$1.05M/yr all-arch. The sign flips to a gain "
                                "at assumed dwell >= ~80 s (wp 2: 90s "
                                "+$1,019, 120s +$4,159 sem_wd) or at "
                                "wp <= ~1.4 (wp 1: zero-crossing ~42 s; at 50 s "
                                "a small +$752/day gain). Wolk's headline gain "
                                "stands on his FULL-NETWORK population (177k "
                                "through vs our 32.9k single-line lower bound; "
                                "displaced 11k vs 5.3k) with per-rider "
                                "mechanics matching within ~8%. On the 24-stop "
                                "sweep NONE of the 24 L removals is net-positive "
                                "at the measured dwell — the L is a healthy "
                                "4.0-min-headway / 50-s-dwell line where "
                                "Wolk-style surgery mostly hurts."),
            "b_unserved_62": ("Under B (3av killed), 2 cells / 62 riders/day "
                              "(118<->621: the 3av endpoint is killed AND the "
                              "621 Broadway Junction endpoint is the defect-#3 "
                              "ghost, so every option is infeasible) become "
                              "unserved and are excluded from the welfare sum "
                              "(counted in n_unserved). They lose ALL "
                              "door-to-door service in B; counting them at zero "
                              "understates the removal's loss by roughly their "
                              "baseline A cost (~$400/day at VoT $10) — the "
                              "reported B loss is a slightly conservative lower "
                              "bound. This interaction (killed x ghost) cannot "
                              "happen for the other 23 stops."),
            "mta_source_defect_l22": ("MTA source defect #3: the 2026 "
                                      "planning file (sched_2026_full_dedup.csv, "
                                      "2.49 GB) contains ZERO rows with "
                                      "gtfs_stop_id=L22 (Broadway Junction) for "
                                      "line L, although the Oct-2026 GTFS lists "
                                      "L22 as a base stop (L05 = 8 Av has 90,846 "
                                      "rows; the 23 stops present in the planning "
                                      "file match the Oct-2026 renumbering "
                                      "exactly). Consequence in the engine "
                                      "(handled conservatively, no fabrication): "
                                      "bdjunction is a ghost station — no measured "
                                      "rides/headways/dwells (all inf/0). The 42 "
                                      "cells / 2,012 riders/day (~2.7%) touching "
                                      "OD complex 621 in sem_wd are served in "
                                      "scenario A by alight-x/board-x walk-bridge "
                                      "options only (the walk matrix is fully "
                                      "finite after the island repair). Removing "
                                      "bdjunction therefore shows exactly $0.00 in "
                                      "the ranking — a DATA-GAP ARTIFACT, not "
                                      "evidence the removal is free (the bias is "
                                      "upper-bound: real dwells/rides would only "
                                      "add cost to the removal). Do not read "
                                      "bdjunction = 0 as 'net-neutral removal'."),
            "measured_dwell_grid": ("Scenario B / C* / G rows exist only for "
                                     "the constant dwell sweep (20/50/90/120 s); "
                                     "their 'measured' grid cells are intentionally "
                                     "NaN. The corridor keymat median(dep-arr) for "
                                     "3av is exactly 50.000 s in all four (day-type "
                                     "x direction) combinations — the L's line-level "
                                     "published-dwell median extrapolated to 3av "
                                     "lands exactly on the 50 s synthesis cap "
                                     "(17-19 of the 24 nodes sit exactly on the cap; "
                                     "the off-cap nodes carry PUBLISHED stop-level "
                                     "medians: 14st 60s, bedford 60s, lorimer 60s, "
                                     "myrtle 60/90s, atlantic 60s, e105 30/90s). "
                                     "So B's 50 s row IS the measured-dwell row and "
                                     "running both would double-count the identical "
                                     "computation. Scenarios A and D (no killed "
                                     "stops, no dwell to sweep) run once at "
                                     "dwell_s='measured'."),
        },
        "scenarios": SCENARIOS,
        "least_used_order": usage_rank,
        "wolk_repro_B": wk,
        "b_annualized_allarch_wp2": b_ann,
        "removal_ranking": json.loads(rank.to_json(orient="records")),
        "rank_note": "ascending usd = most costly removal first (8st sign "
                     "convention: positive = helps; all 24 entries are <= 0 "
                     "at the measured dwell: bedford -$71,043 .. bdjunction "
                     "$0.00). Wolk found 298/356 system stops would COST if "
                     "cut — on the measured L, all 24 do; the bdjunction $0 "
                     "entry is the defect-#3 data-gap artifact, not a neutral-"
                     "removal proof.",
    }
    with open(S_META_OUT, "w") as f:
        json.dump(meta, f, indent=2, default=str)
    log(f"wrote {RESULTS_OUT} + {S_META_OUT}")
    log(f"done in {time.time() - t0:.0f}s")

    print("\n=== B (Wolk case) $/day by archetype, wp=2 (positive = helps) ===")
    b = res[(res["scenario"] == "B") & (res["wp"] == 2.0)]
    for dw in (b["dwell_s"].unique()):
        sub = b[b["dwell_s"] == dw]
        s = sub.groupby("archetype")["usd_per_day"].sum()
        ann = sum(annual_weight(a) * s.get(a, 0.0) for a in ARCHETYPES)
        print(f"  dwell={dw}: "
              + "  ".join(f"{a}={s.get(a, 0.0):+,.0f}" for a in ARCHETYPES)
              + f"   -> annual ${ann:,.0f}/day-equivalent")
    print("\n=== canonical grid (sem_wd, VoT $10, $/day) ===")
    piv = res[res["archetype"] == "sem_wd"].pivot_table(
        index="scenario", columns=["wp", "dwell_s"], values="usd_per_day")
    print(piv.round(0).to_string())
    print("\n=== removal ranking (sem_wd, wp=2, measured dwell; $/day; "
          "+ = removal helps riders — NONE do) ===")
    print(rank[["station", "position", "usage_per_day", "through_riders",
                "displaced_riders", "dmin_per_day", "usd_per_day"]]
          .assign(usage_per_day=lambda x: x["usage_per_day"].round(0),
                  through_riders=lambda x: x["through_riders"].round(0),
                  displaced_riders=lambda x: x["displaced_riders"].round(0))
          .round(1).to_string(index=False))


if __name__ == "__main__":
    main()
