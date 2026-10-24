#!/usr/bin/env python
"""
Phase 1 analysis — walksheds & the access gap at 8 St–NYU.

Answers (the geospatial half of the Wolk-inverse):
  * For every point on/around the NYU Washington-Square campus, how long is the
    walk to each of the 4 access points: 8 St–NYU · W 4 St · 14 St–Union Sq ·
    715 Broadway shuttle hub?
  * Who is the 8 St–NYU station *actually close to*, and who would an N stop
    save walking time for? (Wolk-style 5/10/15-min walkshed comparisons.)

Inputs (produced by src/ingest/pull_osm_nyu.py):
  data/raw/osm/walk_network.graphml(+meta)   walk network, projected, travel_time
  data/processed/entrances_4ap.csv           entrance-level points for the 4 APs
  data/raw/osm/area_features_*.geojson       buildings / POIs / NYU-named / streets

Outputs:
  data/processed/walkshed_buildings.csv      per building: 4 walk times, gap class, deltas
  data/processed/walkshed_grid.csv           50 m grid surface, same metrics
  data/processed/walkshed_isochrones.geojson 5/10/15-min isochrone polygons per AP
  data/processed/walkshed_report.txt         the full written report
  viz/maps/walkshed_isochrone_map.png        Fig 1 — isochrones + campus + buildings
  viz/maps/walkshed_gap_map.png              Fig 2 — walk-time saved for an N rider

Method & assumptions (documented in the report):
  * walk speed = 1.34 m/s (4.824 km/h, NYC planning standard), uniform;
  * building = centroid; a point's walk time = Dijkstra on the OSM walk network
    from the nearest street node (snap distance recorded as QA);
  * isochrones = union of 50 m grid cells with walk time <= cutoff (street-faithful,
    slightly blocky — we implement our own because osmnx 2.x removed `isochrone`);
  * "14 St" = the complex entrances in the MTA file (R20 BMT + 635 IND; the L has no
    entrances listed there); "N alight at 14 St" uses that whole set — the adjacent
    IND entrances make the alight walk slightly shorter than strict BMT-only, so the
    N-rider savings is, if anything, an under-estimate;
  * the 715 Broadway hub is a walk target only (shuttle wait/ride = intervention E,
    measured separately in the shuttle side-quest).

Run: ./.venv/bin/python src/geo/walkshed_nyu.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import warnings
from datetime import datetime

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import shapely
from matplotlib import patches as mpatches
from matplotlib.collections import PatchCollection
from shapely.geometry import Point, Polygon, box as shapely_box

warnings.filterwarnings("ignore")

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW_OSM = os.path.join(PROJECT, "data", "raw", "osm")
PROCESSED = os.path.join(PROJECT, "data", "processed")
VIZ = os.path.join(PROJECT, "viz", "maps")
os.makedirs(VIZ, exist_ok=True)

WALK_MPS = 1.34                 # planning standard (4.824 km/h)
GRID_M = 50.0                   # analysis grid spacing
ISO_MINUTES = (5, 10, 15)       # isochrone cutoffs
CUTOFF_S = {m: m * 60 for m in ISO_MINUTES}
AP_ORDER = ["8st", "u14", "w4", "hub"]
AP_DISPLAY = {"8st": "8 St–NYU", "u14": "14 St–Union Sq", "w4": "W 4 St", "hub": "715 Broadway (shuttle hub)"}
AP_COLORS = {"8st": "#d62728", "u14": "#2ca02c", "w4": "#1f77b4", "hub": "#9467bd"}

# fallback campus rect (s, w, n, e) if OSM-derived boundary fails
CAMPUS_RECT_4326 = (40.72885, -73.99995, 40.73425, -73.99245)

# verified Nominatim geocodes (2026-10-18) for the two anchor buildings
NAMED_FALLBACK = {
    "Bobst Library": (40.7294287, -73.9972178),
    "Kimmel Center": (40.7297941, -73.9978718),
}


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# --------------------------------------------------------------------------- loading
def load_inputs():
    """Load graph, entrances, features; return a context dict."""
    ctx = {}
    gpath = os.path.join(RAW_OSM, "walk_network.graphml")
    if not os.path.exists(gpath):
        sys.exit(f"missing {gpath} — run src/ingest/pull_osm_nyu.py first")
    G = ox.load_graphml(gpath)
    ctx["crs"] = str(G.graph.get("crs"))
    ctx["G"] = G
    log(f"graph: {G.number_of_nodes()} nodes / {G.number_of_edges()} edges, crs={ctx['crs']}")

    # travel_time sanity: recompute if the attribute is missing or mis-scaled
    tt = [d.get("travel_time") for _, _, d in G.edges(data=True) if d.get("travel_time") and d.get("length")]
    ln = [d["length"] for _, _, d in G.edges(data=True) if d.get("travel_time") and d.get("length")]
    ok = tt and np.median(np.array(tt) / np.array(ln)) > 0.5  # ≈ 1/1.34 s/m
    if not ok:
        log("travel_time attribute missing/mis-scaled — recomputing from length at 1.34 m/s")
        for u, v, d in G.edges(data=True):
            if d.get("length"):
                d["travel_time"] = d["length"] / WALK_MPS
    med = np.median(np.array(tt) / np.array(ln)) if tt else float("nan")
    ctx["walk_mps_eff"] = float(1.0 / med) if med and np.isfinite(med) else WALK_MPS
    log(f"effective walk speed on graph: {ctx['walk_mps_eff']:.3f} m/s")

    ent = pd.read_csv(os.path.join(PROCESSED, "entrances_4ap.csv"))
    ctx["entrances"] = ent

    def load_gdf(name, required=True):
        p = os.path.join(RAW_OSM, name)
        if os.path.exists(p):
            g = gpd.read_file(p)
            return g.to_crs("EPSG:4326")
        if required:
            sys.exit(f"missing {p} — run the puller")
        return None

    ctx["buildings"] = load_gdf("area_features_buildings.geojson", required=False)
    ctx["pois"] = load_gdf("area_features_pois.geojson", required=False)
    ctx["nyu_named"] = load_gdf("nyu_named.geojson", required=False)
    ctx["context"] = load_gdf("nyu_context.geojson", required=False)
    n = len(ctx["buildings"]) if ctx["buildings"] is not None else 0
    log(f"buildings: {n}; pois: {0 if ctx['pois'] is None else len(ctx['pois'])}; "
        f"nyu_named: {0 if ctx['nyu_named'] is None else len(ctx['nyu_named'])}; "
        f"context: {0 if ctx['context'] is None else len(ctx['context'])}")
    return ctx


def campus_polygon(ctx) -> gpd.GeoDataFrame:
    """The main-campus area.

    Data-driven when possible: hull of (Washington Square Park + NYU-named
    buildings/ways + a few verified anchor points), clipped to the campus rect
    neighborhood. Falls back to the hand-drawn rect.
    """
    parts = []
    # guard the column: an EMPTY feature file has no columns at all, and
    # gdf.get("name", "") would then hand back the bare string default
    # ("".str → AttributeError) instead of a Series.
    if ctx.get("context") is not None and "name" in ctx["context"].columns:
        nm = ctx["context"]["name"].fillna("")
        park = ctx["context"][nm.str.contains("Washington Square Park", na=False)]
        parts += [g for g in park.geometry]
    if ctx.get("nyu_named") is not None and len(ctx["nyu_named"]):
        parts += [g for g in ctx["nyu_named"].geometry if g is not None and not g.is_empty]
    for lat, lon in NAMED_FALLBACK.values():
        parts.append(Point(lon, lat))
    s, w, n, e = CAMPUS_RECT_4326
    rect = Polygon([(w, s), (e, s), (e, n), (w, n)])
    if len(parts) >= 3:
        hull = shapely.unary_union(parts).convex_hull
        poly = hull.intersection(rect.buffer(0.0006))  # let the park bulge slightly past the rect
        if poly.is_empty or poly.area < rect.area * 0.3:
            poly = rect
        src = "OSM park + NYU-named features (hull)"
    else:
        poly = rect
        src = "hand-drawn rect (fallback)"
    g = gpd.GeoDataFrame(geometry=[poly], crs="EPSG:4326")
    g.attrs["source"] = src
    km2 = poly.area * 111.32 * 111.32 * 0.7576  # deg² → km² (cos 40.73° ≈ 0.7576)
    log(f"campus polygon: {src}, area ≈ {km2:.2f} km²")
    return g.to_crs(ctx["crs"])


# --------------------------------------------------------------------------- snapping + routing
def snap_projected(G, XY):
    """XY: (n,2) array of projected (x, y). Returns (node_ids, snap_dist_m)."""
    X = XY[:, 0].ravel()
    Y = XY[:, 1].ravel()
    nodes, dists = ox.nearest_nodes(G, X, Y, return_dist=True)
    return np.asarray(nodes), np.asarray(dists)


def ap_sources(ent: pd.DataFrame, G, ap: str, only_n_stop: bool = False):
    """Snap one AP's entrances to nodes (in projected space). Returns list of node ids."""
    sub = ent[ent["ap"] == ap]
    if only_n_stop:
        sub = sub[sub["is_n_stop_entrance"]]
    if sub.empty:
        return []
    c = gpd.GeoDataFrame(geometry=gpd.points_from_xy(sub["lon"], sub["lat"]), crs="EPSG:4326")
    c = c.to_crs(ctx_crs())
    nodes, _ = ox.nearest_nodes(G, c.geometry.x.values, c.geometry.y.values, return_dist=True)
    return list(nodes)


