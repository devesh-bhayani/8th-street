#!/usr/bin/env python
"""Act Two Part Two — latent-ML stage 2: weekday/weekend split + hierarchical Bayes (pymc).

Extends latent_ml_v1.py's DID in the two directions v1 left open:

  (A) WEEKDAY/WEEKEND SPLIT — the re-plan's N-pattern change (weekend service 87%->100% local)
      would hit weekend ridership differently than weekday. The v1 cell-week panel dropped
      day_of_week, so we re-aggregate the 4 raw OD files with a dow filter (Socrata dow =
      full weekday name; weekday = Mon..Fri, weekend = Sat+Sun). Chunks stay month-anchored
      (the dataset's one-7-day-window-per-month mechanism); weekday chunks = 5 days, weekend
      = 2 days (week FE absorbs the scale).

  (B) HIERARCHICAL BAYES (pymc, non-centered parametrization) — partially-pooled treatment
      effects by PARTNER-BOROUGH FAMILY. For a treated cell (>=1 endpoint in {16 8st, 602
      14st, 623 Canal}), family = borough of the NON-anchor endpoint (station_entrances.csv
      Complex ID -> Borough); both endpoints anchor => 'midtown'. Control cells (167-only)
      never activate the family parameter (treated*post = 0 for them), so families are
      restricted to those with treated observations.

      log1p(riders) ~ N( inter + alpha[cell] + beta[week] + tp * tau[family] , sig_y )
      tau[f] = tau0 + tausig * z[f],  z ~ F~N(0,1)          (non-centered)
      alpha ~ N(0, sig_cell),  beta ~ N(0, sig_week)        (random FEs, v1 scale: log1p)

      Outcome = log1p on purpose: the TE stays on v1's log-riders scale so all three ladder
      families (TWFE / GBM / hierarchical) report directly comparable ranges.

CONVERGENCE (arviz is the authority — never hand-rolled):
  * rhat  = arviz rank-normalized split R-hat (Vehtari et al. 2021) — the SAME method
            pymc 5.28 uses for its in-sample warnings. Cross-checked with the 'folded'
            and 'identity' (classic) methods in the verification probe
            (scratchpad: verify_arviz_rhat.py; output archived in the session log).
  * The DECISION gates on the quantities of interest: tau0 + per-family tau.
    Nuisance FEs (3,370-d alpha, 34-d beta) under-mix at 2x500 draws by construction;
    they are reported as a caveat (and cancel in the DID contrast: beta is shared by
    treated + control, so it drops out of the post-pre difference within each cell).
  * GOTCHA (this file's first version, run 2): a hand-rolled `_rhat` with an axis/
    denominator bug made well-mixed chains report rhat ~= 22 (and alpha per-element
    1e6), which wrongly gated the CORRECT posterior behind the fixed-TE fallback.
    arviz 0.23.4 on the saved trace: tau0 = 0.9994, tau max = 1.0073 (both < 1.01)
    -> run-3 posterior VALID. Lesson: defer to arviz/pymc built-ins for convergence.
  * GOTCHA: arviz.rhat/ess accept only 2-D (chain, draw) ndarray inputs; for vector
    params wrap in an xarray Dataset (vectorized over trailing dims) — see _az_rhat/_az_ess.
  * GOTCHA: pm.sample returns an InferenceData (iterating it yields variable-name STRINGS);
    read trace.posterior[name].values and persist the trace to .npz before anything else.
  * GOTCHA: pytensor 2.38.3 appends a bare '-ld64' to cxxflags on macOS >= 15 -> every
    C-compiled op fails ('ld: library d64 not found'); the shim below strips it.

FALLBACK (if pymc fails or the gate trips): per-family FIXED TEs via v1's TWFE
(no pooling). ALWAYS reported as the no-pooling ladder cross-check when the gate passes.

Usage:
  ./.venv/bin/python src/analysis/latent_ml_hier.py [--dow-only] [--draws 500] [--tune 1000]
            [--chains 2] [--from-trace]
  --from-trace: skip sampling; load the persisted run's latent_ml_hier_trace.npz and
                regenerate the report's hier block in seconds (run-3 = the canonical trace).
Output:
  data/processed/latent_ml_hier_report.txt  (+ dow split panels to data/processed/,
  + latent_ml_hier_trace.npz when sampling runs)
"""
from __future__ import annotations
import argparse
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = "/Users/devesh_bhayani/Desktop/8th Street"
RAW = f"{ROOT}/data/raw"
OUT = f"{ROOT}/data/processed"
sys.path.insert(0, f"{ROOT}/src/analysis")

