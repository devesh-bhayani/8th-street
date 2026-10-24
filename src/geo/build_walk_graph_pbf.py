#!/usr/bin/env python
"""
Phase 1 ingest (PBF path) — walk network + campus features from the static
Geofabrik NY-state PBF, via our hand-rolled pbfparse reader (src/ingest).

WHY THIS FILE EXISTS
--------------------
Every live OSM API was degraded/down on 2026-10-18/19 (Overpass 406/502 with
empty 200s — see data/raw/osm/pull_log.txt; OSM /map 0-element responses; NYC
Open Data empty Tyler rows). The static Geofabrik extract
(new-york-261018.osm.pbf, 498 MB, MD5-verified against Geofabrik) is the data
source of record for Phase 1. This script is the PBF-side twin of
src/ingest/pull_osm_nyu.py (the Overpass path) and writes the SAME output
files, so src/geo/walkshed_nyu.py is agnostic to which path produced them:

    data/raw/osm/walk_network.graphml(.meta.json)
    data/raw/osm/area_features_buildings.geojson
    data/raw/osm/area_features_pois.geojson
    data/raw/osm/nyu_named.geojson
    data/raw/osm/nyu_context.geojson

DECISIONS & GEOMETRY CONTRACT (documented for the report)
---------------------------------------------------------
* Projection: UTM 18N (EPSG:32618) — the SAME CRS osmnx's own project_graph
  picks for this lat/lon (utils._determine_UTM_zone_epsg), so the PBF path and
  the (dead-but-retryable) Overpass path stay geometrically comparable.
  Plain Web-Mercator (EPSG:3857, the earlier handoff's pick) was ruled out:
  its distances are sec(40.73°) ≈ 1.32x true at this latitude. The UTM
  scale-factor error at our location is measured against pyproj geodesics at
  build time and recorded in the meta file.
* Walk network: physically undirected; written as BOTH directed arcs so that
  osmnx's load_graphml (a MultiDiGraph) is fully traversable. (The osmnx walk
  path does the same — puller log: ~0 one-way reverses patched.)
* Walkable = a Python mirror of the osmnx 2.1.1 `walk` Overpass filter
  (verified against .venv/.../osmnx/_overpass.py:101 on 2026-10-19):
      highway present; area!=yes; access!=private;
      highway not in {abandoned, bus_guideway, construction, cycleway, motor,
                      no, planned, platform, proposed, raceway, razed,
                      rest_area, services};
      foot!=no; service!=private;
      sidewalk(:both/:left/:right)!=separate
  (Overpass `!~` is an unanchored substring match — mirrored exactly.)
* speed 4.824 km/h uniform (NYC planning standard); travel_time = length/1.34.
* Study bbox = union of (4 AP centroids ± 1.35 km boxes) ∪ (campus rect +
  500 m pad), expanded 400 m for seam tolerance on boundary-crossing ways.
  A way is kept if ANY ref is inside; edges are built only for consecutive
  ref pairs where BOTH endpoints are inside, so a boundary way contributes
  its in-area span (the 400 m pad pushes clipped fragments outside all
  analysis reach — the 15-min isochrone extends 1.3 km from each AP).
* Feature files replicate pull_osm_nyu.py's Overpass queries (same tag sets)
  over the campus rect + 0.008° (~500 m) fringe. Overpass' `area` matcher
  uses the object's center; we use the mean of the way's kept refs (the
  difference is immaterial: the feature fringe sits ≥400 m inside the study
  bbox, so kept-refs ≈ all refs).
* Node ids are GLOBAL OSM ids (2026 files reach ~14.3e9 — never sanity-check
  them against pre-2025 priors); the pbfparse reader verified against the
  canonical schema in its module docstring.

Run:
    ./.venv/bin/python src/geo/build_walk_graph_pbf.py [--pbf PATH] [--out DIR]
The full NY build takes a few minutes; run in the background:
    nohup ./.venv/bin/python src/geo/build_walk_graph_pbf.py > build_pbf.log 2>&1 &
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import warnings
from datetime import datetime

import networkx as nx
import numpy as np
import pandas as pd
from pyproj import Geod, Transformer

warnings.filterwarnings("ignore")

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PROJECT, "src", "ingest"))
from pbfparse import PbfReader  # noqa: E402

RAW_OSM = os.path.join(PROJECT, "data", "raw", "osm")
PROCESSED = os.path.join(PROJECT, "data", "processed")

# --------------------------------------------------------------------------- constants
WALK_MPS = 1.34
WALK_KPH = WALK_MPS * 3.6          # 4.824 — NYC DOT / CPTDM planning standard
CRS = "EPSG:32618"                 # UTM 18N (osmnx's own choice for this lat/lon)

# the NYU main-campus analysis rect (s, w, n, e) — same as pull_osm_nyu.py
CAMPUS_RECT = (40.72885, -73.99995, 40.73425, -73.99245)
FEATURE_PAD_DEG = 0.008            # ~500 m fringe, same as the puller
SEAM_M = 400.0                     # study-bbox expansion for boundary ways
R_M = 1350.0                       # per-AP radius, same as the puller (15-min reach + margin)
MAX_STUDY_NODES = 12_000_000       # memory guard (arrays ~16 B/node + lists ≈ 1 GB)

DLAT = 1 / 111_320.0
DLON = 1 / (111_320.0 * 0.7576)    # cos(40.73°)

HW_EXCLUDE = ("abandoned", "bus_guideway", "construction", "cycleway", "motor",
              "no", "planned", "platform", "proposed", "raceway", "razed",
              "rest_area", "services")
NYU_NAME = re.compile(r"Bobst|Kimmel|Meyer|Wagner|Silver|Tisch|Low |New York University|NYU", re.I)
CTX_NAME = re.compile(
    r"Washington Square Park|Greenwich Street|University Place|Washington Street|"
    r"6th Street|W 4th Street|Waverly Place|Broadway|6th Avenue|8th Street", re.I)
POI_AMEN = re.compile(r"library|university|hospital|school|college|place_of_worship|cafe|restaurant|fast_food")
POI_LEIS = re.compile(r"park|garden")


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def is_walkable(tags: dict) -> bool:
    """Python mirror of the osmnx 2.1.1 `walk` Overpass filter (substring !~)."""
    hw = tags.get("highway")
    if hw is None:
        return False
    if "yes" in tags.get("area", ""):
        return False
    if "private" in tags.get("access", ""):
        return False
    if any(x in hw for x in HW_EXCLUDE):
        return False
    if "no" in tags.get("foot", ""):
        return False
    if "private" in tags.get("service", ""):
        return False
    for k in ("sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right"):
        if "separate" in tags.get(k, ""):
            return False
    return True


def in_box(lat: float, lon: float, box) -> bool:
    return box[0] <= lat <= box[2] and box[1] <= lon <= box[3]


# --------------------------------------------------------------------------- bboxes
def compute_bboxes(entr: pd.DataFrame, campus_rect, r_m, seam_m, feat_pad_deg):
    """(study_bbox, feature_bbox) as (s, w, n, e) degree tuples."""
    def kbox(lat, lon, r):
        return (lat - r * DLAT, lon - r * DLON, lat + r * DLAT, lon + r * DLON)

    boxes = []
    for _ap, g in entr.groupby("ap"):
        boxes.append(kbox(g["lat"].mean(), g["lon"].mean(), r_m))
    cs, cw, cn, ce = campus_rect
    boxes.append((cs - 500 * DLAT, cw - 500 * DLON, cn + 500 * DLAT, ce + 500 * DLON))
    feature = (cs - feat_pad_deg, cw - feat_pad_deg, cn + feat_pad_deg, ce + feat_pad_deg)
    # the study bbox must contain the FEATURE bbox as well (the 0.008° feature
    # fringe is wider than the 500 m union pad) — otherwise fringe features lose
    # their boundary coordinates and their geometry truncates.
    boxes.append(feature)
    s = min(b[0] for b in boxes); w = min(b[1] for b in boxes)
    n = max(b[2] for b in boxes); e = max(b[3] for b in boxes)
    study = (s - seam_m * DLAT, w - seam_m * DLON, n + seam_m * DLAT, e + seam_m * DLON)
    return study, feature


# --------------------------------------------------------------------------- geometry
def to_utm(transformer: Transformer, lats, lons):
    x, y = transformer.transform(np.asarray(lats, float), np.asarray(lons, float),
                                 radians=False)
    return np.asarray(x, float), np.asarray(y, float)


def utm_scale_check(entr: pd.DataFrame, transformer: Transformer) -> float:
    """Max |UTM-Euclidean / geodesic - 1| over the AP centroid pairs.

    Documents the projection error for the report (UTM 18N at 40.73N / -74°
    sits ≈ 1° east of the central meridian → small scale bias).
    """
    geod = Geod(ellps="WGS84")
    c = entr.groupby("ap")[["lat", "lon"]].mean()
    aps = list(c.index)
    worst = 0.0
    for i in range(len(aps)):
        for j in range(i + 1, len(aps)):
            a, b = c.loc[aps[i]], c.loc[aps[j]]
            g = geod.inv(a["lon"], a["lat"], b["lon"], b["lat"])[2]   # geodesic m
            xa, ya = to_utm(transformer, [a["lat"]], [a["lon"]])
            xb, yb = to_utm(transformer, [b["lat"]], [b["lon"]])
            u = float(np.hypot(xa[0] - xb[0], ya[0] - yb[0]))
            if g > 0:
                worst = max(worst, abs(u / g - 1.0))
    return worst


def write_geojson(path: str, feats: list) -> int:
    fc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
          "features": feats}
    with open(path, "w") as f:
        json.dump(fc, f)
    return len(feats)


def feature(geo: dict, props: dict) -> dict:
    return {"type": "Feature", "geometry": geo, "properties": props}


def way_geometry(pts: list) -> dict | None:
    """pts: [(lon, lat), ...] of a way's kept refs → GeoJSON polygon/line."""
    if not pts:
        return None
    if len(pts) >= 4 and pts[0] == pts[-1]:
        return {"type": "Polygon", "coordinates": [pts]}
    if len(pts) >= 2:
        return {"type": "LineString", "coordinates": pts}
    if len(pts) == 1:
        return {"type": "Point", "coordinates": pts[0]}
    return None


