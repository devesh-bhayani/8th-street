#!/usr/bin/env python
"""How much does a station "move" when nothing changed? Placebo-in-space for the v2 DID.

The v2 DID (src/analysis/latent_ml_v2.py) reported station-level effects such as Borough
Hall +4.9% (pooled panel, cell-clustered 95% CI +3.8..+5.7) and read them as a validated
"pure add". analysis/service_continuity.py shows that no station in the star-slice panel
gained or lost W/R service, so EVERY station is a placebo. This script re-runs the SAME
estimator as latent_ml_v2.twfe_fwl (cell + month fixed effects via alternating demeaning,
post = Sep+Oct 2026, cell-clustered SEs) on the saved 2026 pooled panel:

  * one-station pseudo-treatments: each of the 53 star-slice stations in turn
    (treated cells = OD cells touching that station, as v2's bucket masks do)
  * three-station pseudo-treatments: random groups of 3 stations (the size of B1)

The spread of these no-treatment estimates is the honest yardstick for any single-station
or three-station DID estimate on this panel; the share of them whose cell-clustered 95%
CI excludes zero shows how far those intervals understate station-level uncertainty
(treatment varies by station, but the SEs are clustered by station pair).

Input   data/processed/latent_panel_v2_pooled.csv (written by latent_ml_v2.py; gitignored)
Outputs reports/placebo_in_space_report.txt, reports/placebo_in_space_estimates.csv
        (gitignored) and viz/placebo_in_space.png (committed)
Run     ./.venv/bin/python analysis/placebo_in_space.py [--draws 1000]
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data" / "processed" / "latent_panel_v2_pooled.csv"
REPORT = ROOT / "reports" / "placebo_in_space_report.txt"
EST_CSV = ROOT / "reports" / "placebo_in_space_estimates.csv"
FIG = ROOT / "viz" / "placebo_in_space.png"


def load_v2():
    """Import latent_ml_v2 by path (one source of truth for the estimator and the sets)."""
    path = ROOT / "src" / "analysis" / "latent_ml_v2.py"
    spec = importlib.util.spec_from_file_location("latent_ml_v2", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FastTWFE:
    """latent_ml_v2.twfe_fwl with the outcome residual computed once.

    Same panel filter (var == 1, all chunks, post = a regressor), same tolerance, same
    convergence fallback, same naive / cell-cluster SE formulas - only r_y is reused
    across pseudo-treatments. Checked against twfe_fwl on the v2 buckets in main()."""

    def __init__(self, v2, panel: pd.DataFrame, post: set):
        self.v2 = v2
        p = panel[panel["var"] == 1]
        self.idx = p.index
        self.o = p["o"].to_numpy()
        self.d = p["d"].to_numpy()
        self.post = p["ym"].isin(post).to_numpy().astype("float64")
        y = p["log1p"].to_numpy()
        self.cell_i = p["cell_i"].to_numpy().astype(np.int64)
        yms = sorted(p["ym"].unique())
        cmap = {w: i for i, w in enumerate(yms)}
        self.ch_i = np.array([cmap[w] for w in p["ym"].to_numpy()], dtype=np.int64)
        self.cnt_c = np.bincount(self.cell_i)
        self.cnt_k = np.bincount(self.ch_i)
        self.n, self.nc, self.nk = len(p), int(self.cell_i.max()) + 1, len(yms)
        self.n_cells = int(np.unique(self.cell_i).size)
        self.tol = 1e-8 * max(1.0, float(np.sqrt(np.mean(y ** 2))))
        self.y = y
        self.r_y, _, ok = v2._demeans(y, self.cell_i, self.ch_i, self.cnt_c, self.cnt_k, self.tol)
        self.r_y_tight = None if ok else v2._demeans(y, self.cell_i, self.ch_i, self.cnt_c,
                                                     self.cnt_k, self.tol / 100)[0]

    def estimate(self, stations) -> dict:
        st = np.array(sorted(stations))
        tmask = (np.isin(self.o, st) | np.isin(self.d, st)).astype("float64")
        tp = tmask * self.post
        v2 = self.v2
        r_tp, _, ok = v2._demeans(tp, self.cell_i, self.ch_i, self.cnt_c, self.cnt_k, self.tol)
        r_y = self.r_y
        s_tp = float(r_tp @ r_tp)
        b = float(r_tp @ r_y / s_tp)
        if not ok or self.r_y_tight is not None:   # twfe_fwl's tighter-tolerance fallback
            r_tp2, _, _ = v2._demeans(tp, self.cell_i, self.ch_i, self.cnt_c, self.cnt_k, self.tol / 100)
            r_y2 = self.r_y_tight if self.r_y_tight is not None else r_y
            s2 = float(r_tp2 @ r_tp2)
            b2 = float(r_tp2 @ r_y2 / s2)
            if abs(b2 - b) > 1e-4:
                b, r_y, r_tp, s_tp = b2, r_y2, r_tp2, s2
        e = r_y - b * r_tp
        se_naive = float(np.sqrt((e @ e / max(self.n - self.nc - self.nk, 1)) / s_tp))
        sc = np.bincount(self.cell_i, weights=r_tp * e)
        g = self.n_cells
        se_c = float(np.sqrt((sc @ sc) / (s_tp * s_tp) * (g / max(g - 1, 1))))
        return {"b": b, "se_naive": se_naive, "se_clust": se_c,
                "lo_c": b - 1.96 * se_c, "hi_c": b + 1.96 * se_c,
                "treated_rows": int(tmask.sum())}


def pct(x: float) -> float:
    return float(np.expm1(x) * 100.0)


def chart(one: pd.DataFrame, three_pct: np.ndarray, named: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
    GRAY, BLUE, ORANGE = "#9c9c9c", "#257de0", "#f47230"
    fig, ax = plt.subplots(figsize=(10.2, 4.9))
    fig.patch.set_facecolor("white")
    rng = np.random.default_rng(7)
    y1, y3 = 2.0, 1.0
    # row 1: every station as its own pseudo-treatment (no service change anywhere)
    rest = one[~one["station"].isin(list(named["one"]))]
    jit = rng.uniform(-0.16, 0.16, len(rest))
    ax.scatter(rest["pct"], y1 + jit, s=26, color=GRAY, edgecolor="white", linewidth=0.8, zorder=3)
    for cx, (label, color, dy) in named["one"].items():
        r = one.loc[one["station"] == cx].iloc[0]
        ax.plot([r["lo_pct"], r["hi_pct"]], [y1 + dy, y1 + dy], color=color, lw=2, zorder=4,
                solid_capstyle="round")
        ax.plot([r["pct"]], [y1 + dy], "o", ms=8, color=color, mec="white", mew=2, zorder=5)
        ax.text(r["pct"], y1 + dy + 0.13, f"{label} {r['pct']:+.1f}%", ha="center", va="bottom",
                fontsize=9, color=INK)
    # row 2: random three-station groups vs B1
    lo, med, hi = np.percentile(three_pct, [2.5, 50, 97.5])
    ax.plot([lo, hi], [y3, y3], color=BASE, lw=9, solid_capstyle="round", zorder=2)
    ax.plot([med, med], [y3 - 0.09, y3 + 0.09], color=INK2, lw=1.5, zorder=3)
    b1 = named["b1"]
    ax.plot([b1["lo_pct"], b1["hi_pct"]], [y3, y3], color=BLUE, lw=2, zorder=4)
    ax.plot([b1["pct"]], [y3], "o", ms=8, color=BLUE, mec="white", mew=2, zorder=5)
    ax.text(b1["pct"], y3 + 0.14, f"B1 midtown trio {b1['pct']:+.1f}%", ha="center", va="bottom",
            fontsize=9, color=INK)
    ax.text(hi + 0.4, y3, f"95% of random\n3-station groups:\n{lo:+.1f}% .. {hi:+.1f}%",
            va="center", fontsize=8.5, color=INK2)
    ax.axvline(0, color=BASE, lw=1.0, zorder=1)
    ax.set_yticks([y1, y3])
    ax.set_yticklabels(["each station alone\n(53 stations)", "random groups\nof 3 stations"],
                       fontsize=9.5, color=INK)
    ax.set_ylim(0.5, 2.75)
    xs = np.concatenate([one["pct"].to_numpy(), [lo, hi]])
    ax.set_xlim(np.floor(xs.min()) - 1.5, np.ceil(xs.max()) + 4.5)
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("estimated % change, Sep-Oct vs Jan-Aug 2026, relative to all other cells",
                  fontsize=9, color=INK2)
    ax.tick_params(length=0, labelsize=8.5, colors=INK2)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    fig.text(0.012, 0.97, "With no service change anywhere, single stations still move several percent",
             fontsize=13, color=INK, va="top")
    fig.text(0.012, 0.915, "Same TWFE as the v2 DID on the 2026 pooled star-slice panel; gray dots = each "
             "station as a fake treatment.\nColoured bars = the cell-clustered 95% CIs v2 reported "
             "(far narrower than the no-treatment spread).",
             fontsize=8.8, color=INK2, va="top", linespacing=1.4)
    share = float(one["excludes_zero"].mean())
    ax.text(ax.get_xlim()[1], y1 + 0.42, f"{share:.0%} of these no-treatment stations would pass\n"
            "v2's significance test (a valid 95% test: ~5%)", ha="right", va="center",
            fontsize=8.5, color=INK2)
    fig.text(0.012, 0.015, "analysis/placebo_in_space.py; input data/processed/latent_panel_v2_pooled.csv",
             fontsize=7.8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.86))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--draws", type=int, default=1000, help="random 3-station groups")
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()
    if not PANEL.exists():
        print(f"missing {PANEL} - run src/analysis/latent_ml_v2.py first (it writes the panel)")
        return 1
    t0 = time.time()
    v2 = load_v2()
    panel = pd.read_csv(PANEL)
    post = v2.SPEC_MAIN["post"]
    anchors = sorted(v2.W_TREATED | v2.W_REMOVED | v2.W_CONTROL | v2.R_TREATED | v2.R_CONTROL)
    est = FastTWFE(v2, panel, post)

    # 1) reproduce the v2 pooled estimates with the reference estimator, then check FastTWFE
    checks = {"B1 {607,611,613}": {607, 611, 613}, "B5 {620}": {620},
              "pooled W+R treated": v2.W_TREATED | v2.R_TREATED}
    lines = ["Placebo-in-space for the v2 DID (2026 pooled star-slice panel, main spec post = "
             f"{sorted(post)}; {est.n:,} cell-months, {est.n_cells:,} cells)", ""]
    lines.append("Reproduction (latent_ml_v2.twfe_fwl vs FastTWFE; v2 report: B1 pooled -1.0%, "
                 "B5 pooled +4.9%, pooled W+R -0.7%):")
    for label, st in checks.items():
        ref = v2.twfe_fwl(panel, v2._mask(panel, st), post, None)
        fast = est.estimate(st)
        assert abs(ref["b"] - fast["b"]) < 1e-6 and abs(ref["se_clust"] - fast["se_clust"]) < 1e-6, label
        lines.append(f"  {label:22s} {pct(ref['b']):+6.2f}%  cell-cluster 95% "
                     f"{pct(ref['ci95lo_c']):+.2f}..{pct(ref['ci95hi_c']):+.2f}  (FastTWFE identical)")

    # 2) one-station pseudo-treatments
    rows = []
    for a in anchors:
        r = est.estimate({a})
        rows.append(dict(station=a, b=r["b"], pct=pct(r["b"]), lo_pct=pct(r["lo_c"]),
                         hi_pct=pct(r["hi_c"]), se_clust=r["se_clust"],
                         excludes_zero=bool(r["lo_c"] > 0 or r["hi_c"] < 0)))
    one = pd.DataFrame(rows).sort_values("pct").reset_index(drop=True)
    one["rank_from_top"] = one["pct"].rank(ascending=False).astype(int)

    # 3) random three-station groups (B1-sized)
    rng = np.random.default_rng(args.seed)
    three = []
    for _ in range(args.draws):
        g = rng.choice(anchors, size=3, replace=False)
        three.append(pct(est.estimate(set(int(x) for x in g))["b"]))
    three = np.array(three)

    sd1 = float(one["pct"].std(ddof=1))
    q1 = np.percentile(one["pct"], [2.5, 97.5])
    hw = float(((one["hi_pct"] - one["lo_pct"]) / 2).median())
    sig = float(one["excludes_zero"].mean())
    bh = one.loc[one["station"] == 620].iloc[0]
    s79 = one.loc[one["station"] == 79].iloc[0]
    q3 = np.percentile(three, [2.5, 50, 97.5])
    b1 = est.estimate({607, 611, 613})
    lines += ["",
              f"ONE station at a time (n = {len(one)} stations, no service change at any of them):",
              f"  spread of 'effects': SD {sd1:.1f} pp; middle 95% {q1[0]:+.1f}% .. {q1[1]:+.1f}%; "
              f"min {one['pct'].min():+.1f}% / max {one['pct'].max():+.1f}%",
              f"  typical cell-clustered 95% CI half-width: +/-{hw:.1f} pp",
              f"  share of stations whose cell-clustered CI excludes 0: {sig:.0%} "
              "(a correct 95% interval would flag ~5% of placebos)",
              f"  Borough Hall/Court St (620): {bh['pct']:+.1f}% - rank {int(bh['rank_from_top'])} of {len(one)} "
              "from the top",
              f"  86 St Sea Beach (79, the 'removed' arm): {s79['pct']:+.1f}% - rank "
              f"{int(s79['rank_from_top'])} of {len(one)} from the top",
              "",
              f"THREE stations at a time ({args.draws} random groups):",
              f"  median {q3[1]:+.1f}%; middle 95% {q3[0]:+.1f}% .. {q3[2]:+.1f}%",
              f"  B1 midtown trio {{607,611,613}}: {pct(b1['b']):+.1f}% (cell-clustered 95% "
              f"{pct(b1['lo_c']):+.1f}..{pct(b1['hi_c']):+.1f}) - inside the no-treatment range",
              "",
              "Reading: a one-station DID on this panel needs to clear roughly the no-treatment spread "
              "above before it says anything; the cell-clustered intervals v2 reported are far narrower "
              "than that spread. Use placebo-in-space (or station-clustered) inference for any real "
              "natural experiment.",
              f"elapsed {time.time() - t0:.0f}s"]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    one.to_csv(EST_CSV, index=False)
    REPORT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

    named = {"one": {620: ("Borough Hall", "#257de0", 0.0), 79: ("86 St Sea Beach", "#f47230", 0.0)},
             "b1": {"pct": pct(b1["b"]), "lo_pct": pct(b1["lo_c"]), "hi_pct": pct(b1["hi_c"])}}
    chart(one, three, named, FIG)
    print(f"\nwrote {REPORT.relative_to(ROOT)}, {EST_CSV.relative_to(ROOT)} and {FIG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