_CTX = {"crs": None}


def ctx_crs():
    return _CTX["crs"]


def dijkstra_from_nodes(G, source_nodes, weight="travel_time"):
    """All-node distances from a set of sources via a zero-weight super source."""
    Ga = G.copy()
    sup = -(10**9)
    Ga.add_node(sup)
    for s in source_nodes:
        if s in Ga:
            Ga.add_edge(sup, s, weight=0.0, **{"travel_time": 0.0})
            Ga.add_edge(s, sup, weight=0.0, **{"travel_time": 0.0})
    d = nx.single_source_dijkstra_path_length(Ga, sup, weight=weight)
    d.pop(sup, None)
    return d


# --------------------------------------------------------------------------- targets
def build_targets(ctx, campus: gpd.GeoDataFrame):
    """Grid + building target points (projected). Returns (grid_XY, bld_XY, meta)."""
    # grid extent: campus + 1.3 km ring around every AP (full 15-min isochrone
    # reach). NB: campus is a GeoDataFrame, whose .buffer/.union are ROW-level
    # (DataFrame.union, per-row bounds) — operate on plain shapely geometries
    # so `ring` stays a single geometry with float .bounds.
    ring = campus.geometry.iloc[0].buffer(1300)
    for (lat, lon) in ctx["entrances"][["lat", "lon"]].itertuples(index=False):
        p = gpd.GeoDataFrame(geometry=[Point(lon, lat)], crs="EPSG:4326").to_crs(ctx_crs())
        ring = ring.union(p.geometry.iloc[0].buffer(1300))
    minX, minY, maxX, maxY = ring.bounds
    xs = np.arange(minX + GRID_M / 2, maxX, GRID_M)
    ys = np.arange(minY + GRID_M / 2, maxY, GRID_M)
    GX, GY = np.meshgrid(xs, ys)
    grid_XY = np.column_stack([GX.ravel(), GY.ravel()])

    bld = ctx["buildings"].copy() if ctx["buildings"] is not None else gpd.GeoDataFrame(geometry=[])
    if len(bld):
        bld = bld.to_crs(ctx_crs())
        c = bld.geometry.centroid
        bld_XY = np.column_stack([c.x.values, c.y.values])
    else:
        bld_XY = np.empty((0, 2))
    return grid_XY, bld_XY, bld