from latent_ml_v1 import (  # noqa: E402
    ANCHORS_TREATED, ANCHORS_CONTROL, FILES, USECOLS,
    POST_SEP_OCT_2026, POST_AUG_SEP_OCT_2026, PLACEBO, twfe,
)

WEEKDAY_NAMES = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"}
WEEKEND_NAMES = {"Saturday", "Sunday"}
PANEL_V1 = f"{OUT}/latent_panel_v1.csv"
ENTRANCES = f"{RAW}/station_entrances.csv"
REPORT = f"{OUT}/latent_ml_hier_report.txt"
TRACE = f"{OUT}/latent_ml_hier_trace.npz"
POSTERIOR_VARS = ("inter", "tau0", "tausig", "z", "tau",
                  "sig_cell", "alpha", "sig_week", "beta", "sig_y")


def _pytensor_macos_ld64_shim() -> None:
    """pytensor 2.38.3 bug (macOS >= 15): `GCC_compiler.compile_args` appends a BARE
    '-ld64' to cxxflags (intent: select the classic ld64 linker; correct form is
    '-Wl,-ld64'). clang++ reads bare '-ld64' as "link libd64.dylib" → `ld: library
    'd64' not found` → EVERY C-compiled op fails (this bit the first pymc run:
    'You can find the C code in this temporary file' + CompileError). Strip the flag;
    the default ld-prime linker handles pytensor modules fine."""
    if sys.platform != "darwin":
        return
    import pytensor.link.c.cmodule as _cm

    if getattr(_cm.GCC_compiler, "_ld64_shimmed", False):
        return
    orig = _cm.GCC_compiler.compile_args  # staticmethod (unwrapped in py3)

    def patched(march_flags=True):
        return [f for f in orig(march_flags) if f != "-ld64"]

    _cm.GCC_compiler.compile_args = staticmethod(patched)
    _cm.GCC_compiler._ld64_shimmed = True


def _az_rhat(x: np.ndarray, name: str = "v") -> float:
    """arviz rank-normalized split R-hat (Vehtari et al. 2021; = pymc's in-sample method).
    x: (chain, draw) -> scalar; (chain, draw, dim) -> max over dims via the xarray
    dataset path (arviz's ndarray path accepts 2-D only)."""
    import xarray as xr
    import arviz as az

    if x.ndim <= 2:
        return float(az.rhat(x))
    ds = xr.Dataset({name: (["chain", "draw"] + [f"d{i}" for i in range(x.ndim - 2)], x)})
    return float(np.nanmax(az.rhat(ds)[name].values))


def _az_ess(x: np.ndarray, name: str = "v", method: str = "bulk") -> float:
    """arviz effective sample size; same 2-D/dataset handling as _az_rhat."""
    import xarray as xr
    import arviz as az

    if x.ndim <= 2:
        return float(az.ess(x, method=method))
    ds = xr.Dataset({name: (["chain", "draw"] + [f"d{i}" for i in range(x.ndim - 2)], x)})
    return float(np.nanmin(az.ess(ds, method=method)[name].values))


def _hdi(a: np.ndarray, prob: float = 0.95) -> tuple[float, float]:
    q = (1 - prob) / 2
    return float(np.quantile(a, q)), float(np.quantile(a, 1 - q))


def load_borough_map() -> dict:
    ent = pd.read_csv(ENTRANCES, usecols=["Complex ID", "Borough"])
    bh = ent.drop_duplicates("Complex ID").set_index("Complex ID")["Borough"].astype(str)
    return bh.to_dict()


def assign_family(o: np.ndarray, d: np.ndarray, treated: np.ndarray, bh_map: dict) -> np.ndarray:
    """family per row: treated => partner's borough (or 'midtown' if both endpoints anchor);
    control rows => 'control' (their family index is inert: tp = 0 for them)."""
    o = np.asarray(o)
    d = np.asarray(d)
    o_a = np.isin(o, sorted(ANCHORS_TREATED))
    d_a = np.isin(d, sorted(ANCHORS_TREATED))
    both = o_a & d_a
    only_o = o_a & ~d_a
    only_d = d_a & ~o_a
    partner = np.where(only_o, d, np.where(only_d, o, d))
    # dtype=object on purpose: 'midtown' would silently truncate in a U2 numpy str
    # array (borough codes are 1-2 chars) — the documented U1/U2 truncation trap.
    fam = np.empty(len(partner), dtype=object)
    for i, x in enumerate(partner):
        fam[i] = bh_map.get(int(x), "NA")
    fam[both] = "midtown"
    fam[(~treated)] = "control"
    return fam


