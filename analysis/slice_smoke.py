#!/usr/bin/env python
"""Slice smoke for corridor v2 (session 22 — final dwell chain).

Monkeypatches corr.SCHED_2025/2026 to the /tmp rep-day slices (session 20:
194,452 / 848,891 rows) and META_OUT to /tmp so the real meta is untouched,
then builds the FULL corridor and checks, against the session-21 targets:

  1) per-route trip counts per day_type
  2) BMT pattern census (N weekday: limited 1100100100 = 112 + 106,
     local 3, sliver 1 — per the session-20 smoke)
  3) no negative legs anywhere (runs >= 0, dwells >= 0 in every world row)
  4) 14st->8st running time per route/dir (target 0.6-0.8 min; pre-fix was
     0.0/0.5; v1 GTFS was 3.45)
  5) headways at 8st / 14st / canal (R 8st wd target ~3.5-4 min)
  6) the node/line dwell tables that went into the meta

Run: ./.venv/bin/python analysis/slice_smoke.py
"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import simulation.corridor as corr  # noqa: E402

S25, S26 = "/tmp/sched_2025_test.csv", "/tmp/sched_2026_test.csv"
assert os.path.exists(S25) and os.path.exists(S26), \
    "re-slice first: dates 03/03..09 (2025) / 03/03..08 (2026) from the dedup files"

corr.SCHED_2025 = S25
corr.SCHED_2026 = S26
corr.META_OUT = "/tmp/corridor_meta_slice.json"  # never touch the real meta

BMT_NODES = corr.BMT_NODES


def decode(pat: str) -> str:
    return "+".join(n for n, b in zip(BMT_NODES, pat) if b == "1") or "none"


def main() -> None:
    c = corr.Corridor(verbose=True)

    print("\n=== 1) trip counts per day_type ===")
    for dt in c.worlds:
        tot = {rt: len(t) for rt, t in c.worlds[dt].items()}
        print(f"{dt}: total {sum(tot.values()):,}  {tot}")

    print("\n=== 2) BMT pattern census (decoded) ===")
    for dt in c.worlds:
        for rt in ("N", "Q", "R", "W"):
            tab = c.pattern_stats.get(dt, {}).get(rt)
            if tab is None or not len(tab):
                continue
            rows = [f"dir{int(r.dir)} {r.pattern} ({decode(r.pattern)}) n={int(r.trips)}"
                    for r in tab.itertuples(index=False)]
            print(f"{dt} {rt}: " + "  |  ".join(rows))

    print("\n=== 3) negative-leg audit (runs / dwells in world rows) ===")
    worst_run, worst_dw = np.inf, np.inf
    n_bad = 0
    for dt in c.worlds:
        for rt, tab in c.worlds[dt].items():
            for runs, dwells in zip(tab["runs"], tab["dwells"]):
                if len(runs):
                    worst_run = min(worst_run, float(np.min(runs)))
                    if float(np.min(runs)) < -1e-9:
                        n_bad += 1
                if len(dwells):
                    worst_dw = min(worst_dw, float(np.min(dwells)))
                    if float(np.min(dwells)) < -1e-9:
                        n_bad += 1
    print(f"min run across all worlds: {worst_run:.4f} min | "
          f"min dwell: {worst_dw:.4f} min | rows with negatives: {n_bad}")

    print("\n=== 4) 14st->8st and 14st->canal running times (median/p10/p90, min) ===")
    for dt in c.worlds:
        for rt in c.routes:
            if rt not in c.worlds[dt]:
                continue
            for d in (0, 1):
                for fa, fb in (("14st", "8st"), ("14st", "canal")):
                    v = c.pair_samples(dt, rt, d, fa, fb)
                    if len(v):
                        print(f"{dt} {rt} dir{d} {fa}->{fb}: "
                              f"n={len(v)} med={np.median(v):.2f} "
                              f"p10={np.percentile(v, 10):.2f} "
                              f"p90={np.percentile(v, 90):.2f} "
                              f"min={v.min():.2f}")

    print("\n=== 5) headways at 8st / 14st / canal (from the anchors dict) ===")
    for dt, a in c._anchors().items():
        for k in sorted(a):
            v = a[k]
            if isinstance(v, dict) and "hw_med" in v:
                print(f"{dt} {k}: n_calls={v['n_calls']} hw_med={v['hw_med']}")
            elif isinstance(v, int):
                print(f"{dt} {k}: {v}")
    # peak-window (8am) headways — the owner's commute window
    print("\n--- 8am headways (BMT) ---")
    for dt in c.worlds:
        for rt in ("N", "Q", "R", "W"):
            if rt not in c.worlds[dt]:
                continue
            for d in (0, 1):
                for node in ("8st", "14st"):
                    h = c.headway_samples(dt, rt, d, node, hour=8)
                    if len(h) and h[0] != 60.0:
                        print(f"{dt} {rt} dir{d} {node} 8am: n={len(h)} "
                              f"med={np.median(h):.1f} min={h.min():.1f}")

    print("\n=== 6) dwell tables (node level, then line level) ===")
    node_rows = sorted(c._dwell_meta.items())
    for k, v in node_rows:
        print(f"  node {k}: {v}")
    line_rows = sorted(c._dwell_meta_line.items())
    for k, v in line_rows:
        print(f"  line {k}: {v}")

    print("\nslice smoke done; meta ->", corr.META_OUT)


if __name__ == "__main__":
    main()