# --------------------------------------------------------------------------- metrics
def minutes(t_seconds):
    return np.round(np.asarray(t_seconds, dtype=float) / 60.0, 2)


def classify(t8, talt, five=5.0):
    """Access-gap class: A = 8st<=5 & alt>5; B = both<=5; C = 8st>5 & alt<=5; D = both>5.
    (alt = the best OTHER subway station)."""
    c = np.full(np.shape(t8), "D", dtype=object)
    c = np.where(np.isnan(t8) | np.isnan(talt), "?", c)
    c = np.where((t8 <= five) & (talt > five), "A", c)
    c = np.where((t8 <= five) & (talt <= five) & ~np.isnan(t8) & ~np.isnan(talt), "B", c)
    c = np.where((t8 > five) & (talt <= five) & ~np.isnan(t8) & ~np.isnan(talt), "C", c)
    return c


def isochrone_polygon(grid_XY, t, cutoff_s, cell=GRID_M):
    sel = np.where((t <= cutoff_s) & ~np.isnan(t))[0]
    if len(sel) == 0:
        return None
    squares = [shapely_box(x - cell / 2, y - cell / 2, x + cell / 2, y + cell / 2)
               for x, y in grid_XY[sel]]
    return shapely.unary_union(squares)


# --------------------------------------------------------------------------- main
def main() -> None:
    t0 = time.time()
    log("=== loading inputs ===")
    ctx = load_inputs()
    _CTX["crs"] = ctx["crs"]

    log("=== campus polygon ===")
    campus = campus_polygon(ctx)

    log("=== targets: grid + buildings ===")
    grid_XY, bld_XY, bld = build_targets(ctx, campus)
    log(f"grid: {len(grid_XY)} points @ {GRID_M:.0f} m; buildings: {len(bld_XY)}")

    log("=== Dijkstra from each access point ===")
    dists = {}
    for ap in AP_ORDER + ["u14n"]:
        only_n = ap == "u14n"
        base = ap.rstrip("n") if ap == "u14n" else ap
        src = ap_sources(ctx["entrances"], ctx["G"], base, only_n_stop=only_n)
        if not src:
            log(f"  {ap}: no entrances — skipping")
            continue
        d = dijkstra_from_nodes(ctx["G"], src)
        dists[ap] = d
        log(f"  {ap}: {len(src)} entrance sources → {len(d)} reachable nodes "
            f"(median {np.median(list(d.values())) / 60:.1f} min)")

    # ---- snap targets
    log("=== snapping targets ===")
    gn, gsd = snap_projected(ctx["G"], grid_XY)
    bn, bsd = snap_projected(ctx["G"], bld_XY) if len(bld_XY) else (np.array([], dtype=int), np.array([]))

    def series_from(dist, nodes):
        return np.array([dist.get(int(n), np.nan) for n in nodes])

    tgrid = {ap: minutes(series_from(dists[ap], gn)) for ap in dists}
    tbld = {ap: minutes(series_from(dists[ap], bn)) for ap in dists}

    # ---- derived per-target metrics
    t8g, t14g, tw4g, thg = tgrid["8st"], tgrid["u14"], tgrid["w4"], tgrid.get("hub", np.full(len(gn), np.nan))
    t14ng = tgrid.get("u14n", np.full(len(gn), np.nan))
    altg = np.minimum(tw4g, t14g)
    d_Ng = t14ng - t8g                     # walk saved for an N rider if the N stops at 8 St
    classg = classify(t8g, altg)

    t8b, t14b, tw4b, thb = tbld["8st"], tbld["u14"], tbld["w4"], tbld.get("hub", np.full(len(bn), np.nan))
    t14nb = tbld.get("u14n", np.full(len(bn), np.nan))
    altb = np.minimum(tw4b, t14b)
    d_Nb = t14nb - t8b
    classb = classify(t8b, altb)

    # ---- which subway station is closest (8st vs u14 vs w4)
    mins = np.column_stack([t8g, t14g, tw4g])
    # dtype=object REQUIRED: np.full(n, "?") makes a U1 array that silently
    # truncates "8st" → "8" on assignment (cost one wrong 0.0% report line)
    argmin = np.full(len(gn), "?", dtype=object)
    mvalid = ~np.isnan(mins).any(axis=1)
    order = np.argsort(mins, axis=1)
    argmin[mvalid] = np.array(["8st", "u14", "w4"])[order[mvalid, 0]]
    is8_closest = argmin == "8st"

    # campus membership of grid cells
    cellc = gpd.GeoDataFrame(geometry=gpd.points_from_xy(grid_XY[:, 0], grid_XY[:, 1]), crs=ctx_crs())
    # (GeoPandas 1.2 exposes no `sintersects`; `intersects` vectorizes via
    # shapely ufuncs and is fast enough for ~1e4 points vs one polygon)
    in_campus = cellc.geometry.intersects(campus.geometry.iloc[0]).values
    bcellc = gpd.GeoDataFrame(geometry=gpd.points_from_xy(bld_XY[:, 0], bld_XY[:, 1]), crs=ctx_crs()) if len(bld_XY) else gpd.GeoDataFrame(geometry=[])
    b_in_campus = bcellc.geometry.intersects(campus.geometry.iloc[0]).values if len(bld_XY) else np.array([], dtype=bool)

    # ---- isochrones
    log("=== isochrones ===")
    iso_polys = []
    for ap in AP_ORDER:
        # list comprehension (NOT a parenthesized genexpr — np.array([gen])
        # would build a 0-d object array wrapping the un-itered generator)
        t = np.array([dists[ap].get(int(n), np.nan) for n in gn])
        for m in ISO_MINUTES:
            poly = isochrone_polygon(grid_XY, t, CUTOFF_S[m])
            if poly is not None:
                iso_polys.append({"ap": ap, "cutoff_min": m,
                                  "area_km2": round(poly.area / 1e6, 3), "geometry": poly})
                iso = gpd.GeoDataFrame(iso_polys[-1:], crs=ctx_crs()).to_crs("EPSG:4326")
                iso.to_file(os.path.join(PROCESSED, f"_iso_{ap}_{m}.geojson"), driver="GeoJSON")
    iso_gdf = (gpd.GeoDataFrame([p for p in iso_polys], crs=ctx_crs()).to_crs("EPSG:4326")
               if iso_polys else gpd.GeoDataFrame(geometry=[], crs="EPSG:4326"))
    iso_gdf.to_file(os.path.join(PROCESSED, "walkshed_isochrones.geojson"), driver="GeoJSON")
    log(f"isochrone polygons: {len(iso_gdf)}")

    # ---- tables
    log("=== assembling tables ===")
    gdf_out = cellc[["geometry"]].copy()
    for col, arr in {"t_8st": t8g, "t_w4": tw4g, "t_u14": t14g, "t_14n_alight": t14ng,
                     "t_hub": thg, "alt_best": altg, "delta_N_walk": d_Ng,
                     "closest_subway": argmin, "gap_class": classg}.items():
        gdf_out[col] = arr
    gdf_out["snap_dist_m"] = np.round(gsd, 1)
    gdf_out["in_campus"] = in_campus
    gdf_out.to_file(os.path.join(PROCESSED, "walkshed_grid.geojson"), driver="GeoJSON")
    gdf_out.drop(columns="geometry").to_csv(os.path.join(PROCESSED, "walkshed_grid.csv"), index=False)

    if len(bld):
        b_out = bld[["geometry"] + [c for c in bld.columns if c not in ("geometry",)][:0]].copy()
        # keep original building tags
        for c in bld.columns:
            if c != "geometry":
                b_out[c] = bld[c]
        for col, arr in {"t_8st": t8b, "t_w4": tw4b, "t_u14": t14b, "t_14n_alight": t14nb,
                         "t_hub": thb, "alt_best": altb, "delta_N_walk": d_Nb, "gap_class": classb}.items():
            b_out[col] = arr
        b_out["snap_dist_m"] = np.round(bsd, 1)
        b_out["in_campus"] = b_in_campus
        b_out.to_file(os.path.join(PROCESSED, "walkshed_buildings.geojson"), driver="GeoJSON")
        b_out.drop(columns="geometry").to_csv(os.path.join(PROCESSED, "walkshed_buildings.csv"), index=False)

    # ---- maps
    log("=== maps ===")
    make_isochrone_map(ctx, campus, bld, b_out if len(bld) else None, iso_gdf,
                       grid_XY, gdf_out, t8g, t14g, tw4g, thg, t14ng, altg, d_Ng, classg, argmin, in_campus)
    make_gap_map(ctx, campus, iso_gdf, grid_XY, gdf_out, d_Ng, in_campus)

    # ---- report
    write_report(ctx, campus, bld, b_out if len(bld) else None, gdf_out, iso_gdf,
                 t8g, t14g, tw4g, thg, t14ng, altg, d_Ng, classg, argmin, in_campus,
                 t8b, t14b, tw4b, thb, t14nb, altb, d_Nb, classb, b_in_campus, gsd, bsd,
                 dists, time.time() - t0)
    log(f"done in {time.time() - t0:.0f}s")