def part_a_dow_split() -> tuple[dict, list[str]]:
    """Re-aggregate raw files with a dow filter; TWFE per group x spec (v1's specs)."""
    print("[A] weekday/weekend split (re-aggregating raw files with dow filter)", flush=True)
    groups = {"weekday": WEEKDAY_NAMES, "weekend": WEEKEND_NAMES}
    frames = {g: [] for g in groups}
    for path, year in FILES:
        t0 = time.time()
        df = pd.read_csv(path, usecols=USECOLS)
        df["ym"] = df["timestamp"].str[:7]
        keep = df[df["ym"].str.startswith(str(year))].copy()
        keep = keep.rename(columns={"origin_station_complex_id": "o",
                                    "destination_station_complex_id": "d",
                                    "estimated_average_ridership": "y"})
        for g, names in groups.items():
            gg = keep[keep["day_of_week"].isin(names)].assign(year=year)
            a = gg.groupby(["o", "d", "year", "ym"], observed=True)["y"].sum().reset_index()
            a = a.rename(columns={"y": "riders"})
            a["cell"] = a["o"].astype(str) + "->" + a["d"].astype(str)
            a["cell_i"] = a.groupby("cell").ngroup().astype("int32")
            a["treated"] = (a["o"].isin(ANCHORS_TREATED) | a["d"].isin(ANCHORS_TREATED)).astype("int8")
            a["control"] = (a["o"].isin(ANCHORS_CONTROL) | a["d"].isin(ANCHORS_CONTROL)).astype("int8")
            a = a[((a["treated"] == 1) | (a["control"] == 1)).astype(bool)]
            a["log1p"] = np.log1p(a["riders"])
            frames[g].append(a)
        print(f"  {os.path.basename(path)}: kept {len(keep):,} ({time.time() - t0:.0f}s)", flush=True)

    results: dict = {}
    lines: list[str] = []
    for g, parts in frames.items():
        p = pd.concat(parts, ignore_index=True)
        p.to_csv(f"{OUT}/latent_panel_dow_{g}.csv", index=False)
        specs = [("main_sep_oct", POST_SEP_OCT_2026, None),
                 ("aug_sep_oct", POST_AUG_SEP_OCT_2026, None),
                 ("placebo_2024", PLACEBO["2024"], 2024),
                 ("placebo_2025", PLACEBO["2025"], 2025)]
        for sname, chunks, yr in specs:
            sub = p[p["year"] == yr] if yr else p
            r = twfe(sub, chunks)
            results[f"{g}_{sname}"] = r
            s = (f"{g} {sname}: TE = {r['b']:+.4f} log-riders (95% {r['ci95lo']:+.4f} .. {r['ci95hi']:+.4f}) "
                 f"n={r['n']:,} cells={r['cells']:,} post={r['post_chunks']}")
            print("   " + s, flush=True)
            lines.append(s)
    return results, lines


