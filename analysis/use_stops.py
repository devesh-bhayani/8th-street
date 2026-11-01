#!/usr/bin/env python
"""
Phase 4 — compute the corridor v2 stop universe (USE_STOPS).

corridor v2 (session 19) reads planning-file rows for a full-route stop
universe instead of the 32-stop node slice, because the node slice left
95.8% of sim_demand's 982,968 cells un-servable (measured session 18:
only 24 of the 424 demand-referenced complexes have stops in the node
slice; 2.16% of cells had BOTH endpoints in it).

USE_STOPS = 32 node/range base stops (corridor.py NODE_BASE_STOPS + the
          audit's RANGE2NODE)
          ∪ every base GTFS Stop ID of every complex referenced by
            data/processed/sim_demand.csv (the 424 in-demand complexes;
            from data/raw/station_entrances.csv, GTFS Stop ID ';'-split)
          ∪ {Q01}   (the limited N/Q Canal platform — absent from the
                     entrances file's complex-623 row set)

All planning-file pulls (the fresh 2025 BMT download + the 2026 full
extract) use this set. Planning files return BASE ids only, but the
2026 extractor also expands to N/S variants defensively (harmless:
Socrata has never returned suffixed ids in any verified pull).

Output: data/processed/use_stops.json
  {"stops": [...sorted...], "n_total": N, "n_node": 32,
   "n_complex": N, "complexes_in_demand": 424,
   "demand_complexes_missing_from_entrances": [...],
   "provenance": ...}
"""
from __future__ import annotations

import ast
import json
import os

import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- the 32 node/range base stops -------------------------------------------
# corridor.py NODE_BASE_STOPS (11 nodes, 28 base stops) + audit RANGE2NODE.
NODE_BASE_STOPS = {
    "times":     ["R16", "127", "725", "A27"],
    "34st":      ["R17", "D17", "128"],
    "28st":      ["R18", "129", "633"],
    "23st":      ["R19", "130", "634", "D18"],
    "14st":      ["R20", "635", "132", "A31", "D19", "L03"],
    "8st":       ["R21"],
    "prince":    ["R22"],
    "canal":     ["R23", "Q01"],
    "hall":      ["R24"],
    "whitehall": ["R27"],
    "w4":        ["A32", "D20"],
}
RANGE_STOPS = ["R14", "R15", "R28", "R29"]  # 57st/49st/court/jay
NODE32 = sorted({s for v in NODE_BASE_STOPS.values() for s in v} | set(RANGE_STOPS))
assert len(NODE32) == 32, f"expected 32 node/range stops, got {len(NODE32)}"


def main() -> None:
    # 1) the complexes the demand table actually references
    dem = pd.read_csv(os.path.join(PROJECT, "data/processed/sim_demand.csv"),
                      usecols=["complexes"], dtype=str, low_memory=False)
    demand_complexes: set[str] = set()
    for v in dem["complexes"]:
        if not isinstance(v, str) or not v.strip():
            continue
        try:
            parts = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            continue
        if isinstance(parts, (set, list, tuple, frozenset)):
            demand_complexes.update(str(p).strip() for p in parts)
    demand_complexes.discard("")
    n_complex_cells = len(dem)

    # 2) complex -> base stop ids from the entrances file (';'-split)
    ent = pd.read_csv(os.path.join(PROJECT, "data/raw/station_entrances.csv"),
                      dtype=str, low_memory=False)
    ent["Complex ID"] = ent["Complex ID"].str.strip()
    complex_stops: dict[str, set[str]] = {}
    for cid, sids in zip(ent["Complex ID"], ent["GTFS Stop ID"]):
        if not isinstance(cid, str) or not isinstance(sids, str):
            continue
        stops = {s.strip() for s in sids.split(";") if s.strip()}
        complex_stops.setdefault(cid, set()).update(stops)
    entrances_complexes = set(complex_stops)

    missing = sorted(demand_complexes - entrances_complexes)
    extra = sorted(entrances_complexes - demand_complexes)

    # 3) the union (Q01 added explicitly: complex 623's entrances rows lack
    #    the limited platform; the node set already carries it for canal)
    use = set(NODE32) | {"Q01"}
    for c in demand_complexes:
        use |= complex_stops.get(c, set())

    out = {
        "stops": sorted(use),
        "n_total": len(use),
        "n_node": len(NODE32),
        "n_complex_only": len(use) - len(set(NODE32) | {"Q01"}),
        "complexes_in_demand": len(demand_complexes),
        "demand_complexes_missing_from_entrances": missing,
        "entrances_complexes_not_in_demand": extra,
        "demand_cells": n_complex_cells,
        "q01_in_complex_623": "Q01" in complex_stops.get("623", set()),
        "provenance": (
            "32 node/range base stops (corridor NODE_BASE_STOPS + audit "
            "RANGE2NODE) ∪ base stops of every sim_demand-referenced complex "
            "(station_entrances.csv, ';'-split) ∪ {Q01}"
        ),
    }
    path = os.path.join(PROJECT, "data/processed/use_stops.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=2)

    print(f"demand cells:                {n_complex_cells:,}")
    print(f"complexes referenced by demand: {len(demand_complexes)}")
    print(f"complexes in entrances file:   {len(entrances_complexes)}")
    print(f"  missing from entrances:      {len(missing)} {missing[:12]}")
    print(f"  entrances not in demand:     {len(extra)} {extra[:12]}")
    print(f"Q01 in complex 623 rows:       {out['q01_in_complex_623']}")
    print(f"USE_STOPS total:               {len(use)} "
          f"(node32={len(NODE32)}, +complex-only={out['n_complex_only']})")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