# --------------------------------------------------------------------------- maps
def _setup_ax(ax, x0, x1, y0, y1):
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_xticks(np.arange(x0, x1, 500))
    ax.set_yticks(np.arange(y0, y1, 500))
    ax.set_xticklabels([f"{v / 1000:.0f} km" for v in np.arange(x0, x1, 500)], rotation=90, fontsize=7)
    ax.set_yticklabels([f"{v / 1000:.0f} km" for v in np.arange(y0, y1, 500)], fontsize=7)
    ax.tick_params(length=2)


def _plot_base(ax, campus, bld, b_out, crs):
    if bld is not None and len(bld):
        bb = bld.to_crs(crs) if bld.crs != crs else bld
        bb.plot(ax=ax, color="lightgray", edgecolor="none", lw=0)
    if b_out is not None and "name" in b_out.columns:
        named = b_out[b_out["name"].notna()]
        if len(named):
            gn_ = gpd.GeoDataFrame(geometry=named["geometry"].values, crs=b_out.crs)
            gn_.plot(ax=ax, color="#444444", edgecolor="black", lw=0.3)
    cp = campus.geometry.iloc[0]
    xs, ys = cp.exterior.xy
    ax.plot(xs, ys, color="k", ls="--", lw=1.2)
    ax.text(cp.centroid.x, cp.centroid.y, "NYU main campus", ha="center", va="center",
            fontsize=9, style="italic", alpha=0.8)