def part_b_hier(panel: pd.DataFrame, bh_map: dict, draws: int, tune: int, chains: int,
                from_trace: bool = False) -> tuple[dict, list[str]]:
    """pymc hierarchical stage (non-centered). tp = treated*post with the v1 main spec
    (Sep+Oct 2026). from_trace=True: load the persisted .npz (skip sampling).
    Returns posteriors for tau0, tausig, per-family tau, sig params + arviz health."""
    fam = assign_family(panel["o"].values, panel["d"].values,
                        (panel["treated"] == 1).values, bh_map)
    treated = (panel["treated"] == 1).values
    fam_treated = sorted(set(fam[treated]))
    allf = fam_treated  # control rows get an inert index (tp = 0)
    fmap = {f: i for i, f in enumerate(allf)}
    fidx = np.array([fmap.get(x, 0) for x in fam], dtype="int32")
    fcnt = pd.Series(fam[treated]).value_counts()
    cidx = panel["cell_i"].values.astype("int32")
    weeks = sorted(panel["ym"].unique())
    wmap = {w: i for i, w in enumerate(weeks)}
    widx = np.array([wmap[w] for w in panel["ym"]], dtype="int32")
    y = panel["log1p"].values.astype("float64")
    post = panel["ym"].isin(POST_SEP_OCT_2026).values
    tp = (treated & post).astype("float64")
    C, W, F = int(panel["cell_i"].max()) + 1, len(weeks), len(allf)

    print(f"[B] hierarchical Bayes: families={allf} (F={F}, cells={C}, weeks={W}, n={len(y):,})", flush=True)
    print("    family sizes (treated cell-weeks): " +
          ", ".join(f"{k}={v:,}" for k, v in fcnt.sort_values(ascending=False).items()), flush=True)

    el = float("nan")
    divs = None
    if from_trace:
        if not os.path.exists(TRACE):
            raise SystemExit(f"--from-trace: missing {TRACE} (run sampling first)")
        with np.load(TRACE) as npz:
            a = {k: npz[k] for k in POSTERIOR_VARS if k in npz.files}
            missing = [k for k in POSTERIOR_VARS if k not in a]
            if missing:
                raise SystemExit(f"--from-trace: {TRACE} missing vars {missing}")
            divs = int(npz["divs_total"]) if "divs_total" in npz.files else None
        divs = None if (divs is not None and divs < 0) else divs
    else:
        import pymc as pm

        _pytensor_macos_ld64_shim()  # before any graph compilation (first pm.sample)
        with pm.Model() as m:
            inter = pm.Normal("inter", float(y.mean()), 2.0)
            tau0 = pm.Normal("tau0", 0.0, 0.1)
            tausig = pm.HalfNormal("tausig", 0.1)
            z = pm.Normal("z", 0.0, 1.0, shape=F)
            tau = pm.Deterministic("tau", tau0 + tausig * z)
            sig_cell = pm.HalfNormal("sig_cell", 1.0)
            alpha = pm.Normal("alpha", 0.0, sig_cell, shape=C)
            sig_week = pm.HalfNormal("sig_week", 0.5)
            beta = pm.Normal("beta", 0.0, sig_week, shape=W)
            sig_y = pm.HalfNormal("sig_y", 0.5)
            mu = inter + alpha[cidx] + beta[widx] + tp * tau[fidx]
            pm.Normal("y_obs", mu=mu, sigma=sig_y, observed=y)
            t0 = time.time()
            trace = pm.sample(draws=draws, tune=tune, chains=chains, cores=1,
                              target_accept=0.95, compute_stats=True,
                              progressbar=False, random_seed=42)
            el = time.time() - t0

        # pm.sample returns an InferenceData (NOT a MultiTrace): posterior is an xarray
        # Dataset with dims (chain, draw, ...). Iterating the object yields variable-
        # name STRINGS — the first run crashed on 'string indices must be integers'.
        post_x = trace.posterior
        a = {k: post_x[k].values for k in POSTERIOR_VARS}
        try:
            ss = trace.sample_stats
            if ss is not None and "diverging" in ss:
                a["diverging"] = ss["diverging"].values
        except Exception:  # noqa: BLE001
            pass
        if "diverging" in a:
            divs = int(a["diverging"].sum())
        # persist the samples FIRST (cheap .npz; the trace otherwise evaporates):
        save = {k: a[k] for k in POSTERIOR_VARS}
        if "diverging" in a:
            save["diverging"] = a["diverging"]
        save["elapsed"] = np.array(el)
        save["divs_total"] = np.array(divs if divs is not None else -1)
        np.savez_compressed(TRACE, **save)
        print(f"    trace persisted -> {TRACE} ({os.path.getsize(TRACE) / 1e6:.1f} MB)", flush=True)

    a_tau0, a_tausig = a["tau0"], a["tausig"]
    a_tau = a["tau"]  # (chains, draws, F)
    a_sc, a_sw, a_sy = a["sig_cell"], a["sig_week"], a["sig_y"]
    a_alpha, a_beta = a["alpha"], a["beta"]
    total_draws = int(a_tau0.shape[0] * a_tau0.shape[1])

    # arviz-authoritative health (see module docstring for the gotcha history):
    r_tau0 = _az_rhat(a_tau0)
    r_tausig = _az_rhat(a_tausig)
    r_tau = _az_rhat(a_tau, "tau")  # max over the 5 family dims
    r_alpha = _az_rhat(a_alpha, "alpha")
    r_beta = _az_rhat(a_beta, "beta")
    ess = {k: _az_ess(a[k]) for k in ("tau0", "tausig", "tau")}
    ess_alpha = _az_ess(a_alpha)
    ess_beta = _az_ess(a_beta)
    gate = (np.isfinite(r_tau0) and np.isfinite(r_tau) and r_tau0 <= 1.01 and r_tau <= 1.01)

    res: dict = {
        "ok": True, "from_trace": from_trace, "elapsed": el,
        "divergences": divs, "total_draws": total_draws,
        "rhat_tau": r_tau, "rhat_tau0": r_tau0, "rhat_tausig": r_tausig,
        "rhat_alpha_max": r_alpha, "rhat_beta_max": r_beta,
        "ess": ess, "ess_alpha_min": ess_alpha, "ess_beta_min": ess_beta,
        "gate": bool(gate),
        "tau0": _hdi(a_tau0.ravel()),
        "tausig": _hdi(a_tausig.ravel()),
        "sig_cell": _hdi(a_sc.ravel()), "sig_week": _hdi(a_sw.ravel()), "sig_y": _hdi(a_sy.ravel()),
        "families": allf,
        "tau_by_family": {allf[i]: _hdi(a_tau[:, :, i].ravel()) for i in range(F)},
        "tau_mean_by_family": {allf[i]: float(a_tau[:, :, i].mean()) for i in range(F)},
    }
    lines: list[str] = []
    lo, hi = res["tau0"]
    el_s = f"{el:.0f}s" if np.isfinite(el) else "trace-reuse"
    div_s = f"{divs}/{total_draws}" if divs is not None else "unrecorded (run 3: compute_stats=False)"
    lines.append(f"hier (pymc, {a_tau0.shape[0]}x{a_tau0.shape[1]} draws, {el_s}, divs={div_s}, "
                 f"arviz-rank-rhat tau0={r_tau0:.4f} tau_max={r_tau:.4f} [tausig={r_tausig:.4f}]): "
                 f"pooled tau0 = {a_tau0.mean():+.4f} (95% {lo:+.4f} .. {hi:+.4f}) log-riders; "
                 f"tausig = {a_tausig.mean():.4f} (95% {res['tausig'][0]:.4f} .. {res['tausig'][1]:.4f})")
    lines.append(f"  health (arviz rank-rhat; decision gate on tau0/tau <= 1.01: "
                 f"{'PASS' if gate else 'FAIL'}): "
                 f"ess bulk tau0={ess['tau0']:.0f} / tausig={ess['tausig']:.0f} / tau_min={ess['tau']:.0f}")
    adiff = np.quantile(np.abs(a_alpha.mean(axis=1)[0] - a_alpha.mean(axis=1)[1]), 0.99)
    asdr = (a_alpha[0].std(axis=0) / (a_alpha[1].std(axis=0) + 1e-12)).max()
    lines.append(f"  FE-health caveat (arviz): alpha(3,370-d) max={r_alpha:.4f} ess_min={ess_alpha:.1f} / "
                 f"beta({a_beta.shape[2]}-d) max={r_beta:.4f} ess_min={ess_beta:.1f} — nuisance FEs "
                 f"under-mixed at 2x500 draws by construction; beta is shared by treated+control and "
                 f"cancels in the DID contrast; alpha disagreement small (chain-mean |diff| p99 "
                 f"{adiff:.4f}, sd-ratio max {asdr:.3f}); the DECISION gates on tau/tau0 only")
    for f in allf:
        m_ = res["tau_mean_by_family"][f]
        lo, hi = res["tau_by_family"][f]
        lines.append(f"  tau[{f}] = {m_:+.4f} (95% {lo:+.4f} .. {hi:+.4f})")
    lines.append(f"  sig_cell={a_sc.mean():.3f} sig_week={a_sw.mean():.3f} sig_y={a_sy.mean():.3f}")
    for l in lines:
        print("   " + l, flush=True)
    return res, lines