def stitch_rings(rings: list) -> list | None:
    """Join open/closed node-id rings into one ring by matching endpoints.

    rings: [list_of_node_ids, ...]; returns the concatenated node-id ring
    (None if it cannot be closed). Handles reversed segments.
    """
    open_ = [list(r) for r in rings if len(r) >= 2 and r[0] != r[-1]]
    closed = [list(r) for r in rings if len(r) >= 4 and r[0] == r[-1]]
    if not open_ and not closed:
        return None
    if len(closed) == 1 and not open_:
        return closed[0]
    cur = (closed[0] if closed else open_.pop(0))
    if len(open_) == 0:
        return cur if cur[0] == cur[-1] else None
    while open_:
        start, end = cur[0], cur[-1]
        for k, r in enumerate(open_):
            if r[0] == start and r[-1] == end:
                cur = list(reversed(r)) + cur[1:]
                open_.pop(k); break
            if r[-1] == start and r[0] == end:
                cur = r[1:] + cur
                open_.pop(k); break
            if r[0] == end:
                cur = cur + r[1:]
                open_.pop(k); break
            if r[-1] == start:
                cur = list(reversed(r[1:])) + cur
                open_.pop(k); break
        else:
            return None
    return cur if cur[0] == cur[-1] else None


# --------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description="Build the Phase-1 walk network + features from an OSM PBF")
    ap.add_argument("--pbf", default=os.path.join(RAW_OSM, "ny-261018.osm.pbf"))
    ap.add_argument("--out", default=RAW_OSM)
    ap.add_argument("--entrances", default=os.path.join(PROCESSED, "entrances_4ap.csv"))
    ap.add_argument("--campus-rect", default=None, help="s,w,n,e degrees (default: NYU campus rect)")
    ap.add_argument("--radius", type=float, default=R_M, help="per-AP box radius, meters")
    ap.add_argument("--seam", type=float, default=SEAM_M, help="study-bbox seam expansion, meters")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    t_start = time.time()
    log(f"pbf={args.pbf}  out={args.out}")
    if not os.path.exists(args.pbf):
        sys.exit(f"missing PBF file: {args.pbf}")

    entr = pd.read_csv(args.entrances)
    campus = tuple(float(v) for v in args.campus_rect.split(",")) if args.campus_rect else CAMPUS_RECT
    study, feature_box = compute_bboxes(entr, campus, args.radius, args.seam, FEATURE_PAD_DEG)
    log(f"study bbox   : {tuple(round(v, 5) for v in study)} "
        f"({(study[2] - study[0]) / DLAT / 1000:.2f} x {(study[3] - study[1]) / DLON / 1000:.2f} km)")
    log(f"feature bbox : {tuple(round(v, 5) for v in feature_box)}")

    transformer = Transformer.from_crs("EPSG:4326", CRS)
    worst = utm_scale_check(entr, transformer)
    log(f"projection {CRS}: max UTM-vs-geodesic scale deviation over AP pairs = {worst * 100:.2f}%")

    # =========================================================================
    # PHASE 1 — nodes in the study bbox (the file is type-ordered: nodes → ways
    # → relations, so everything collected here is available to the later phases)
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
                log(f"  !! study-node guard {MAX_STUDY_NODES:,} reached — continuing; "
                    f"memory will keep growing")
        if n_total % 10_000_000 == 0:
            log(f"  ...{n_total:,} nodes ({time.time() - t0:.0f}s), in-study {len(ids):,}")

    r = PbfReader(args.pbf)
    log(f"pbf header: {r.header['writingprogram']!r} req={r.header['required_features']} "
        f"opt={r.header['optional_features']}")
    r.walk(on_node=on_node)
    t_node = time.time() - t0
    log(f"nodes: {n_total:,} total → {len(ids):,} in study bbox ({t_node:.0f}s)")
    if not ids:
        sys.exit("no nodes in the study bbox — check --entrances / --campus-rect")

    id_arr = np.asarray(ids, dtype=np.int64)
    lat_arr = np.asarray(lats, dtype=float)
    lon_arr = np.asarray(lons, dtype=float)
    if not bool((np.diff(id_arr) > 0).all()):
        order = np.argsort(id_arr, kind="stable")
        id_arr, lat_arr, lon_arr = id_arr[order], lat_arr[order], lon_arr[order]
        log("  (study-node ids were not ascending; resorted)")
    del ids, lats, lons
    n_study = len(id_arr)

    def refs_index(refs: list[int]):
        """→ (idx, valid): for each ref, its position in the study arrays / found?"""
        ra = np.asarray(refs, dtype=np.int64)
        idx = np.clip(np.searchsorted(id_arr, ra), 0, n_study - 1)
        return idx, id_arr[idx] == ra

    # =========================================================================
    # PHASE 2 — ways (walk graph + way features) and relations (feature geometry)
    # =========================================================================
    log("=== PHASE 2: way/relation pass ===")
    G = nx.MultiDiGraph()
    n_ways = 0
    kept_anyref = 0
    kept_walk = 0
    n_edges_add = 0
    hw_hist: dict[str, int] = {}
    feat_bld: list[dict] = []
    feat_poi: list[dict] = []
    feat_nyu: list[dict] = []
    feat_ctx: list[dict] = []
    way_cache: dict[int, tuple] = {}   # osm way id → (kept refs, pts(lon,lat), tags)
    rels_kept: list[tuple] = []
    t0 = time.time()

    def centroid_in(pts: list, box) -> bool:
        if not pts:
            return False
        la = sum(p[1] for p in pts) / len(pts)
        lo = sum(p[0] for p in pts) / len(pts)
        return in_box(la, lo, box)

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
        ks = np.flatnonzero(valid)
        kept_refs = [refs[k] for k in ks]
        kept_pts = [(float(lon_arr[j]), float(lat_arr[j])) for j in idx[valid]]
        hw = tags.get("highway")
        hw_v = hw if hw is not None else ""   # defined pre-branch: the feature
        nm_v = tags.get("name") or ""         # branch below also needs hw_v (a
                                              # non-walkable named way hit NameError)
        if is_walkable(tags):
            kept_walk += 1
            hw_hist[hw] = hw_hist.get(hw, 0) + 1
            way_cache[wid] = (kept_refs, kept_pts, tags)
            # graph edges: consecutive kept pairs only (a boundary gap breaks the chain)
            x, y = to_utm(transformer, lat_arr[idx[valid]], lon_arr[idx[valid]])
            # j = kept position. ks[j] is its original ref index, so the
            # "consecutive in the way" test is ks[j+1] == ks[j]+1. (The earlier
            # draft computed j as a - ks[0], which silently drifts whenever an
            # out-of-bbox ref sits between two kept ones → wrong coords / OOB.)
            for j in range(len(ks) - 1):
                if ks[j + 1] != ks[j] + 1:        # boundary gap breaks the chain
                    continue
                d = float(np.hypot(x[j + 1] - x[j], y[j + 1] - y[j]))
                if d <= 0:
                    continue
                tt = d / WALK_MPS
                G.add_edge(kept_refs[j], kept_refs[j + 1], length=d, speed_kph=WALK_KPH,
                           travel_time=tt, osmid=int(wid), highway=hw_v, name=nm_v)
                G.add_edge(kept_refs[j + 1], kept_refs[j], length=d, speed_kph=WALK_KPH,
                           travel_time=tt, osmid=int(wid), highway=hw_v, name=nm_v)
                n_edges_add += 2
            return

        if not centroid_in(kept_pts, feature_box):
            return
        geo = way_geometry(kept_pts)
        if geo is None:
            return
        way_cache[wid] = (kept_refs, kept_pts, tags)
        base = {"id": int(wid), "osm_type": "way"}
        if "building" in tags:
            feat_bld.append(feature(geo, {**base, "name": tags.get("name"),
                                          "building": tags["building"]}))
        a, le = tags.get("amenity"), tags.get("leisure")
        if (a and POI_AMEN.search(a)) or (le and POI_LEIS.search(le)):
            feat_poi.append(feature(geo, {**base, "name": tags.get("name"),
                                          "amenity": a, "leisure": le}))
        nm = tags.get("name")
        if nm and NYU_NAME.search(nm):
            feat_nyu.append(feature(geo, {**base, "name": nm}))
        if nm and CTX_NAME.search(nm):
            feat_ctx.append(feature(geo, {**base, "name": nm, "highway": hw_v}))

    def on_rel(rid, memids, roles, types, tags):
        """Keep relations that the puller's feature queries would have matched:
        NYU-named (wherever in the study bbox) + multipolygons in the feature
        bbox (parks etc.). Member ways are resolved against the way cache later."""
        nm = tags.get("name")
        is_nyu = bool(nm and NYU_NAME.search(nm))
        is_mp = tags.get("type") == "multipolygon"
        if not is_nyu and not is_mp:
            return
        if not any(t == 0 for t in types):
            return
        ra = np.asarray(memids, dtype=np.int64)
        idx = np.clip(np.searchsorted(id_arr, ra), 0, n_study - 1)
        m = (id_arr[idx] == ra) & (np.asarray(types) == 0)
        if not m.any():
            return
        la = float(lat_arr[idx[m]].mean())
        lo = float(lon_arr[idx[m]].mean())
        box = study if is_nyu else feature_box
        if not in_box(la, lo, box):
            return
        rels_kept.append((rid, memids, roles, types, tags, nm))

    r.reset()
    r.walk(on_way=on_way, on_relation=on_rel)
    t_way = time.time() - t0
    log(f"ways: {n_ways:,} total → {kept_anyref:,} touching study bbox, "
        f"{kept_walk:,} walkable ({t_way:.0f}s); relations kept {len(rels_kept):,}")
    log(f"walkable highway mix: {dict(sorted(hw_hist.items(), key=lambda kv: -kv[1]))}")

    # =========================================================================
    # PHASE 3 — assemble: graph node attrs, graphml, meta, feature geojsons
    # =========================================================================
    log("=== PHASE 3: assembly ===")
    # -- graph node attributes (vectorized projection over all graph nodes) ----
    gids = np.asarray(sorted(G.nodes), dtype=np.int64)
    gidx = np.clip(np.searchsorted(id_arr, gids), 0, n_study - 1)
    gok = id_arr[gidx] == gids
    # every graph node was added from in-bbox kept refs, so all must resolve.
    # (If this ever fires, a construction change broke the invariant — fail loud.)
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

    # -- graph-level attrs + write ------------------------------------------------
    n_nodes = G.number_of_nodes()
    n_edges = G.number_of_edges()
    G.graph["crs"] = CRS
    G.graph["mode"] = "pbf"
    G.graph["source"] = os.path.basename(args.pbf)
    G.graph["walk_speed_kph"] = str(WALK_KPH)
    G.graph["study_bbox"] = json.dumps(list(study))
    G.graph["built_at"] = datetime.now().isoformat(timespec="seconds")
    # osmnx contract — mirror ox.save_graphml exactly (osmnx/io.py:114-123):
    # stringify EVERY node/edge attribute value before writing. The load side
    # (ox.load_graphml → _convert_*_attr_types) calls .startswith() on every
    # value, so natively-typed float/int attrs in the file crash it; with
    # strings, nx.read_graphml hands back strings and osmnx re-types the known
    # ones (x, y, osmid, length, speed_kph, travel_time) via its dtypes maps.
    # None → "" first (str(None) would serialize the literal text 'None').
    for _nd in G.nodes(data=True):
        for _k, _v in _nd[1].items():
            _nd[1][_k] = "" if _v is None else str(_v)
    for _ed in G.edges(data=True):
        for _k, _v in _ed[2].items():
            _ed[2][_k] = "" if _v is None else str(_v)
    gpath = os.path.join(args.out, "walk_network.graphml")
    nx.write_graphml(G, gpath)
    log(f"graphml → {gpath} ({os.path.getsize(gpath) / 1e6:.1f} MB)")

    # -- relations → nyu_named feature geometry -----------------------------------
    n_rel_geo = 0
    for rid, memids, roles, types, tags, nm in rels_kept:
        is_nyu = bool(nm and NYU_NAME.search(nm))
        if not is_nyu:
            continue   # multipolygons feed the pois file (park/hospital campuses etc.)
        polys = []
        lines = []
        pts_any = []
        for role, t, mid in zip(roles, types, memids):
            if t != 1 or mid not in way_cache:
                continue
            refs_k, pts, _tg = way_cache[mid]
            pts_any += pts
            if len(pts) >= 4 and pts[0] == pts[-1]:
                if role == "outer":
                    polys.append(("outer", refs_k))
                else:
                    polys.append(("inner", refs_k))
            elif len(pts) >= 2:
                lines.append(pts)
        geo = None
        outers = [r for k, r in polys if k == "outer"]
        inners = [r for k, r in polys if k == "inner"]
        if len(outers) == 1 and not inners and len(lines) == 0:
            r0 = outers[0]
            if r0[0] == r0[-1]:
                ia = np.asarray(r0, dtype=np.int64)
                ix = np.clip(np.searchsorted(id_arr, ia), 0, n_study - 1)
                if (id_arr[ix] == ia).all():
                    geo = {"type": "Polygon",
                           "coordinates": [[(float(lon_arr[jx]), float(lat_arr[jx]))
                                            for jx in ix]]}
            else:
                ia = np.asarray(r0, dtype=np.int64)
                ix = np.clip(np.searchsorted(id_arr, ia), 0, n_study - 1)
                if (id_arr[ix] == ia).all():
                    geo = {"type": "LineString",
                           "coordinates": [(float(lon_arr[jx]), float(lat_arr[jx])) for jx in ix]}
        elif outers:
            ring = stitch_rings(outers)
            if ring is not None:
                ia = np.asarray(ring, dtype=np.int64)
                ix = np.clip(np.searchsorted(id_arr, ia), 0, n_study - 1)
                holes = []
                for inner in inners:
                    ii = np.asarray(inner, dtype=np.int64)
                    iix = np.clip(np.searchsorted(id_arr, ii), 0, n_study - 1)
                    if (id_arr[iix] == ii).all() and inner[0] == inner[-1]:
                        holes.append([(float(lon_arr[jx]), float(lat_arr[jx])) for jx in iix])
                geo = {"type": "Polygon",
                       "coordinates": [[(float(lon_arr[jx]), float(lat_arr[jx])) for jx in ix]]
                       + holes}
        if geo is None and pts_any:
            geo = way_geometry(pts_any) or {"type": "Point", "coordinates": pts_any[0]}
        if geo is not None:
            feat_nyu.append(feature(geo, {"id": int(rid), "osm_type": "relation",
                                          "name": nm, "type": tags.get("type")}))
            n_rel_geo += 1
    log(f"nyu_named relation features with geometry: {n_rel_geo:,} of {len(rels_kept):,}")

    # -- multipolygons (parks etc.) → pois file ------------------------------------
    n_mp_geo = 0
    for rid, memids, roles, types, tags, nm in rels_kept:
        if tags.get("type") != "multipolygon":
            continue
        outers, inners, pts_any = [], [], []
        for role, t, mid in zip(roles, types, memids):
            if t != 1 or mid not in way_cache:
                continue
            refs_k, pts, _tg = way_cache[mid]
            pts_any += pts
            if len(pts) >= 4 and pts[0] == pts[-1]:
                (outers if role == "outer" else inners).append(refs_k)
        geo = None
        ring = stitch_rings(outers) if outers else None
        if ring is not None:
            ia = np.asarray(ring, dtype=np.int64)
            ix = np.clip(np.searchsorted(id_arr, ia), 0, n_study - 1)
            holes = []
            for inner in inners:
                ii = np.asarray(inner, dtype=np.int64)
                iix = np.clip(np.searchsorted(id_arr, ii), 0, n_study - 1)
                if (id_arr[iix] == ii).all() and inner[0] == inner[-1]:
                    holes.append([(float(lon_arr[jx]), float(lat_arr[jx])) for jx in iix])
            geo = {"type": "Polygon",
                   "coordinates": [[(float(lon_arr[jx]), float(lat_arr[jx])) for jx in ix]] + holes}
        elif pts_any:
            geo = way_geometry(pts_any) or {"type": "Point", "coordinates": pts_any[0]}
        if geo is not None:
            a, le = tags.get("amenity"), tags.get("leisure")
            if (a and POI_AMEN.search(a)) or (le and POI_LEIS.search(le)) or \
               tags.get("natural") in ("park", "wood", "grassland", "water") or \
               (nm and POI_LEIS.search(nm)):
                feat_poi.append(feature(geo, {"id": int(rid), "osm_type": "relation",
                                              "name": nm, "amenity": a, "leisure": le,
                                              "natural": tags.get("natural")}))
                n_mp_geo += 1
    log(f"multipolygon pois: {n_mp_geo:,}")

    # -- feature files ----------------------------------------------------------------
    nb = write_geojson(os.path.join(args.out, "area_features_buildings.geojson"), feat_bld)
    npo = write_geojson(os.path.join(args.out, "area_features_pois.geojson"), feat_poi)
    nnyu = write_geojson(os.path.join(args.out, "nyu_named.geojson"), feat_nyu)
    nctx = write_geojson(os.path.join(args.out, "nyu_context.geojson"), feat_ctx)
    log(f"features: buildings {nb:,} · pois {npo:,} · nyu_named {nnyu:,} · context {nctx:,}")

    # -- meta ---------------------------------------------------------------------------
    # (attrs are strings here — the osmnx stringify pass ran before the write
    # and this block reads after it; float() stays correct if the attrs were
    # ever natively typed again)
    lengths = np.array([float(d["length"]) for _, _, d in G.edges(data=True) if d.get("length")])
    tts = np.array([float(d["travel_time"]) for _, _, d in G.edges(data=True)
                    if d.get("length") and d.get("travel_time")])
    meta = {
        "mode": "pbf",
        "source": os.path.basename(args.pbf),
        "pbf_writingprogram": r.header.get("writingprogram"),
        "pbf_required_features": r.header.get("required_features"),
        "pbf_optional_features": r.header.get("optional_features"),
        "crs": CRS,
        "n_nodes": n_nodes,
        "n_edges": n_edges,
        "walk_speed_kph": WALK_KPH,
        "study_bbox": list(study),
        "feature_bbox": list(feature_box),
        "campus_rect": list(campus),
        "ap_radius_m": args.radius,
        "seam_m": args.seam,
        "nodes_total_in_file": n_total,
        "ways_total_in_file": n_ways,
        "nodes_in_study_bbox": n_study,
        "ways_touching_study_bbox": kept_anyref,
        "ways_walkable": kept_walk,
        "relations_kept": len(rels_kept),
        "highway_mix_walkable": hw_hist,
        "utm_scale_deviation_max": worst,
        "median_travel_time_per_m": float(np.median(tts / lengths)) if len(tts) else None,
        "features": {"buildings": nb, "pois": npo, "nyu_named": nnyu, "context": nctx},
        "durations_s": {"node_pass": round(t_node, 1), "way_pass": round(t_way, 1),
                        "total": round(time.time() - t_start, 1)},
        "built_at": datetime.now().isoformat(timespec="seconds"),
    }
    with open(os.path.join(args.out, "walk_network.meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    log("meta → walk_network.meta.json")

    # -- sanity: AP coverage + scale ------------------------------------------------------
    log("=== sanity ===")
    # (G.nodes(data=True) yields (node, datadict) tuples — unpack both;
    # attrs are strings post-stringify, float() works either way)
    X = np.asarray([float(dd["x"]) for _, dd in G.nodes(data=True)])
    Y = np.asarray([float(dd["y"]) for _, dd in G.nodes(data=True)])
    for apname, g in entr.groupby("ap"):
        ax_, ay_ = to_utm(transformer, g["lat"].mean(), g["lon"].mean())
        dmin = float(np.min(np.hypot(X - ax_, Y - ay_)))
        log(f"  AP {apname:4}: nearest graph node {dmin:6.0f} m")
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