def _plot_aps(ax, entrances, crs, label_all=True):
    c = gpd.GeoDataFrame({"ap": entrances["ap"]},
                         geometry=gpd.points_from_xy(entrances["lon"], entrances["lat"]),
                         crs="EPSG:4326").to_crs(crs)
    for ap, g in c.groupby("ap"):
        ax.scatter(g.geometry.x, g.geometry.y, s=70, color=AP_COLORS[ap], marker="^",
                   edgecolor="k", lw=0.6, zorder=5)
        if label_all:
            ax.annotate(AP_DISPLAY[ap], (g.geometry.x.mean(), g.geometry.y.max() + 60),
                        fontsize=9, fontweight="bold", color=AP_COLORS[ap], ha="center")


def _plot_iso(ax, iso_gdf, crs, aps=None):
    if len(iso_gdf) == 0:
        return
    iso = iso_gdf.to_crs(crs)
    for m in ISO_MINUTES:
        sub = iso[iso["cutoff_min"] == m]
        if aps:
            sub = sub[sub["ap"].isin(aps)]
        for ap, g in sub.groupby("ap"):
            g.plot(ax=ax, color=AP_COLORS[ap], alpha=0.16 if m > 5 else 0.30,
                   edgecolor=AP_COLORS[ap], lw=0.8 if m == 5 else 0.5)


