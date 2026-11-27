#!/usr/bin/env python
"""
L mirror — walk network over the 2026 L corridor (8 Av <-> Canarsie, 24
stations) from the local Geofabrik NY PBF.

The 3-phase build (pbfparse node pass -> walkable-way pass -> assembly) is
the same machinery as build_walk_graph_pbf.py (the 8st-area graph), sharing
its constants and filters via import (WALK_MPS, CRS, is_walkable, in_box,
to_utm — one source of truth). Differences:
  * study bbox = the union of the 24 L stations (every mapped entrance of
    the station's L stop from station_entrances.csv; the GTFS stop centroid
    where the entrances file has none — L03 / L22), each in a --radius box,
    + --seam (400 m) — i.e. the whole lower-Manhattan + Brooklyn corridor.
  * NO feature files (the 8st campus buildings/POI/NYU-named/context
    geojsons are irrelevant to the L walk matrix) and no relation pass.
  * outputs: walk_network_l.graphml + walk_network_l.meta.json in --out.
Convention is identical to the 8st graph: EPSG:32618 (UTM 18N),
1.34 m/s (4.824 kph) travel_time, osmnx-loadable graphml (all attributes
stringified — the osmnx load contract, see the 8st builder's comment).

Run:
    ./.venv/bin/python src/geo/build_walk_graph_l.py
The full-file scan takes a few minutes; run in the background:
    nohup ./.venv/bin/python src/geo/build_walk_graph_l.py \
        > logs/build_walk_graph_l.log 2>&1 &
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime

import networkx as nx
import numpy as np
import pandas as pd
from pyproj import Transformer

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PROJECT, "src", "ingest"))
sys.path.insert(0, os.path.join(PROJECT, "src"))
from pbfparse import PbfReader  # noqa: E402
from build_walk_graph_pbf import (  # noqa: E402
    WALK_MPS, WALK_KPH, CRS, DLAT, DLON, R_M, SEAM_M, MAX_STUDY_NODES,
    is_walkable, in_box, to_utm, log,
)
from simulation.corridor_l import L_NODE_STOPS, L_NODE_ORDER  # noqa: E402

RAW_OSM = os.path.join(PROJECT, "data", "raw", "osm")
ENTRANCES_ALL = os.path.join(PROJECT, "data", "raw", "station_entrances.csv")
GTFS_SUPP = os.path.join(PROJECT, "data", "raw", "gtfs_supplemented")


# --------------------------------------------------------------------------- #
# the 24 L stations as AP points (entrances of the L stop; GTFS centroid fallback)
# --------------------------------------------------------------------------- #
def load_l_aps() -> pd.DataFrame:
    """(ap, lat, lon) rows: every mapped entrance of each node's L stop.
    The entrances file's merged complexes (618/601/629/630/621) carry
    other lines' entrances too — selecting rows by the L stop id keeps
    only the L entrances. L03 / L22 have no entrance rows (verified) ->
    the GTFS stop centroid (a single point, documented coarseness)."""
    def split(v):
        return [t.strip() for t in str(v).split(";") if t.strip()]

    en = pd.read_csv(ENTRANCES_ALL, dtype=str)
    st = pd.read_csv(os.path.join(GTFS_SUPP, "stops.txt"), dtype=str)
    rows = []
    for ap in L_NODE_ORDER:
        for s in sorted(L_NODE_STOPS[ap]):
            m = en["GTFS Stop ID"].map(lambda v: s in split(v))
            sub = en[m]
            la = pd.to_numeric(sub["Entrance Latitude"], errors="coerce")
            lo = pd.to_numeric(sub["Entrance Longitude"], errors="coerce")
            ok = la.notna() & lo.notna()
            for a, b in zip(la[ok], lo[ok]):
                rows.append((ap, float(a), float(b)))
            if ok.sum() == 0:
                r = st[st["stop_id"] == s]
                if len(r):
                    rows.append((ap, float(r["stop_lat"].iloc[0]),
                                 float(r["stop_lon"].iloc[0])))
                    log(f"  {ap}: no entrance rows — GTFS centroid fallback "
                        f"({s})")
    df = pd.DataFrame(rows, columns=["ap", "lat", "lon"])
    if len(df) == 0:
        sys.exit("no AP points — check station_entrances.csv / stops.txt")
    return df


def compute_study_bbox(entr: pd.DataFrame, r_m: float, seam_m: float):
    """(s, w, n, e) degrees: union of per-AP radius boxes + seam (the 8st
    builder's convention; no feature box needed here)."""
    s = w = n = e = None
    for _ap, g in entr.groupby("ap"):
        c_lat, c_lon = g["lat"].mean(), g["lon"].mean()
        bs = c_lat - r_m * DLAT; bw = c_lon - r_m * DLON
        bn = c_lat + r_m * DLAT; be = c_lon + r_m * DLON
        s = bs if s is None else min(s, bs)
        w = bw if w is None else min(w, bw)
        n = bn if n is None else max(n, bn)
        e = be if e is None else max(e, be)
    return (s - seam_m * DLAT, w - seam_m * DLON,
            n + seam_m * DLAT, e + seam_m * DLON)


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description="Build the L-corridor walk network from the OSM PBF")
    ap.add_argument("--pbf", default=os.path.join(RAW_OSM, "ny-261018.osm.pbf"))
    ap.add_argument("--out", default=RAW_OSM)
    ap.add_argument("--radius", type=float, default=R_M, help="per-AP box radius, meters (default 1350)")
    ap.add_argument("--seam", type=float, default=SEAM_M, help="study-bbox seam expansion, meters (default 400)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    if not os.path.exists(args.pbf):
        sys.exit(f"missing PBF file: {args.pbf}")

    t_start = time.time()
    log(f"pbf={args.pbf}  out={args.out}")
    log("loading L AP points ...")
    entr = load_l_aps()
    log(f"APs: {entr.groupby('ap').size().to_dict()}")
    study = compute_study_bbox(entr, args.radius, args.seam)
    log(f"study bbox   : {tuple(round(v, 5) for v in study)} "
        f"({(study[2] - study[0]) / DLAT / 1000:.2f} x {(study[3] - study[1]) / DLON / 1000:.2f} km)")

    transformer = Transformer.from_crs("EPSG:4326", CRS)

    # =========================================================================
    # PHASE 1 — nodes in the study bbox
    # =========================================================================
    log("=== PHASE 1: node pass (study-bbox filter) ===")
    ids: list[int] = []
    lats: list[float] = []
    lons: list[float] = []
    n_total = 0
    guard_warned = False
    t0 = time.time()

    def on_node(i, lat, lon, tags):
        nonlocal n_total, guard_warned
        n_total += 1
        if lat is None or lon is None:
            return
        if in_box(lat, lon, study):
            ids.append(i)
            lats.append(lat)
            lons.append(lon)
            if len(ids) >= MAX_STUDY_NODES and not guard_warned:
                guard_warned = True
                log(f"  !! study-node guard {MAX_STUDY_NODES:,} reached — "
                    f"continuing; memory will keep growing")
        if n_total % 10_000_000 == 0:
            log(f"  ...{n_total:,} nodes ({time.time() - t0:.0f}s), "
                f"in-study {len(ids):,}")

    r = PbfReader(args.pbf)
    log(f"pbf header: {r.header['writingprogram']!r} "
        f"req={r.header['required_features']} opt={r.header['optional_features']}")
    r.walk(on_node=on_node)
    t_node = time.time() - t0
    log(f"nodes: {n_total:,} total -> {len(ids):,} in study bbox ({t_node:.0f}s)")
    if not ids:
        sys.exit("no nodes in the study bbox — check AP points")

    id_arr = np.asarray(ids, dtype=np.int64)
    lat_arr = np.asarray(lats, dtype=float)
    lon_arr = np.asarray(lons, dtype=float)
    if not bool((np.diff(id_arr) > 0).all()):
        order = np.argsort(id_arr, kind="stable")
        id_arr, lat_arr, lon_arr = id_arr[order], lat_arr[order], lon_arr[order]
        log("  (study-node ids were not ascending; resorted)")
    del ids, lats, lons
    n_study = len(id_arr)

    def refs_index(refs):
        ra = np.asarray(refs, dtype=np.int64)
        idx = np.clip(np.searchsorted(id_arr, ra), 0, n_study - 1)
        return idx, id_arr[idx] == ra

    # =========================================================================
    # PHASE 2 — walkable ways -> graph edges
    # =========================================================================
    log("=== PHASE 2: way pass (walkable only) ===")
    G = nx.MultiDiGraph()
    n_ways = 0
    kept_anyref = 0
    kept_walk = 0
    n_edges_add = 0
    hw_hist: dict[str, int] = {}
    t0 = time.time()

    def on_way(wid, refs, tags):
        nonlocal n_ways, kept_anyref, kept_walk, n_edges_add
        n_ways += 1
        if n_ways % 1_000_000 == 0:
            log(f"  ...{n_ways:,} ways ({time.time() - t0:.0f}s) "
                f"kept {kept_anyref:,} / walk {kept_walk:,} / edges {n_edges_add:,}")
        if len(refs) < 2:
            return
        idx, valid = refs_index(refs)
        if not valid.any():
            return
        kept_anyref += 1
        if not is_walkable(tags):
            return
        kept_walk += 1
        hw = tags.get("highway")
        hw_hist[hw] = hw_hist.get(hw, 0) + 1
        hw_v = hw if hw is not None else ""
        nm_v = tags.get("name") or ""
        ks = np.flatnonzero(valid)
        x, y = to_utm(transformer, lat_arr[idx[valid]], lon_arr[idx[valid]])
        for j in range(len(ks) - 1):
            if ks[j + 1] != ks[j] + 1:   # boundary gap breaks the chain
                continue
            d = float(np.hypot(x[j + 1] - x[j], y[j + 1] - y[j]))
            if d <= 0:
                continue
            tt = d / WALK_MPS
            a, b = refs[ks[j]], refs[ks[j + 1]]
            G.add_edge(a, b, length=d, speed_kph=WALK_KPH, travel_time=tt,
                       osmid=int(wid), highway=hw_v, name=nm_v)
            G.add_edge(b, a, length=d, speed_kph=WALK_KPH, travel_time=tt,
                       osmid=int(wid), highway=hw_v, name=nm_v)
            n_edges_add += 2

    r.reset()
    r.walk(on_way=on_way)
    t_way = time.time() - t0
    log(f"ways: {n_ways:,} total -> {kept_anyref:,} touching study bbox, "
        f"{kept_walk:,} walkable ({t_way:.0f}s)")
    log(f"walkable highway mix: {dict(sorted(hw_hist.items(), key=lambda kv: -kv[1]))}")

    # =========================================================================
    # PHASE 3 — assembly: node attrs, graphml, meta, sanity
    # =========================================================================
    log("=== PHASE 3: assembly ===")
    gids = np.asarray(sorted(G.nodes), dtype=np.int64)
    gidx = np.clip(np.searchsorted(id_arr, gids), 0, n_study - 1)
    gok = id_arr[gidx] == gids
    assert bool(gok.all()), \
        f"{int((~gok).sum())}/{len(gids)} graph nodes not found in study array"
    gx, gy = to_utm(transformer, lat_arr[gidx[gok]], lon_arr[gidx[gok]])
    for k in np.flatnonzero(gok):
        d = G.nodes[int(gids[k])]
        d["x"] = float(gx[k])
        d["y"] = float(gy[k])
        d["osmid"] = int(gids[k])
        d["lat"] = float(lat_arr[gidx[k]])
        d["lon"] = float(lon_arr[gidx[k]])
    log(f"graph: {G.number_of_nodes():,} nodes / {G.number_of_edges():,} edges")

    n_nodes = G.number_of_nodes()
    n_edges = G.number_of_edges()
    G.graph["crs"] = CRS
    G.graph["mode"] = "pbf"
    G.graph["source"] = os.path.basename(args.pbf)
    G.graph["walk_speed_kph"] = str(WALK_KPH)
    G.graph["study_bbox"] = json.dumps(list(study))
    G.graph["purpose"] = "L mirror (8th Street Act Two) corridor walk graph"
    G.graph["built_at"] = datetime.now().isoformat(timespec="seconds")
    # osmnx load contract — stringify every node/edge attribute value
    # (see the 8st builder's comment).
    for _nd in G.nodes(data=True):
        for _k, _v in _nd[1].items():
            _nd[1][_k] = "" if _v is None else str(_v)
    for _ed in G.edges(data=True):
        for _k, _v in _ed[2].items():
            _ed[2][_k] = "" if _v is None else str(_v)
    gpath = os.path.join(args.out, "walk_network_l.graphml")
    nx.write_graphml(G, gpath)
    log(f"graphml -> {gpath} ({os.path.getsize(gpath) / 1e6:.1f} MB)")

    lengths = np.array([float(d["length"]) for _, _, d in G.edges(data=True)
                        if d.get("length")])
    tts = np.array([float(d["travel_time"]) for _, _, d in G.edges(data=True)
                    if d.get("length") and d.get("travel_time")])
    meta = {
        "mode": "pbf",
        "source": os.path.basename(args.pbf),
        "pbf_writingprogram": r.header.get("writingprogram"),
        "crs": CRS,
        "n_nodes": n_nodes,
        "n_edges": n_edges,
        "walk_speed_kph": WALK_KPH,
        "study_bbox": list(study),
        "ap_radius_m": args.radius,
        "seam_m": args.seam,
        "nodes_total_in_file": n_total,
        "ways_total_in_file": n_ways,
        "nodes_in_study_bbox": n_study,
        "ways_touching_study_bbox": kept_anyref,
        "ways_walkable": kept_walk,
        "highway_mix_walkable": hw_hist,
        "median_travel_time_per_m": float(np.median(tts / lengths)) if len(tts) else None,
        "ap_counts": entr.groupby("ap").size().to_dict(),
        "durations_s": {"node_pass": round(t_node, 1), "way_pass": round(t_way, 1),
                        "total": round(time.time() - t_start, 1)},
        "built_at": datetime.now().isoformat(timespec="seconds"),
    }
    with open(os.path.join(args.out, "walk_network_l.meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    log("meta -> walk_network_l.meta.json")

    log("=== sanity: AP snap coverage ===")
    X = np.asarray([float(dd["x"]) for _, dd in G.nodes(data=True)])
    Y = np.asarray([float(dd["y"]) for _, dd in G.nodes(data=True)])
    for apname, g in entr.groupby("ap"):
        ax_, ay_ = to_utm(transformer, g["lat"].mean(), g["lon"].mean())
        dmin = float(np.min(np.hypot(X - ax_, Y - ay_)))
        log(f"  AP {apname:9s}: nearest graph node {dmin:6.0f} m")
    log(f"median travel_time/length = {meta['median_travel_time_per_m']:.4f} s/m "
        f"(expect {1 / WALK_MPS:.4f} at {WALK_MPS} m/s)")
    log(f"DONE in {time.time() - t_start:.0f}s")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        log(f"FATAL: {type(e).__name__}: {e}")
        raise
