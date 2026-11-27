#!/usr/bin/env python
"""
L mirror (Act Two, Part One) — the 2026 L line (8 Av <-> Canarsie, 24
stations) through the 8st project's own machine: a Corridor subclass that
reuses the FROZEN 8st corridor's entire pipeline (planning-file parse,
midnight repair, trip split, dwell synth, karr/kdep, terminal imputation,
rep-day filter, keymats, pair_samples, headway_samples) verbatim, with the
corridor-specific bits overridden for the L:

  * node set     = the 24 L nodes (base stops L01..L29, the 5 removed
                   station codes L04/L07/L09/L18/L23 excluded — the
                   Oct-2026 GTFS and the planning file agree on 24)
  * service file = sched_2026_full_dedup.csv ONLY (the 2025 BMT file is
                   skipped — the L appears only in the 2026 file; reading
                   the 1.2 GB 2025 file for an empty BMT set would be
                   pure waste)
  * complex map  = the 24 OD complexes of the L (session 36 verification,
                   see below) + stop->complex overrides for the two L
                   stops the entrances file lacks (L03, L22)
  * pattern      = 24-bit over L_NODE_ORDER (the parent hardcodes the 10
                   BMT nodes)
  * walk matrix  = 24x24 over the L-corridor walk graph
                   (data/raw/osm/walk_network_l.graphml, built by
                   src/geo/build_walk_graph_l.py from the same local
                   Geofabrik PBF with the same 1.34 m/s / UTM 18N
                   convention); skipped with a warning when the graph is
                   not built yet
  * meta         = data/processed/corridor_l_meta.json

WHY THE 2026 WORLD
-------------------
Wolk-comparable: his stopthestop.com case uses Jan-Aug 2026 OD + the
Oct-2026 GTFS; the L's 8Av<->Canarsie 24-station config has been stable
since >= Jan 2026 (NOT part of the mid-2026 "W monster" re-plan — the
8st dictionary ~L171 confirms the re-plan left the L untouched). The 8st
canonical project stays on 2025; this mirror is a separate world.

THE COMPLEX-ID TRAP (verified 2026-11-21, session 36 — read before
touching the demand layer)
---------------------------
The MTA OD dataset (28vm-gjqr) and the station_entrances dataset
(i9wp-a4ja) use DIFFERENT complex-id numbering that mostly AGREE but
diverge at shared stations:

  * the 18 L-only complexes (118 3 Av, 119 1 Av, 120 Bedford, 122
    Graham, 123 Grand (L), 124 Montrose, 125 Morgan, 126 Jefferson,
    127 DeKalb (L), 129 Halsey, 130 Wilson, 131 Bushwick, 133 Atlantic,
    134 Sutter, 135 Livonia, 136 New Lots (L), 137 E 105 St, 138
    Canarsie): SAME id in both, entrances file name "3 Av" vs OD name
    "3 Av (L)".
  * the 6 merged complexes differ:
      entrances 602 = "34 St-Herald Sq"   | OD 602 = "14 St-Union Sq
                                                  (4,5,6,L,N,Q,R,W)"
      entrances 607 = "14 St-Union Sq"    | OD 607 = "34 St-Herald Sq
                                                  (B,D,F,M,N,Q,R,W)"
    i.e. the OD file SWAPS 602/607 vs the entrances file (the 8st
    project's anchor 602 = 14 St-Union Sq is the OD-side meaning).
  * a naive id mapping of the L's Manhattan stations therefore maps to
    the WRONG stations: 26 (BMT DeKalb) / 71 (BMT 8 Av (N)) / 99 (M
    Lorimer) are BMT stations, NOT the L's DeKalb/8 Av/Lorimer. The
    L's actual OD complexes are:
      8 Av = 618 "14 St/8 Av (A,C,E,L)"
      6 Av = 601 "14 St/6 Av (1,2,3,L,F,M)"
      14 St = 602 "14 St-Union Sq (4,5,6,L,N,Q,R,W)"   (super-complex)
      Lorimer = 629 "Metropolitan Av/Lorimer St (G,L)"
      Myrtle-Wyckoff = 630 "Myrtle-Wyckoff Avs (M,L)"
      Broadway Junction = 621 "Broadway Junction (A,C,J,Z,L)"
    verified against BOTH the completed 8st od_2026 targets file and the
    in-flight od_2026_l star-slice.
  * the 6 merged complexes are SUPER-COMPLEXES: their OD flows include
    every line at that physical station (14 St = 4/5/6/L/N/Q/R/W).
    Treating the full OD flow as L demand is an UPPER BOUND (the Wolk
    convention — he also used station-level OD); the 18 L-only
    complexes are clean. The 3 Av deep-dive (Wolk's target) is L-only.
  * the entrances file has NO entrance rows for L03 (L at 14 St) and
    L22 (L at Broadway Junction) — complex stops 602/621 get those stop
    ids via COMPLEX_STOP_OVERRIDES_L so L trips emit the right complex
    keys; the OD-side id is what matters for demand matching.

Demand note: od_2026_l_oadata.csv (the in-flight star-slice) was pulled
with the NAIVE id set (26/71/99/231/352 + the 18 L-only + 601/602/621/
630 + name-contains 6 Av). Because the OD file is bidirectional and the
star condition is OR over both endpoints, EVERY flow between any two of
the 24 L complexes is still captured (618/629 appear on the partner
side); only 618/629-anchored flows to non-L partners are missing (a
supplementary pull, job od_2026_l_supp.json). The BMT-adjacent flows
(26/71/99/231/352) are kept as a separately-labeled adjacency context.
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if __package__ in (None, ""):  # allow `python src/simulation/corridor_l.py`
    sys.path.insert(0, os.path.join(PROJECT, "src"))

from simulation.corridor import (  # noqa: E402 (constants reused, single source of truth)
    Corridor, SCHED_2026, REP_DAYS, PLANNING_COLS, TIME_FMT, SDATE_FMT,
    WOLK_DWELL_S, DWELL_MAX_MEASURED_S, DWELL_MIN_N, SPLIT_GAP_MIN,
    NODE_BASE_STOPS, ENTRANCES_ALL, _split_stops,
)

GTFS_SUPP = os.path.join(PROJECT, "data", "raw", "gtfs_supplemented")
L_WALK_GRAPH = os.path.join(PROJECT, "data", "raw", "osm", "walk_network_l.graphml")
META_OUT = os.path.join(PROJECT, "data", "processed", "corridor_l_meta.json")

# --------------------------------------------------------------------------- #
# Logical nodes (route order 8 Av -> Canarsie; the 5 removed station codes     #
# L04/L07/L09/L18/L23 are absent from the Oct-2026 GTFS and the planning file) #
# --------------------------------------------------------------------------- #
L_NODE_STOPS = {
    "8av":        ["L01"],
    "6av":        ["L02"],
    "14st":       ["L03"],
    "3av":        ["L05"],
    "1av":        ["L06"],
    "bedford":    ["L08"],
    "lorimer":    ["L10"],
    "graham":     ["L11"],
    "grand":      ["L12"],
    "montrose":   ["L13"],
    "morgan":     ["L14"],
    "jefferson":  ["L15"],
    "dekalb":     ["L16"],
    "myrtle":     ["L17"],
    "halsey":     ["L19"],
    "wilson":     ["L20"],
    "bushwick":   ["L21"],
    "bdjunction": ["L22"],
    "atlantic":   ["L24"],
    "sutter":     ["L25"],
    "livonia":    ["L26"],
    "newlots":    ["L27"],
    "e105":       ["L28"],
    "canarsie":   ["L29"],
}
L_NODE_ORDER = list(L_NODE_STOPS)

# node -> OD complex id (2026 OD dataset scheme — the complex ids the
# od_2026_l star-slice carries; verified session 36, see module docstring).
L_NODE_COMPLEX = {
    "8av": "618", "6av": "601", "14st": "602", "3av": "118", "1av": "119",
    "bedford": "120", "lorimer": "629", "graham": "122", "grand": "123",
    "montrose": "124", "morgan": "125", "jefferson": "126", "dekalb": "127",
    "myrtle": "630", "halsey": "129", "wilson": "130", "bushwick": "131",
    "bdjunction": "621", "atlantic": "133", "sutter": "134", "livonia": "135",
    "newlots": "136", "e105": "137", "canarsie": "138",
}
L_COMPLEX_SET = set(L_NODE_COMPLEX.values())

# the L stops the entrances file has no rows for (verified: L03 and L22
# appear in NO complex of the entrances file) -> map them onto their OD
# complexes so L trips emit the complex keys the demand layer resolves.
COMPLEX_STOP_OVERRIDES_L = {
    "602": ("L03",),   # L at 14 St-Union Sq (super-complex; OD-side meaning)
    "621": ("L22",),   # L at Broadway Junction
}

L_WALK_APS = L_NODE_ORDER  # the 24 APs of the 24x24 walk matrix

# anchor stations for the meta sanity block (route order)
L_ANCHOR_NODES = ["8av", "6av", "14st", "3av", "1av", "bedford", "canarsie"]
L_SEGMENTS = [  # (from, to) in route order — both directions sampled
    ("8av", "14st"), ("14st", "3av"), ("3av", "1av"), ("1av", "bedford"),
    ("bedford", "canarsie"), ("8av", "canarsie"),
]


class CorridorL(Corridor):
    """The measured 2026 L-line world. All times in minutes (inherited)."""

    def __init__(self, feeds=("weekday", "weekend"), referenced=None,
                 walk_graph: str | None = None, verbose=True):
        self.verbose = verbose
        self.routes = ["L"]
        self.node_stops = {k: set(v) for k, v in L_NODE_STOPS.items()}
        self.stop2node = {s: k for k, v in self.node_stops.items() for s in v}
        # referenced = the 24 OD complexes (entrances-file ids; they exist
        # in the entrances file — 618/601/602/629/630/621 verified).
        self.referenced = set(referenced) if referenced is not None else L_COMPLEX_SET
        self.worlds = {dt: {} for dt in feeds}
        self.complex_stops = {}
        self.complex_name = {}
        self.stop2complex = {}
        self.pattern_stats = {}
        self.walk_matrix = None
        self.ap_points = {}
        self._walk_snap_meta = {}
        self._cache = {}
        self._dwell_meta = {}
        self._dwell_meta_line = {}
        self._dedup_meta = {}
        self._walk_graph = walk_graph or L_WALK_GRAPH

        t0 = time.time()
        self._log("building L corridor (2026 planning file, L only) ...")
        self._load_complex_map()
        self._planning_world(SCHED_2026, ["L"], "2026", feeds)
        for dt in feeds:
            self._pattern_stats(dt)
            self._log(f"world {dt}: " + ", ".join(
                f"{r}={len(t)}" for r, t in self.worlds[dt].items()))
        self._build_walk_matrix()
        self._write_meta()
        self._log(f"done in {time.time() - t0:.1f}s")

    # ------------------------------------------------------------- complex map
    def _load_complex_map(self):
        """Inherited logic, with the L overrides (the parent applies the
        8st-era COMPLEX_STOP_OVERRIDES {623: Q01}, which is a no-op for the
        L's referenced set — but the L stops L03/L22 need their own)."""
        en = pd.read_csv(ENTRANCES_ALL, dtype=str)
        en = en[en["Complex ID"].notna() & en["GTFS Stop ID"].notna()]
        self.complex_stops = {cid: _split_stops(g["GTFS Stop ID"].unique())
                              for cid, g in en.groupby("Complex ID")}
        for cid, extra in COMPLEX_STOP_OVERRIDES_L.items():
            if cid in self.complex_stops:
                self.complex_stops[cid] |= set(extra)
            else:
                self.complex_stops[cid] = set(extra)
        self.complex_name = en.groupby("Complex ID")["Stop Name"].first().to_dict()
        # NB: stop2complex is LAST-write-wins on a stop present in two
        # complexes. For the L every referenced complex holds exactly one
        # L stop, and no L stop id appears in two of them (verified), so
        # the mapping is unambiguous: L01->618, L02->601, L03->602, ...
        self.stop2complex = {s: cid for cid, ss in self.complex_stops.items()
                             for s in ss}
        if self.referenced is not None:
            self.complex_stops = {c: v for c, v in self.complex_stops.items()
                                  if c in self.referenced}
            self.stop2complex = {s: cid for cid, ss in self.complex_stops.items()
                                 for s in ss}
        # report which L stops resolve where (the load-bearing check)
        lmap = {s: self.stop2complex.get(s) for s in self.stop2node}
        self._log(f"complex map: {len(self.complex_stops)} complexes, "
                  f"{len(self.stop2complex)} base stops")
        for node, stops in self.node_stops.items():
            for s in sorted(stops):
                exp = L_NODE_COMPLEX[node]
                got = lmap.get(s)
                mark = "OK" if got == exp else f"!! expected {exp}"
                self._log(f"  {s} -> complex {got} ({mark})")

    # ----------------------------------------------------------------- key norm
    @staticmethod
    def _norm_key(key):
        if isinstance(key, tuple):
            return key
        if key in L_NODE_STOPS:
            return ("N", key)
        if key in NODE_BASE_STOPS:   # belt and braces (8st names)
            return ("N", key)
        return ("C", str(key))

    # ------------------------------------------------------- pattern stats (24-bit)
    def _pattern_stats(self, day_type: str):
        """Pattern bitstring census over the 24 L nodes (the parent
        hardcodes the 10 BMT nodes)."""
        for rt, tab in self.worlds.get(day_type, {}).items():
            if not len(tab):
                continue
            cnt: dict[tuple, int] = {}
            for d, nl in zip(tab["dir"], tab["nodes"]):
                pat = "".join("1" if n in nl else "0" for n in L_NODE_ORDER)
                k = (int(d), pat)
                cnt[k] = cnt.get(k, 0) + 1
            self.pattern_stats.setdefault(day_type, {})[rt] = pd.DataFrame(
                [(k[0], k[1], v) for k, v in cnt.items()],
                columns=["dir", "pattern", "trips"])

    # -------------------------------------------------------------- walk matrix
    def _ap_points_raw(self):
        """node -> [(lat, lon), ...]: every mapped ENTRANCE of the node's L
        stop (the entrances file rows whose GTFS Stop ID cell contains the
        L stop code — for the merged complexes this selects the L
        entrances among the complex's other-line entrances), falling back
        to the GTFS stop centroid where the entrances file has none
        (L03 / L22 — verified absent)."""
        en = pd.read_csv(ENTRANCES_ALL, dtype=str)
        st = pd.read_csv(os.path.join(GTFS_SUPP, "stops.txt"), dtype=str)
        pts = {}
        for node, stops in self.node_stops.items():
            lats, lons = [], []
            for s in stops:
                m = en["GTFS Stop ID"].map(lambda v: s in _split_stops([v]))
                sub = en[m]
                la = pd.to_numeric(sub["Entrance Latitude"], errors="coerce")
                lo = pd.to_numeric(sub["Entrance Longitude"], errors="coerce")
                ok = la.notna() & lo.notna()
                lats += la[ok].tolist()
                lons += lo[ok].tolist()
            if lats:
                pts[node] = list(zip(lats, lons))
                continue
            for s in stops:
                r = st[st["stop_id"] == s]
                if len(r):
                    pts[node] = [(float(r["stop_lat"].iloc[0]),
                                   float(r["stop_lon"].iloc[0]))]
                    break
            if node not in pts:
                raise ValueError(f"no AP points for {node} (entrances + GTFS)")
        return pts

    def _build_walk_matrix(self):
        """24x24 door-to-door walk minutes (Dijkstra, 1.34 m/s network) —
        the parent's Phase-1 super-source semantics, over the L corridor
        graph. Skipped (walk_matrix stays None) if the graph is missing:
        the corridor is otherwise fully usable, and the graph build is a
        separate background job (src/geo/build_walk_graph_l.py)."""
        if not os.path.exists(self._walk_graph):
            self._log(f"WARN: L walk graph not found at {self._walk_graph} — "
                      f"walk_matrix = None (run src/geo/build_walk_graph_l.py)")
            return
        import pyproj
        import networkx as nx
        import osmnx as ox
        self._log("walk matrix: loading L walk graph ...")
        t0 = time.time()
        G = ox.load_graphml(self._walk_graph)
        crs = str(G.graph.get("crs"))
        tr = pyproj.Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        raw = self._ap_points_raw()
        n_ap = len(L_WALK_APS)
        snapped = {}
        for ap in L_WALK_APS:
            lats = np.array([p[0] for p in raw[ap]])
            lons = np.array([p[1] for p in raw[ap]])
            xs, ys = tr.transform(lons, lats, radians=False)
            nodes, dists = ox.nearest_nodes(G, np.asarray(xs, float),
                                            np.asarray(ys, float), return_dist=True)
            snapped[ap] = [int(n) for n in nodes]
            self.ap_points[ap] = [(float(a), float(b)) for a, b in zip(lats, lons)]
            self._log(f"  {ap}: {len(nodes)} source point(s), "
                      f"max snap {dists.max():.0f} m")
        W = np.zeros((n_ap, n_ap))
        d_list = [None] * n_ap
        for i, a1 in enumerate(L_WALK_APS):
            d_list[i] = self._dijkstra_all(G, snapped[a1])

        def _fill():
            for i in range(n_ap):
                for j in range(n_ap):
                    W[i, j] = (0.0 if i == j else
                               min(d_list[i].get(n, np.inf)
                                   for n in snapped[L_WALK_APS[j]]) / 60.0)

        _fill()
        # --- island repair (session 36): some station entrances/centroids
        # snap onto TINY disconnected walk fragments in OSM (measured: 14st
        # -> 3-node island, lorimer -> 3/3/4/6-node islands, bdjunction ->
        # 3-node island — station-interior ways that OSM never tied to the
        # street grid). Their Dijkstra distances are inf against the real
        # network. Repair: for any AP whose snaps leave it unreachable from
        # >= 1 other AP, ADD the nearest main-network nodes within RESCUE_M
        # as extra zero-weight super-source nodes (the 8st super-source
        # semantics — cost = min over the AP's source snaps, so the added
        # street-grid nodes just become the honest "walk out of the station"
        # term). Logged per AP in the meta.
        RESCUE_M = 300.0
        try:
            und = G.to_undirected()
            giant = max(nx.connected_components(und), key=len)
        except Exception as e:  # keep the matrix even if repair fails
            self._log(f"WARN: island repair skipped ({type(e).__name__}: {e})")
            giant = None
        self._walk_snap_meta = {}
        if giant is not None:
            gi = np.array(sorted(giant), dtype=np.int64)
            Xg = np.asarray([float(G.nodes[int(n)]["x"]) for n in gi])
            Yg = np.asarray([float(G.nodes[int(n)]["y"]) for n in gi])
            gset = set(int(n) for n in gi)
            self._walk_snap_meta = self._rescue_islands(G, snapped, gset,
                                                        Xg, Yg, tr, RESCUE_M)
            rescued = [ap for ap, m in self._walk_snap_meta.items()
                       if m["rescued"]]
            for ap in rescued:
                m = self._walk_snap_meta[ap]
                self._log(f"  {ap}: +{m['n_added']} street node(s), farthest "
                          f"{m['added_max_dist_m']:.0f} m - island repair")
            # re-dijkstra ONLY the rescued rows (their source sets grew),
            # then re-fill the matrix from the d-lists (columns may have
            # grown too; re-filling 576 min()s is cheap, 24 dijkstras are not)
            for i, a1 in enumerate(L_WALK_APS):
                if a1 in rescued:
                    d_list[i] = self._dijkstra_all(G, snapped[a1])
            _fill()
        self.walk_matrix = W
        self._log(f"  walk matrix in {time.time() - t0:.0f}s\n" +
                  "\n".join("  " + "  ".join(f"{v:8.2f}" for v in row)
                             for row in W))

    def _rescue_islands(self, G, snapped, gset, Xg, Yg, tr, RESCUE_M):
        """Repair APs whose entrance/centroid snaps land on the disconnected
        OSM fragments the L walk graph carries (station-interior ways that
        OSM never tied to the street grid; measured for 14st / lorimer /
        bdjunction: 3-6-node islands). Rule: for any AP whose snap set is
        WHOLLY off the giant component, ADD the nearest giant nodes within
        RESCUE_M (up to 10, closest first) as extra super-source nodes — the
        super-source cost = min over all snaps, so the added street nodes
        become the honest 'walk out of the station' term and the AP becomes
        reachable. APs with >= 1 giant snap are untouched: the min already
        resolves through the giant (the island snaps are then dead weight).
        Mutates `snapped` in place; returns the per-AP dict for the meta
        (every AP gets an entry, rescued or not, so the meta is
        self-documenting). `tr` is used only if the island snap nodes lack
        x/y coordinates (they don't — the builder writes them)."""
        gi = np.fromiter(sorted(gset), dtype=np.int64)
        meta = {}
        for ap in L_WALK_APS:
            sn = [int(n) for n in snapped[ap]]
            on = [n for n in sn if n in gset]
            off = [n for n in sn if n not in gset]
            info = {"n_snaps": len(sn), "snaps_on_giant": len(on),
                    "snaps_off_giant": len(off), "rescued": False,
                    "n_added": 0, "added_max_dist_m": 0.0}
            if off and not on:
                ref = [(float(G.nodes[n]["x"]), float(G.nodes[n]["y"]))
                       for n in off if n in G.nodes]
                if ref:
                    ax = float(np.mean([r[0] for r in ref]))
                    ay = float(np.mean([r[1] for r in ref]))
                else:  # island nodes missing x/y -> fall back to AP lat/lon
                    lats = np.array([p[0] for p in self.ap_points[ap]])
                    lons = np.array([p[1] for p in self.ap_points[ap]])
                    xs, ys = tr.transform(lons, lats, radians=False)
                    ax, ay = float(np.mean(xs)), float(np.mean(ys))
                d = np.hypot(Xg - ax, Yg - ay)
                sel = np.where(d < RESCUE_M)[0]
                sel = sel[np.argsort(d[sel])][:10]
                if len(sel):
                    snapped[ap] = sn + [int(gi[k]) for k in sel]
                    info["rescued"] = True
                    info["n_added"] = int(len(sel))
                    info["added_max_dist_m"] = round(float(d[sel].max()), 1)
                else:
                    info["note"] = ("NO giant node within "
                                    f"{RESCUE_M:.0f} m — still unreachable")
            elif off:
                info["note"] = ("giant snap(s) already dominate the min; "
                                "island snaps are dead weight (harmless)")
            meta[ap] = info
        return meta

    # ----------------------------------------------------------------- anchors
    def _anchors(self) -> dict:
        """World-derived sanity anchors for the meta (L version of the
        parent's 8st block): per-key headway medians, per-node dwell
        medians (the Wolk 50 s test at 3 Av), segment running medians,
        and the full 8av<->canarsie run."""
        out = {}
        for dt in self.worlds:
            a = {}
            for rt in self.routes:
                if rt not in self.worlds[dt]:
                    continue
                for d in (0, 1):
                    km = self._keymat(dt, rt, d)
                    if km["n"] == 0:
                        continue
                    idx = np.arange(km["kmax"])
                    for node in L_ANCHOR_NODES:
                        pf = km["enc"] == self._enc(("N", node))
                        if not pf.any():
                            continue
                        pos = np.where(pf, idx[None, :], km["kmax"]).min(axis=1)
                        has = pf.any(axis=1)
                        vals = np.sort(km["arr"][has, pos[has].astype(int)])
                        vals = vals[np.isfinite(vals)]
                        gaps = np.diff(vals)
                        gaps = gaps[(gaps > 0) & (gaps < 180)]
                        entry = {"n_calls": int(len(vals))}
                        if len(gaps):
                            entry["hw_med"] = round(float(np.median(gaps)), 2)
                        # per-node dwell (kdep - karr at the node rows): the
                        # synthesis result for the node — the Wolk 50 s test
                        dw = km["dep"][has, pos[has].astype(int)] - \
                             km["arr"][has, pos[has].astype(int)]
                        dw = dw[np.isfinite(dw)]
                        if len(dw):
                            entry["dwell_med_s"] = round(float(np.median(dw)) * 60, 1)
                        a[f"{rt}|{node}|dir{d}|{dt}"] = entry
                    for (fa, fb) in L_SEGMENTS:
                        pf = km["enc"] == self._enc(("N", fa))
                        pt = km["enc"] == self._enc(("N", fb))
                        posf = np.where(pf, idx[None, :], km["kmax"]).min(axis=1).astype(float)
                        post = np.where(pt, idx[None, :], km["kmax"]).min(axis=1).astype(float)
                        posf[~pf.any(axis=1)] = np.nan
                        post[~pt.any(axis=1)] = np.nan
                        ok = np.isfinite(posf) & np.isfinite(post) & (posf < post)
                        if ok.any():
                            ii = np.where(ok)[0]
                            v = km["arr"][ii, post[ok].astype(int)] \
                                - km["dep"][ii, posf[ok].astype(int)]
                            v = v[np.isfinite(v)]
                            if len(v):
                                a[f"{rt}|{fa}->{fb}|dir{d}|{dt}"] = round(
                                    float(np.median(v)), 2)
            out[dt] = a
        return out

    def _write_meta(self):
        meta = {
            "built": time.strftime("%Y-%m-%d %H:%M:%S"),
            "version": "v1-l-mirror",
            "project": "8th Street — Act Two, Part One: the L mirror (Wolk "
                       "reproduction through the 8st machine)",
            "sources": {
                "sched_2026": ("data/raw/sched_2026_full_dedup.csv — the 8st "
                               "project's 2026 extract; ONLY the L rows are "
                               "used here (the 2025 BMT file is skipped: the "
                               "L appears only in the 2026 file). 2026 L = "
                               "8 Av <-> Canarsie, 24 stations (GTFS Oct-2026 "
                               "and planning file agree; stable since >= Jan "
                               "2026 — the mid-2026 re-plan left the L "
                               "untouched)."),
                "complex_scheme": ("see module docstring 'THE COMPLEX-ID "
                                   "TRAP': the OD dataset and the entrances "
                                   "dataset use different complex-id "
                                   "numbering that diverge at shared stations "
                                   "(OD 602 = 14 St-Union Sq super-complex; "
                                   "entrances 602 = 34 St-Herald Sq). The "
                                   "corridor's stop->complex map uses the "
                                   "OD-side ids for the 6 merged complexes "
                                   "via the entrances file (ids 618/601/602/"
                                   "629/630/621) + overrides for L03/L22."),
                "walk_graph": ("data/raw/osm/walk_network_l.graphml — built "
                               "from the local Geofabrik PBF by "
                               "src/geo/build_walk_graph_pbf.py's twin "
                               "src/geo/build_walk_graph_l.py (EPSG:32618, "
                               "1.34 m/s); None until built. The graph is "
                               "faithful to OSM, so it carries OSM's gaps: "
                               "1,056 connected components (giant = 227,416 "
                               "nodes, ~96%). Three APs (14st, lorimer, "
                               "bdjunction) snap onto tiny station-interior "
                               "islands and are repaired by _rescue_islands "
                               "(nearest giant nodes <= 300 m added as "
                               "super-source) — see walk_snap_meta."),
            },
            "rep_days": {k: v for k, v in REP_DAYS.items() if k == "2026"},
            "nodes": {k: sorted(v) for k, v in self.node_stops.items()},
            "node_order": L_NODE_ORDER,
            "node_complex": L_NODE_COMPLEX,
            "routes": self.routes,
            "trip_counts": {dt: {rt: int(len(t)) for rt, t in self.worlds[dt].items()}
                            for dt in self.worlds},
            "pattern_stats": {
                dt: {rt: {f"dir{int(r.dir)}:{r.pattern}": int(r.trips)
                          for r in t.itertuples(index=False)}
                     for rt, t in pr.items()}
                for dt, pr in self.pattern_stats.items()},
            "dwell_table_node": self._dwell_meta,
            "dwell_table_line": self._dwell_meta_line,
            "wolk_dwell_test": {
                "note": ("Wolk assumed a 50 s dwell at 3 Av (swept 20-90 s; "
                         "his case wins 39/40 cells). The hard test: the "
                         "planning file's own published dwell at L05. "
                         "'raw_node_median_s' = per-(L, 3av, dir) median of "
                         "dep-arr over rows with BOTH timestamps (the "
                         "pre-cap median stored from _planning_world); "
                         "'used' = the synthesis level actually applied "
                         "(stop-level [n>=30, cap 120 s] > node-level "
                         "[n>=30, cap 50 s] > line-level [n>=30, cap 50 s] "
                         "> Wolk 50 s)."),
                "3av": {
                    "raw_node_median_s": {
                        d: self._dwell_meta.get(f"L|3av|{d}") for d in (0, 1)},
                    "line_level": {
                        d: self._dwell_meta_line.get(f"L|{d}") for d in (0, 1)},
                },
            },
            "anchors": self._anchors(),
            "walk_matrix_min": ({a1: {a2: round(float(v), 2)
                                      for a2, v in zip(L_WALK_APS, row)}
                                 for a1, row in zip(L_WALK_APS, self.walk_matrix)}
                                if self.walk_matrix is not None else None),
            "walk_snap_meta": self._walk_snap_meta,
            "ap_points": {a: [list(p) for p in v] for a, v in self.ap_points.items()},
        }
        os.makedirs(os.path.dirname(META_OUT), exist_ok=True)
        with open(META_OUT, "w") as f:
            json.dump(meta, f, indent=2)
        self._log(f"wrote {META_OUT}")


# --------------------------------------------------------------------------- #
# CLI / smoke test                                                             #
# --------------------------------------------------------------------------- #
def main():
    import sys
    smoke = "--smoke" in sys.argv[1:]
    c = CorridorL(verbose=True)
    for dt in c.worlds:
        tot = {rt: len(t) for rt, t in c.worlds[dt].items()}
        print(f"\n{dt}: {sum(tot.values())} L trips  {tot}")
        if "L" in c.worlds[dt]:
            t = c.worlds[dt]["L"]
            for node in ("8av", "14st", "3av", "1av", "canarsie"):
                share = t["nodes"].map(lambda L: node in L).mean()
                print(f"  L share stopping {node:9s}: {share:.1%}")
            tab = c.pattern_stats.get(dt, {}).get("L")
            if tab is not None:
                for r in tab.itertuples(index=False):
                    print(f"  L dir={r.dir} pattern={r.pattern} n={r.trips}")
        if c.walk_matrix is not None:
            print("\nwalk matrix 3av row (min):")
            i = L_WALK_APS.index("3av")
            print("  " + "  ".join(f"{v:8.2f}" for v in c.walk_matrix[i]))
    for dt in c.worlds:
        a = c._anchors().get(dt, {})
        print(f"\nanchors {dt}:")
        for k, v in a.items():
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
