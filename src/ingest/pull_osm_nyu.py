#!/usr/bin/env python
"""
Phase 1 ingest — OSM walk network + campus features around the 4 access points.

What it pulls (OpenStreetMap via the public Overpass API, through osmnx 2.x):
  1. The walkable street network covering the 4 access points:
       8 St-NYU (R21) · W 4 St-Wash Sq (A32;D20) · 14 St-Union Sq complex (R20/635/L03/A31/D19)
       · 715 Broadway shuttle hub (geocoded).
     Primary: ONE union query. Fallback: 4 per-AP box queries, merged.
     (overpass-api.de is at capacity at times — 502s and empty 200s; hence
     retries + backoff + the osmnx response cache in data/raw/osm_cache.)
  2. Building footprints + POIs + NYU-named features over the campus + fringe.
  3. The MTA entrance coordinates for the 4 access points (from station_entrances.csv).

Outputs:
  data/processed/entrances_4ap.csv        entrance-level points per access point
  data/raw/osm/walk_network.graphml       merged walk network, projected (m), with
                                          length + speed_kph + travel_time (s)
  data/raw/osm/area_features.geojson      buildings + POIs + parks (campus + fringe)
  data/raw/osm/nyu_named.geojson          NYU-named buildings/ways in the area
  data/raw/osm/nyu_context.geojson        boundary streets + park (map context)

Run:  ./.venv/bin/python src/ingest/pull_osm_nyu.py [--only network|features]
Re-runs are cheap: finished pieces are skipped, Overpass responses are cached.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import warnings
from datetime import datetime

import geopandas as gpd
import pandas as pd
import requests
import osmnx as ox
from shapely.geometry import Point, box

warnings.filterwarnings("ignore")

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW_OSM = os.path.join(PROJECT, "data", "raw", "osm")
PROCESSED = os.path.join(PROJECT, "data", "processed")
CACHE = os.path.join(PROJECT, "data", "raw", "osm_cache")
ENTRANCES_CSV = os.path.join(PROJECT, "data", "raw", "station_entrances.csv")

os.makedirs(RAW_OSM, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

# --------------------------------------------------------------------------- config
# Planning-standard walking speed: 1.34 m/s = 4.824 km/h (NYC DOT / CPTDM
# pedestrian planning speed; the same order Wolk used with a 1 min walk ≈ 2 min
# ride penalty). Uniform across all walkable ways for v1 (documented in the report).
WALK_KPH = 4.824

# 715 Broadway (NYU shuttle hub) — geocoded 2026-10-18 via Nominatim with a
# Manhattan viewbox (q="715 Broadway", viewbox over Greenwich Village).
HUB715 = (40.7292151, -73.9937766)  # (lat, lon)

# The main-campus analysis area (hand-drawn, verified against OSM geometry in the
# analysis script): Washington St (S) to ~6 St (N), Greenwich St (W) to ~6th Ave (E).
CAMPUS_RECT = (40.72885, -73.99995, 40.73425, -73.99245)  # (s, w, n, e)

# The entrance CSV uses its OWN complex-id scheme (14 St = 607 there, vs 602 in the OD
# datasets) — so we key on GTFS stop ids instead (unambiguous, verified against the file).
AP_STOP_IDS = {
    "8st": {"R21"},
    "w4": {"A32; D20"},            # the entrance CSV joins the two IND platform ids
    "u14": {"R20", "635", "L03"},  # the 14 St-Union Sq complex (BMT + IND + L)
}
# The "alight at 14 St" source set for an N rider: the 14 St–Union Sq complex entrances —
# R20 (BMT Broadway, where the N physically stops) + 635 (the adjacent IND 1/2/3 structure,
# whose entrances sit next to the BMT ones). A strict BMT-only set ({"R20"}) would make the
# 14 St alight walk slightly shorter still, so the reported N-rider savings is conservative.
N_STOP_STOP_IDS = {"R20", "635"}
AP_LABELS = {
    "8st": "8 St-NYU (R21) — W+R stop; N+Q skip weekday day",
    "w4": "W 4 St-Wash Sq (A32;D20) — A C E B D F M",
    "u14": "14 St-Union Sq complex (R20/635/L03/A31/D19) — 4 5 6 1 2 3 A C E L N Q R W",
    "hub": "715 Broadway — NYU shuttle hub (not a subway station)",
}


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# --------------------------------------------------------------------------- helpers
def overpass_query(query: str, *, timeout: int = 180, max_attempts: int = 8,
                   what: str = "query") -> dict:
    """POST a raw Overpass query with backoff; return parsed JSON.

    overpass-api.de's known failure modes (seen 2026-10-18): immediate 502
    ("at capacity"), 200 with zero elements in a degraded state, and 30-60 s
    queue waits on success. All retried with exponential-ish backoff.
    """
    url = ox.settings.overpass_url.rstrip("/") + "/interpreter"
    ua = {"User-Agent": "8th-street-stop-research/0.1 (learning project)"}
    last = None
    for i in range(max_attempts):
        t0 = time.time()
        try:
            r = requests.post(url, data={"data": query}, headers=ua, timeout=timeout + 60)
            if r.status_code == 200:
                js = r.json()
                if js.get("elements"):
                    log(f"  {what}: OK ({len(js['elements'])} elements) in {time.time() - t0:.0f}s  (attempt {i + 1})")
                    return js
                last = f"200 but 0 elements (remark={js.get('remark', '')!r})"
                log(f"  {what}: {last} in {time.time() - t0:.0f}s — degraded state; retry {i + 1}")
            else:
                last = f"HTTP {r.status_code}"
                log(f"  {what}: {last} in {time.time() - t0:.0f}s; retry {i + 1}")
        except Exception as e:  # noqa: BLE001 — retry anything (timeouts, SSL, 5xx)
            last = f"{type(e).__name__}: {str(e)[:80]}"
            log(f"  {what}: {last} in {time.time() - t0:.0f}s; retry {i + 1}")
        time.sleep(min(20 * (2 ** min(i, 3)) + random.uniform(0, 15), 240))
    raise RuntimeError(f"Overpass {what} failed after {max_attempts} attempts (last: {last})")


def osm_gdf_from_elements(js: dict, crs: str = "EPSG:4326") -> gpd.GeoDataFrame:
    """Build a GeoDataFrame from raw Overpass elements (ways as lines/polygons)."""
    from shapely.geometry import LineString, Polygon
    rows = []
    for el in js["elements"]:
        tags = el.get("tags") or {}
        if el["type"] == "node":
            loc = (el.get("lon"), el.get("lat"))
            if loc[0] is None:  # 'out center' on ways without explicit nodes
                loc = (el.get("center", {}).get("lon"), el.get("center", {}).get("lat"))
            if loc[0] is None:
                continue
            rows.append({"id": el["id"], "osm_type": "node", **tags,
                         "geometry": Point(loc[0], loc[1])})
        elif el["type"] == "way":
            pts = el.get("geometry") or []
            if not pts:
                continue  # no 'out geom' — skip (all our queries request geom)
            if len(pts) >= 4 and (abs(pts[0][0] - pts[-1][0]) < 1e-9
                                  and abs(pts[0][1] - pts[-1][1]) < 1e-9):
                rows.append({"id": el["id"], "osm_type": "way", **tags,
                             "geometry": Polygon([(p[0], p[1]) for p in pts])})
            elif len(pts) >= 2:
                rows.append({"id": el["id"], "osm_type": "way", **tags,
                             "geometry": LineString([(p[0], p[1]) for p in pts])})
    if not rows:
        return gpd.GeoDataFrame(geometry=[])
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=crs)


def graphml_path() -> str:
    return os.path.join(RAW_OSM, "walk_network.graphml")


# --------------------------------------------------------------------------- entrances
def load_entrances() -> pd.DataFrame:
    """The 4 access points, entrance-level, from the MTA entrance dataset."""
    out = pd.read_csv(ENTRANCES_CSV)
    out = out[out["GTFS Stop ID"].str.strip().isin({i for s in AP_STOP_IDS.values() for i in s})]
    key = out["GTFS Stop ID"].str.strip().map({i: a for a, s in AP_STOP_IDS.items() for i in s})
    df = pd.DataFrame({
        "ap": key,
        "complex_id": out["Complex ID"].astype(str),
        "gtfs_stop_id": out["GTFS Stop ID"].str.strip(),
        "station": out["Constituent Station Name"],
        "daytime_routes": out["Daytime Routes"],
        "entrance_type": out["Entrance Type"],
        "lat": out["Entrance Latitude"].astype(float),
        "lon": out["Entrance Longitude"].astype(float),
    })
    df["is_n_stop_entrance"] = df["gtfs_stop_id"].str.strip().isin(N_STOP_STOP_IDS)  # BMT Broadway structure = where the N alights
    # the 715 Broadway shuttle hub (geocoded point)
    hub = pd.DataFrame([{"ap": "hub", "complex_id": "hub", "gtfs_stop_id": "715B",
                         "station": "715 Broadway (NYU shuttle hub)", "daytime_routes": "shuttle",
                         "entrance_type": "geocoded", "lat": HUB715[0], "lon": HUB715[1],
                         "is_n_stop_entrance": False}])
    df = pd.concat([df, hub], ignore_index=True)
    os.makedirs(PROCESSED, exist_ok=True)
    df.to_csv(os.path.join(PROCESSED, "entrances_4ap.csv"), index=False)
    log(f"entrances_4ap.csv written: {len(df)} rows — "
        + ", ".join(f"{a}:{(df.ap == a).sum()}" for a in ["8st", "w4", "u14", "hub"]))
    return df


def ap_points(df: pd.DataFrame) -> dict[str, list[tuple[float, float]]]:
    """Per-AP entrance (lon, lat) lists."""
    pts: dict[str, list[tuple[float, float]]] = {}
    for a, g in df.groupby("ap"):
        pts[a] = [(r.lon, r.lat) for r in g.itertuples()]
    return pts


def kbox(center_lon: float, center_lat: float, radius_m: float) -> tuple:
    """bbox tuple (s, w, n, e) for a radius-m circle around a point."""
    dlat = radius_m / 111_320.0
    dlon = radius_m / (111_320.0 * 0.7576)  # cos(40.73°) ≈ 0.7576
    return (center_lat - dlat, center_lon - dlon, center_lat + dlat, center_lon + dlon)


# --------------------------------------------------------------------------- network
def pull_network() -> None:
    """The merged walk network around the 4 access points.

    Primary path: one graph_from_bbox over the union of (AP ± 1.35 km).
    Fallback:    four per-AP boxes (1.35 km radius), merged by (u, v, key) dedup.
    osmnx keeps boundary-crossing edges whole (truncate_by_edge=False default),
    so the merge is seam-free: the same way appears in several boxes, is
    deduped by (u, v, key), and connectivity across box seams is intact.
    """
    ent = load_entrances()
    pts = ap_points(ent)

    def centroid(ap):
        arr = pts[ap]
        lon = sum(p[0] for p in arr) / len(arr)
        lat = sum(p[1] for p in arr) / len(arr)
        return lon, lat

    c8, c4, c14, ch = centroid("8st"), centroid("w4"), centroid("u14"), centroid("hub")
    R = 1_350.0  # m; > 15-min walk reach (1.2 km) + street-detour margin
    boxes = {ap: kbox(*c, R) for ap, c in [("8st", c8), ("w4", c4), ("u14", c14), ("hub", ch)]}
    allb = [b for b in boxes.values()]
    union = (min(b[0] for b in allb), min(b[1] for b in allb),
             max(b[2] for b in allb), max(b[3] for b in allb))

    def try_graph(bbox, label, attempts):
        for i in range(attempts):
            t0 = time.time()
            try:
                G = ox.graph_from_bbox(bbox=bbox, network_type="walk", simplify=True)
                log(f"  {label}: OK {G.number_of_nodes()} nodes / {G.number_of_edges()} edges "
                    f"in {time.time() - t0:.0f}s (attempt {i + 1})")
                return G
            except Exception as e:  # noqa: BLE001
                log(f"  {label}: {type(e).__name__} {str(e)[:90]} after {time.time() - t0:.0f}s; retry {i + 1}")
                time.sleep(min(30 * (2 ** min(i, 3)) + random.uniform(0, 20), 300))
        return None

    # ---- primary: union
    log(f"attempting UNION network query (bbox={tuple(round(v, 4) for v in union)}) ...")
    G = try_graph(union, "union", 5)
    mode = "union"
    if G is None:
        log("union failed 5x → falling back to 4 per-AP boxes")
        parts = []
        for ap in ["8st", "u14", "w4", "hub"]:
            log(f"box for {ap} (radius {R / 1000:.2f} km) ...")
            g = try_graph(boxes[ap], f"box:{ap}", 6)
            if g is None:
                # shrink the box: isochrone-15 tail gets clipped; building times
                # only matter up to campus reach, so 1.0 km radius still covers it.
                log(f"  {ap} failed → retrying with 1.0 km radius")
                g = try_graph(kbox(*centroid(ap), 1_000.0), f"box:{ap}(1.0km)", 4)
            if g is None:
                raise SystemExit(f"FATAL: could not download network box for {ap}")
            parts.append(g)
        G = merge_graphs(parts)
        mode = "4-box merge"

    # ---- prepare the merged graph: symmetrize, project, speed, travel time
    if not G.is_directed():
        pass
    else:
        # osmnx walk networks should be bidirectional; verify + patch missing reverses
        missing = 0
        for u, v in list(G.edges()):
            if (v, u) not in G.edges:
                d = G.edges[u, v]
                G.add_edge(v, u, **{k: v2 for k, v2 in d.items() if k not in ("u", "v")})
                missing += 1
        if missing:
            log(f"symmetrized {missing} one-way walk edges (should be ~0)")

    G = ox.project_graph(G)  # → local projected CRS (meters)
    if not any("length" in d for _, _, d in G.edges(data=True)):
        from osmnx.distance import add_edge_lengths
        G = add_edge_lengths(G)
    hw_types = {d.get("highway") for _, _, d in G.edges(data=True)}
    hw_types.discard(None)
    G = ox.add_edge_speeds(G, hwy_speeds={t: WALK_KPH for t in hw_types}, fallback=WALK_KPH)
    G = ox.add_edge_travel_times(G)

    import numpy as np
    speeds = [d.get("speed_kph") for _, _, d in G.edges(data=True) if d.get("speed_kph")]
    ttr = [d.get("travel_time") for _, _, d in G.edges(data=True) if d.get("travel_time") and d.get("length")]
    imph = [t / l for t, l in zip(ttr, [d["length"] for _, _, d in G.edges(data=True) if d.get("travel_time") and d.get("length")]) if l]
    log(f"merged [{mode}]: {G.number_of_nodes()} nodes / {G.number_of_edges()} edges; "
        f"crs={G.graph.get('crs')}; median speed_kph={np.median(speeds):.2f}; "
        f"median(m/s)={np.median(imph):.3f}; highway types={sorted(hw_types)}")

    ox.save_graphml(G, graphml_path())
    log(f"saved {graphml_path()} ({os.path.getsize(graphml_path()) / 1e6:.0f} MB)")

    meta = {
        "mode": mode,
        "crs": str(G.graph.get("crs")),
        "n_nodes": G.number_of_nodes(),
        "n_edges": G.number_of_edges(),
        "walk_speed_kph": WALK_KPH,
        "radius_m": R,
        "union_bbox": list(union),
        "boxes": {k: list(v) for k, v in boxes.items()},
        "pulled_at": datetime.now().isoformat(timespec="seconds"),
        "highway_types": sorted(hw_types),
    }
    with open(os.path.join(RAW_OSM, "walk_network.meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    log("network meta written")


def merge_graphs(graphs) -> "ox.MultiDiGraph":
    """Concatenate nodes/edges gdfs and rebuild one graph (dedup by osmid / u,v,key)."""
    ns, es = [], []
    for G in graphs:
        n, e = ox.graph_to_gdfs(G)
        ns.append(n)
        es.append(e)
    nodes = pd.concat(ns, ignore_index=True).drop_duplicates(subset="id")
    edges = pd.concat(es, ignore_index=True).drop_duplicates(subset=["u", "v", "key"])
    return ox.graph_from_gdfs(nodes, edges)


# --------------------------------------------------------------------------- features
def pull_features() -> None:
    """Buildings + POIs + NYU-named + context streets over the campus + fringe."""
    s, w, n, e = CAMPUS_RECT
    pad = 0.008  # ~500 m fringe
    ab = (s - pad, w - pad, n + pad, e + pad)
    s_, w_, n_, e_ = (f"{v:.5f}" for v in ab)
    area = f"({s_},{w_},{n_},{e_})"

    # 1) buildings
    q = f'[out:json][timeout:120];way["building"]{area};out geom;'
    js = overpass_query(q, what="buildings", max_attempts=6)
    g = osm_gdf_from_elements(js)
    g.to_file(os.path.join(RAW_OSM, "area_features_buildings.geojson"), driver="GeoJSON")
    log(f"buildings: {len(g)}")

    # 2) POIs / land context
    q = ('[out:json][timeout:120];('
         f'way["amenity"~"library|university|hospital|school|college|place_of_worship|cafe|restaurant|fast_food"]{area};'
         f'way["leisure"~"park|garden"]{area};'
         f'node["amenity"~"library|university|hospital|school|college|cafe|restaurant|fast_food"]{area};'
         ');out geom;')
    js = overpass_query(q, what="pois", max_attempts=6)
    g = osm_gdf_from_elements(js)
    g.to_file(os.path.join(RAW_OSM, "area_features_pois.geojson"), driver="GeoJSON")
    log(f"pois: {len(g)}")

    # 3) NYU-named features
    q = ('[out:json][timeout:120];('
         f'node["name"~"Bobst|Kimmel|Meyer|Wagner|Silver|Tisch|Low |New York University|NYU",i]{area};'
         f'way["name"~"Bobst|Kimmel|Meyer|Wagner|Silver|Tisch|Low |New York University|NYU",i]{area};'
         f'relation["name"~"Bobst|Kimmel|Meyer|Wagner|Silver|Tisch|Low |New York University|NYU",i]{area};'
         ');out geom center;'
    )
    js = overpass_query(q, what="nyu_named", max_attempts=6)
    g = osm_gdf_from_elements(js)
    g.to_file(os.path.join(RAW_OSM, "nyu_named.geojson"), driver="GeoJSON")
    log(f"nyu_named: {len(g)}" + (f" — {sorted(set(x for x in g.get('name', []) if x))[:12]}" if len(g) else ""))

    # 4) context streets + park (for the map + campus-boundary verification)
    q = ('[out:json][timeout:120];('
         f'way["name"~"Washington Square Park|Greenwich Street|University Place|Washington Street|6th Street|W 4th Street|Waverly Place|Broadway|6th Avenue|8th Street",i]{area};'
         ');out geom;'
    )
    js = overpass_query(q, what="context", max_attempts=6)
    g = osm_gdf_from_elements(js)
    g.to_file(os.path.join(RAW_OSM, "nyu_context.geojson"), driver="GeoJSON")
    log(f"context: {len(g)}")


# --------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["all", "network", "features"], default="all")
    args = ap.parse_args()

    ox.settings.use_cache = True
    ox.settings.cache_folder = CACHE
    ox.settings.overpass_url = "https://overpass-api.de/api"
    ox.settings.requests_timeout = 300
    ox.settings.log_console = False
    ox.settings.log_file = True
    ox.settings.log_filename = os.path.join(RAW_OSM, "osmnx_log.txt")
    ox.settings.log_level = 30

    ent_path = os.path.join(PROCESSED, "entrances_4ap.csv")
    if args.only in ("all", "network") and not os.path.exists(graphml_path()):
        log("=== NETWORK ===")
        pull_network()
    elif os.path.exists(graphml_path()):
        log("network graphml already present — skipping (delete it to re-pull)")
    else:
        log("entrances csv already present — skipping re-write")

    if args.only in ("all", "features"):
        log("=== FEATURES ===")
        pull_features()
    log("done.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        log(f"FATAL: {type(e).__name__}: {e}")
        raise