def part_b_fallback(panel: pd.DataFrame, bh_map: dict) -> tuple[dict, list[str]]:
    """Per-family FIXED TEs (v1 TWFE, no pooling) — the no-pooling ladder cross-check.
    Also the fallback if the pymc gate fails."""
    fam = assign_family(panel["o"].values, panel["d"].values,
                        (panel["treated"] == 1).values, bh_map)
    p = panel.assign(fam=pd.Series(fam, index=panel.index))
    results: dict = {}
    lines: list[str] = []
    for f in sorted(set(fam[(p["treated"] == 1)])):
        sub = p[(p["fam"] == f) | (p["treated"] == 0)]
        r = twfe(sub, POST_SEP_OCT_2026)
        results[f"fixed_{f}"] = r
        s = (f"fixed-TE [{f}]: TE = {r['b']:+.4f} (95% {r['ci95lo']:+.4f} .. {r['ci95hi']:+.4f}) "
             f"n={r['n']:,} cells={r['cells']:,}")
        print("   " + s, flush=True)
        lines.append(s)
    return results, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dow-only", action="store_true", help="run the weekday/weekend split only (no pymc)")
    ap.add_argument("--draws", type=int, default=500)
    ap.add_argument("--tune", type=int, default=1000)
    ap.add_argument("--chains", type=int, default=2)
    ap.add_argument("--from-trace", action="store_true",
                    help="skip sampling; regenerate the hier block from the persisted "
                         "latent_ml_hier_trace.npz (run-3 = canonical; arviz-verified)")
    args = ap.parse_args()
    t0 = time.time()
    print("== latent-ML stage 2: dow split + hierarchical Bayes (mid-2026 re-plan) ==")

    bh_map = load_borough_map()
    if os.path.exists(PANEL_V1):
        panel = pd.read_csv(PANEL_V1)
        panel["o"] = panel["o"].astype("int64"); panel["d"] = panel["d"].astype("int64")
        print(f"panel reused from {PANEL_V1}: {len(panel):,} rows", flush=True)
    else:
        raise SystemExit(f"missing {PANEL_V1} — run latent_ml_v1.py first")

    rep: dict = {}
    all_lines: list[str] = []
    rep["a"], all_lines = part_a_dow_split()
    all_lines.append("-" * 78)

    if not args.dow_only:
        try:
            rep["b"], blines = part_b_hier(panel, bh_map, args.draws, args.tune, args.chains,
                                           from_trace=args.from_trace)
            # the fixed-TE per-family run is ALWAYS reported: the no-pooling ladder
            # cross-check when the gate passes, the fallback when it trips.
            rep["b_fixed"], fblines = part_b_fallback(panel, bh_map)
            tag = ("  (hier gate PASSED — per-family FIXED TE below = no-pooling ladder cross-check)"
                   if rep["b"]["gate"] else
                   f"  (hier gate FAILED: rhat_tau0={rep['b']['rhat_tau0']}, rhat_tau={rep['b']['rhat_tau']} "
                   f"-> per-family FIXED fallback below)")
            all_lines += blines + [tag] + fblines
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            rep["b"] = {"ok": False, "error": repr(e)}
            all_lines.append(f"hier (pymc) FAILED: {e!r} -> per-family FIXED fallback")
            rep["b_fixed"], fblines = part_b_fallback(panel, bh_map)
            all_lines += fblines
    else:
        rep["b"] = {"ok": False, "error": "skipped (--dow-only)"}
        all_lines.append("hier (pymc): skipped (--dow-only)")

    with open(REPORT, "w") as f:
        f.write("latent-ML stage 2 report (weekday/weekend split + hierarchical Bayes; mid-2026 re-plan DID)\n")
        f.write(f"generated {time.strftime('%Y-%m-%d %H:%M %Z')}; elapsed {time.time() - t0:.0f}s"
                + ("; hier block regenerated from the persisted run-3 trace (--from-trace; arviz-verified)"
                   if args.from_trace and not args.dow_only else "") + "\n")
        f.write("te scale = log-riders (v1 scale); post = Sep+Oct 2026 (main), Aug+Sep+Oct (sensitivity),\n")
        f.write("placebos = 2024/2025 Sep+Oct. families: partner-borough of the treated cell's\n")
        f.write("non-anchor endpoint; 'midtown' = both endpoints in {8st,14st,Canal}.\n")
        f.write("convergence: arviz rank-normalized split R-hat (Vehtari 2021) = pymc's own in-sample\n")
        f.write("method; decision gate on tau0/tau (<=1.01); nuisance FEs reported as caveat only.\n")
        f.write("-" * 78 + "\n")
        f.write("PART A — weekday/weekend split (re-aggregated raw with day_of_week filter)\n")
        f.write("\n".join(all_lines) + "\n")
        f.write("-" * 78 + "\n")
        f.write("CAVEATS: (A) weekday chunks = 5 days vs weekend = 2 days (week FE absorbs scale);\n")
        f.write("dow split answers the N-weekend 87%->100% hypothesis only if the weekend TE differs\n")
        f.write("from the weekday TE beyond its range. (B) hierarchical tau is on the v1 4-complex\n")
        f.write("panel = seconder-order by construction (same caveat as v1); families pool the NYU-\n")
        f.write("semester confound away only insofar as it is not family-specific. First-order\n")
        f.write("add-service measurement remains the v2 star-slice (od_2026_star_{w,r}).\n")
    print(f"\nwrote {REPORT} ({time.time() - t0:.0f}s total)", flush=True)


if __name__ == "__main__":
    main()