def _grid_choro(ax, grid_XY, values, cmap, vmin, vmax, nan_color=None):
    cell = GRID_M / 2
    from matplotlib.collections import PatchCollection
    polys = [mpatches.Rectangle((x - cell, y - cell), GRID_M, GRID_M, fill=True)
             for x, y in grid_XY]
    vals = np.where(np.isnan(values), np.nan, values)
    pc = PatchCollection(polys, match_original=False, alpha=0.85)
    # color each patch (NaN → skip via a very transparent color)
    colors = []
    nrm = matplotlib.colors.Normalize(vmin=vmin, vmax=vmax)
    cmapobj = matplotlib.colormaps[cmap]
    for v in vals:
        colors.append("none" if np.isnan(v) else cmapobj(nrm(v)))
    pc.set_facecolor(colors)
    pc.set_edgecolor("none")
    ax.add_collection(pc)


def make_isochrone_map(ctx, campus, bld, b_out, iso_gdf, grid_XY, gdf_out,
                       t8g, t14g, tw4g, thg, t14ng, altg, d_Ng, classg, argmin, in_campus):
    crs = ctx["crs"]
    fig, ax = plt.subplots(figsize=(11, 11))
    x0, y0, x1, y1 = shapely.unary_union([campus.geometry.iloc[0]] + list(iso_gdf.to_crs(crs).geometry if len(iso_gdf) else [])).bounds
    pad = 200
    _setup_ax(ax, x0 - pad, x1 + pad, y0 - pad, y1 + pad)
    _plot_base(ax, campus, bld, b_out, crs)
    _plot_iso(ax, iso_gdf, crs)
    _plot_aps(ax, ctx["entrances"], crs)
    ax.set_title("Walk-time isochrones — 8 St–NYU vs 14 St–Union Sq vs W 4 St vs 715 Broadway hub\n"
                 "(5/10/15-min, 1.34 m/s, OSM walk network; campus = dashed outline)", fontsize=11)
    ax.set_xlabel("east (km, from campus corner)")
    ax.set_ylabel("north (km)")
    handles = [plt.Line2D([0], [0], color=AP_COLORS[a], lw=3, label=AP_DISPLAY[a]) for a in AP_ORDER]
    handles += [plt.Line2D([0], [0], color="lightgray", lw=6, label="buildings"),
                plt.Line2D([0], [0], color="#444", lw=6, label="named buildings"),
                plt.Line2D([0], [0], color="k", ls="--", lw=1.2, label="main campus")]
    ax.legend(handles=handles, loc="lower right", fontsize=8, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(os.path.join(VIZ, "walkshed_isochrone_map.png"), dpi=150)
    plt.close(fig)
    log("saved walkshed_isochrone_map.png")


def make_gap_map(ctx, campus, iso_gdf, grid_XY, gdf_out, d_Ng, in_campus):
    """Fig 2: walk time SAVED for an N rider at each grid point (t_14alight − t_8st)."""
    crs = ctx["crs"]
    fig, ax = plt.subplots(figsize=(11, 11))
    # (grid_XY is already projected — plain numpy min/max, no geometry object
    # needed; the earlier GeoDataFrame([points_from_xy(...)]) wrapped the
    # GeoSeries in a list, which _ensure_geometry rejects)
    x0, x1 = float(grid_XY[:, 0].min()), float(grid_XY[:, 0].max())
    y0, y1 = float(grid_XY[:, 1].min()), float(grid_XY[:, 1].max())
    pad = 100
    _setup_ax(ax, x0 - pad, x1 + pad, y0 - pad, y1 + pad)
    _plot_base(ax, campus, None, None, crs)  # bld=None guarded in _plot_base
    _grid_choro(ax, grid_XY, d_Ng, "RdYlGn", 0, 12)
    _plot_iso(ax, iso_gdf, crs, aps=["8st", "u14"])
    _plot_aps(ax, ctx["entrances"], crs)
    sm = plt.cm.ScalarMappable(cmap=matplotlib.colormaps["RdYlGn"],
                               norm=matplotlib.colors.Normalize(vmin=0, vmax=12))
    sm.set_array([])
    cb = fig.colorbar(sm, ax=ax, shrink=0.7)
    cb.set_label("minutes of walking saved for an N rider\n(14 St alight walk − 8 St walk)", fontsize=9)
    ax.set_title("Access gain if the N stops at 8 St–NYU — walk-time saved per location\n"
                 "(red = no saving; green = the 8 St walk is much shorter than walking from 14 St)", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(VIZ, "walkshed_gap_map.png"), dpi=150)
    plt.close(fig)
    log("saved walkshed_gap_map.png")


# --------------------------------------------------------------------------- report
def q(x, pct=True):
    try:
        x = float(x)
        if np.isnan(x):
            return "n/a"
        return f"{x * 100:.1f}%" if pct else f"{x:.1f}"
    except Exception:
        return "n/a"


def write_report(ctx, campus, bld, b_out, gdf_out, iso_gdf,
                 t8g, t14g, tw4g, thg, t14ng, altg, d_Ng, classg, argmin, in_campus,
                 t8b, t14b, tw4b, thb, t14nb, altb, d_Nb, classb, b_in_campus,
                 gsd, bsd, dists, wall_s):
    L = []
    A = L.append
    A("=" * 78)
    A("PHASE 1 REPORT — WALKSHEDS & THE ACCESS GAP AT 8 ST–NYU")
    A(f"generated {datetime.now():%Y-%m-%d %H:%M} (runtime {wall_s:.0f} s)")
    A("=" * 78)
    A("")
    A("METHOD (see src/geo/walkshed_nyu.py docstring)")
    A(f"  walk speed: {ctx['walk_mps_eff']:.3f} m/s (planning standard 1.34 = 4.824 km/h)")
    A(f"  network: OSM walk network {ctx['G'].number_of_nodes()} nodes / {ctx['G'].number_of_edges()} edges "
      f"(crs {ctx['crs']}); 1.34 m/s uniform")
    A(f"  targets: {len(gdf_out)} grid cells @ {GRID_M:.0f} m + {len(bld) if bld is not None else 0} building centroids")
    A(f"  campus area: {campus.attrs.get('source', '?')}")
    A("  isochrones = union of 50 m grid cells with walk time <= cutoff (own impl;")
    A("  osmnx 2.x removed the `isochrone` function)")
    A("")
    A("ACCESS POINTS (entrance counts from MTA i9wp-a4ja)")
    for a in AP_ORDER:
        n = (ctx["entrances"]["ap"] == a).sum()
        A(f"  {AP_DISPLAY[a]:35} {n:3d} entrances   [{ctx['entrances'][ctx['entrances']['ap'] == a]['daytime_routes'].iloc[0]}]")
    A("")
    A("SANITY CHECKS (radical honesty)")
    def pair(a, b):
        # x, u = lat; y, v = lon (each .mean() unpacks [lat, lon]) — diff
        # ACROSS the two APs. (The earlier draft diffed lat−lon within one AP,
        # yielding absurd km values like 6183.)
        x, y = ctx["entrances"][ctx["entrances"]["ap"] == a][["lat", "lon"]].mean()
        u, v = ctx["entrances"][ctx["entrances"]["ap"] == b][["lat", "lon"]].mean()
        return np.hypot((x - u) * 111320, (y - v) * 111320 * 0.7576)
    A(f"  straight-line: 8st↔715B hub {pair('8st', 'hub') / 1000:.2f} km (adjacent, per PLAN)")
    A(f"  straight-line: 8st↔W4     {pair('8st', 'w4') / 1000:.2f} km")
    A(f"  straight-line: 8st↔14St   {pair('8st', 'u14') / 1000:.2f} km")
    med8 = np.nanmedian(t8b); med14 = np.nanmedian(t14b) if len(t14b) else float("nan")
    A(f"  median building walk: →8st {med8:.1f} min")
    if len(t14b):
        A(f"                        →14St {med14:.1f} min  ·  →W4 {np.nanmedian(tw4b):.1f} min")
    snap8 = np.nanpercentile(gsd, 95)
    A(f"  grid snap dist p95 = {snap8:.0f} m (points inside parks snap to the edge — expected)")
    A("")
    A("ISOCHRONE AREAS (km² of walkable street network reached)")
    for a in AP_ORDER:
        row = [iso_gdf[(iso_gdf["ap"] == a) & (iso_gdf["cutoff_min"] == m)]["area_km2"] for m in ISO_MINUTES]
        vals = " / ".join(f"{v:.1f}" if v == v else "?" for v in [float(r.iloc[0]) if len(r) else float("nan") for r in row])
        A(f"  {AP_DISPLAY[a]:35} 5/10/15-min: {vals}")
    A("")
    A("CAMPUS COVERAGE — share of CAMPUS area within N-min walk (grid-cell area;\n"
      "conditional on being in campus — the study-area share would be diluted ~27x)")
    def _campus_share(mask):
        return q(np.nanmean(np.where(in_campus, mask, np.nan)))
    for a, t in [("8st", t8g), ("u14", t14g), ("w4", tw4g), ("hub", thg)]:
        A(f"  {AP_DISPLAY[a]:35} " +
          "  ".join(f"≤{m}min: {_campus_share((t <= m) & ~np.isnan(t))}" for m in ISO_MINUTES)
          + f"   (campus mean {np.nanmean(t[in_campus]):.1f} min)")
    A("")
    A("ACCESS GAP — the Wolk-inverse, in walk terms")
    A("  gap classes (5-min rule; alt = best of the OTHER two subway stations):")
    A("    A = within 5 min of 8 St but >5 min of any other station (8 St is the ONLY convenient stop)")
    A("    B = within 5 min of 8 St and of another (already well served)   C = served by another, not 8 St")
    A("    D = >5 min from 8 St and from the others")
    bc = pd.Series(classb) if len(classb) else pd.Series([])
    cc = pd.Series(classg)
    A(f"  buildings (all): " + "  ".join(f"{k}={v}" for k, v in bc.value_counts().items()) + f"   (n={len(bc)})")
    A(f"  buildings (in campus rect): " + "  ".join(f"{k}={v}" for k, v in bc[b_in_campus].value_counts().items()) if b_in_campus.any() else "")
    A(f"  campus cells by gap class (share of campus): " +
      "  ".join(f"{k}={q(np.nanmean(np.where(in_campus, classg == k, np.nan)))}" for k in "ABCD"))
    A("")
    A(f"  8 St is the CLOSEST subway station for "
      f"{q(np.nanmean(np.where(in_campus, argmin == '8st', np.nan)))} of campus area "
      f"({q(np.nanmean((argmin == '8st') & ~np.isnan(t8g)))} of all area)")
    A("")
    A("N-RIDER WALK SAVED (t_14alight − t_8st; the door-to-door walk component of scenario B)")
    dv = d_Nb[b_in_campus & ~np.isnan(d_Nb)] if (b_in_campus.any() and len(d_Nb)) else np.array([])
    if len(dv):
        A(f"  campus buildings: median {np.median(dv):.1f} min saved "
          f"(p25 {np.percentile(dv, 25):.1f} / p75 {np.percentile(dv, 75):.1f}); "
          f"{q((dv > 1).mean())} save >1 min; {q((dv > 3).mean())} save >3 min; "
          f"{q((dv < 0).mean())} lose time (8 St farther than 14 St for them)")
    dg = d_Ng[in_campus & ~np.isnan(d_Ng)]
    A(f"  campus area:    median {np.median(dg):.1f} min saved (p25 {np.percentile(dg, 25):.1f} / p75 {np.percentile(dg, 75):.1f}); "
      f"{q((dg > 1).mean())} of campus area saves >1 min; {q((dg > 3).mean())} saves >3 min; "
      f"{q((dg < 0).mean())} is worse off on the walk")
    A("")
    A("NAMED CAMPUS BUILDINGS (the tangible table — walk minutes per location)")
    if b_out is not None and "name" in b_out.columns:
        nb = b_out[b_out["name"].notna()].copy()
        # dedupe by name, keep the one with the most floors / biggest
        nb = nb.sort_values("t_8st" if "t_8st" in nb else "geometry")
        A(f"  {'building':38} {'→8st':>6} {'→W4':>6} {'→14St':>7} {'→hub':>6}  closest   N-rider saved")
        seen = set()
        for _, r in nb.iterrows():
            nm = str(r["name"])[:38]
            if nm in seen:
                continue
            seen.add(nm)
            times = {"8st": r["t_8st"], "w4": r["t_w4"], "u14": r["t_u14"]}
            valid = {a: t for a, t in times.items() if pd.notna(t)}
            closest = min(valid, key=valid.get) if valid else "?"
            dN = r.get("delta_N_walk", float("nan"))
            dNs = f"{dN:+5.1f}" if pd.notna(dN) else "   n/a"
            hub = r.get("t_hub", float("nan"))
            hubS = f"{hub:6.1f}" if pd.notna(hub) else "   n/a"
            A(f"  {nm:38} {r['t_8st']:6.1f} {r['t_w4']:6.1f} {r['t_u14']:7.1f} {hubS}  {closest:8}  {dNs} min")
        if len(seen) < 8:
            for nm, (lat, lon) in NAMED_FALLBACK.items():
                if nm not in seen:
                    A(f"  {nm + ' (geocoded anchor)':38} — (see walkshed_grid.csv: nearest grid cell)")
    A("")
    A("CAVEATS")
    A("  * building centroids, not door locations (±20-40 s error on big footprints)")
    A("  * campus boundary is approximate (OSM park + named features hull / rect fallback)")
    A("  * the 715 Broadway hub is counted as a pure walk target; the SHUTTLE wait + ride")
    A("    (intervention E) is NOT in these numbers yet — that is the shuttle side-quest")
    A("  * OSM sidewalk/footway coverage varies; park interiors snap to their edges")
    A("  * semester vs summer: geometry is identical; the demand side (who is on campus)")
    A("    is the phase-3/4 seasonality question — the maps here are the 'semester' version")
    A("  * service frequency is NOT in this phase: R+W at 8 St run ~2-6 min headways in")
    A("    weekday day (verified 2026 schedule file) — an N stop roughly doubles/tiples")
    A("    daytime effective frequency at the station (quantified in phase 4)")
    A("")
    A("NEXT: the walk numbers feed the phase-4 simulation (scenarios A–F, net welfare)")
    A("      + the shuttle side-quest (measured Passio Go headways for intervention E).")
    path = os.path.join(PROCESSED, "walkshed_report.txt")
    with open(path, "w") as f:
        f.write("\n".join(L) + "\n")
    log(f"report → {path} ({len(L)} lines)")


if __name__ == "__main__":
    main()
