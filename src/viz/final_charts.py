#!/usr/bin/env python
"""Publication charts for the final 8 St go/no-go (Band-1 ledger).

Reads:
  data/processed/latent_ml_v2_report.txt   (v2 star-slice DID, 2026 vs 2025 twin)
  reports/scenarios_report.txt             (Phase-4 scenario run; latent $/day streams)

Writes (high-DPI PNGs):
  viz/v2_did_forest.png       2026 vs 2025 DID forest, Band-1 +/-10% threshold band
  viz/scenarios_welfare.png   annual net welfare A-G; G captured-only +$3.4M vs the
                              dropped ~$31M latent-inclusive bound (B/C the same story:
                              their whole positive is the dropped latent carrier)

Palette: dataviz reference palette (light surface). Forest series: slot-1 blue (2026,
direct-labeled) / slot-2 orange (2025 twin, hollow markers - shape carries identity,
the orange sub-3:1 contrast WARN is relieved by labels + the README table view).
Welfare bars: diverging pair blue(+)/red(-); dropped bounds = neutral gray outline.
Canonical annual verdict values are the PLAN section 8.9 table (ctf, VoT $10/h);
B/C served-only = bound - latent stream, annualized by the report's own rule
(5*mean(wd) + 2*we)/7 x 365. G's derived captured-only is ASSERTED to reproduce
the canonical +$3.4M (guard against a parsing drift).

Run: ./.venv/bin/python src/viz/final_charts.py
"""
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "mplcache-8st"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[2]
V2_REPORT = ROOT / "data/processed/latent_ml_v2_report.txt"
SCEN_REPORT = ROOT / "reports/scenarios_report.txt"
VIZ = ROOT / "viz"
DPI = 200

# ---- palette (dataviz reference, light surface) -----------------------------
BLUE = "#257de0"     # series 1 / diverging positive
ORANGE = "#f47230"   # series 2 (2025 twin; hollow)
RED = "#ec4647"      # diverging negative (welfare losses)
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
BASE = "#c2c2c2"
WASH = "#efefef"     # neutral Band-1 context wash
OUTLINE = "#8a8a8a"  # dropped latent bound (neutral, outlined only)

# ---- canonical annual verdicts (PLAN section 8.9, $M/yr, ctf, VoT $10/h) ----
CANON = {  # scenario -> (band1_value, latent_inclusive_bound or None)
    "A": (0.0, None),
    "B": (None, 25.4),   # served-only derived at runtime
    "C": (None, 24.2),   # served-only derived at runtime
    "D": (26.3, None),   # direct only - never carried latent
    "E": (0.0, None),    # E_as and E_rs both exactly zero
    "F": (-8.8, None),
    "G": (None, 31.0),   # captured-only derived; canonical +3.4 asserted
}
ARCHETYPES = ("sem_wd", "break_wd", "summer_wd", "weekend")
WD = {"sem_wd", "break_wd", "summer_wd"}
G_CANON_CAPTURED = 3.4  # PLAN 8.9 "captured-only +$3.4M"


def expm1_pct(x: float) -> float:
    return (pow(2.718281828459045, x) - 1.0) * 100.0


# ---- v2 forest --------------------------------------------------------------
TE_RE = re.compile(
    r"^\s*main/(?P<label>.+?)(?P<y25> \(2025\))?: TE = (?P<te>[+-]?[\d.]+) log-riders"
    r" = (?P<pct>[+-]?[\d.]+)% \(naive 95% [+-]?[\d.]+\.\.[+-]?[\d.]+;"
    r" cell-cluster 95% (?P<lo>[+-]?[\d.]+)\.\.(?P<hi>[+-]?[\d.]+)\)")
SEC_RE = re.compile(r"^SECTION (\w+)")

# (section, report label, plot label)
ARMS = [
    ("W", "B1 mid-corridor adds = THE 8st analog",
     "B1 adds at ALREADY-SERVED stops (8 St analog)\nmidtown W-side"),
    ("POOL", "B1 mid-corridor adds = THE 8st analog", "B1 pooled W+R"),
    ("R", "B4 R tail (16 stops)", "B4 R tail (16 stops)"),
    ("R", "B5 pure add (Borough Hall)", "B5 Borough Hall\npure add"),
    ("W", "W-removed arm (79, consistency)", "86 St-N (W) service REMOVED"),
]


def parse_v2() -> dict:
    """{(section, label, year): (pct, lo_pct, hi_pct)} with cluster CIs in %."""
    out, section = {}, None
    for line in V2_REPORT.read_text().splitlines():
        m = SEC_RE.match(line)
        if m:
            section = m.group(1)
            section = {"POOLED": "POOL"}.get(section, section)
            continue
        m = TE_RE.match(line)
        if not m or section is None:
            continue
        year = 2025 if m.group("y25") else 2026
        out[(section, m.group("label").strip(), year)] = (
            float(m.group("pct")),
            expm1_pct(float(m.group("lo"))),
            expm1_pct(float(m.group("hi"))))
    return out


def forest() -> None:
    data = parse_v2()
    rows = []
    for sec, label, pretty in ARMS:
        for year in (2026, 2025):
            key = (sec, label, year)
            if key not in data:
                sys.exit(f"FATAL: v2 report missing {key}")
        rows.append((pretty, data[(sec, label, 2026)], data[(sec, label, 2025)]))

    fig, ax = plt.subplots(figsize=(8.6, 5.6))
    fig.patch.set_facecolor("white")
    n = len(rows)
    ax.axvspan(-10, 10, color=WASH, zorder=0)
    for x in (-10, 10):
        ax.axvline(x, color=INK2, lw=1.2, ls=(0, (5, 4)), zorder=1)
    ax.axvline(0, color=BASE, lw=1.2, zorder=1)
    ax.xaxis.grid(True, color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)

    for i, (pretty, d26, d25) in enumerate(rows):
        y = n - i  # top row first
        for (pct, lo, hi), yy, color, hollow in (
            (d26, y + 0.19, BLUE, False),
            (d25, y - 0.19, ORANGE, True),
        ):
            ax.plot([lo, hi], [yy, yy], color=color, lw=2, zorder=3,
                    solid_capstyle="round")
            for cap in (lo, hi):
                ax.plot([cap, cap], [yy - 0.07, yy + 0.07], color=color, lw=2, zorder=3)
            if hollow:
                ax.plot([pct], [yy], marker="o", ms=9, mfc="white", mec=color,
                        mew=2, zorder=4)
            else:
                ax.plot([pct], [yy], marker="o", ms=9, mfc=color, mec="white",
                        mew=1.5, zorder=4)
        lbl_x = d26[2] + 0.55 if d26[0] >= 0 else d26[1] - 0.55
        ax.text(lbl_x, y + 0.19, f"{d26[0]:+.1f}%", va="center",
                ha="left" if d26[0] >= 0 else "right",
                fontsize=9.5, color=INK, fontweight="bold")

    ax.set_yticks([n - i for i in range(n)])
    ax.set_yticklabels([r[0] for r in rows], fontsize=10, color=INK)
    ax.set_ylim(0.3, n + 0.75)
    ax.set_xlim(-17, 9)
    ax.set_xticks(range(-15, 9, 5))
    ax.set_xticklabels([f"{t}%" for t in range(-15, 9, 5)], fontsize=9, color=INK2)
    ax.tick_params(length=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(BASE)

    ax.text(9.5, n + 0.58, "Band-1 boundary (10%)", fontsize=8.5, color=INK2,
            ha="right")

    handles = [
        Line2D([], [], color=BLUE, lw=2, marker="o", ms=9, mfc=BLUE, mec="white",
               label="2026 (re-plan in effect)"),
        Line2D([], [], color=ORANGE, lw=2, marker="o", ms=9, mfc="white",
               mec=ORANGE, mew=2, ls="none", label="2025 twin (no re-plan)"),
        Patch(facecolor=WASH, edgecolor=BASE, label="Band 1: |change| <= 10%"),
    ]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.0, 0.93),
              fontsize=9, frameon=False, labelcolor=INK)

    fig.text(0.012, 0.965, "Measured response: 2026 re-plan vs the 2025 "
             "no-re-plan twin", fontsize=13, color=INK)
    fig.text(0.012, 0.925, "Star-slice DID, Jan-Oct 7-day windows; points + bars "
             "= 95% cell-cluster CI", fontsize=9.5, color=INK2)
    fig.text(0.012, 0.012,
             "source: data/processed/latent_ml_v2_report.txt (v2 FINAL, 2026-12-01) - "
             "86 St-N removal is the loss-side consistency arm",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.90))
    VIZ.mkdir(exist_ok=True)
    fig.savefig(VIZ / "v2_did_forest.png", dpi=DPI, facecolor="white")
    print("wrote viz/v2_did_forest.png", flush=True)


# ---- scenarios welfare ------------------------------------------------------
SCEN_RE = re.compile(
    r"^\s+(?P<scen>[A-G](?:_as|_rs)?)\s+(?P<arch>\w+)\s+(?P<dmin>-?\d+)\s+"
    r"(?P<usd>-?\d+)\s+(?P<stu>-?\d+)\s+(?P<lat>-?\d+)\s+(?P<ann>-?\d+)")


def parse_latent_streams() -> dict:
    """scenario -> latent $/day per archetype (annualized with the report rule)."""
    streams, raw = {}, {}
    for line in SCEN_REPORT.read_text().splitlines():
        m = SCEN_RE.match(line)
        if m and m.group("arch") in ARCHETYPES:
            raw.setdefault(m.group("scen"), {})[m.group("arch")] = int(m.group("lat"))
    for scen in ("B", "C", "G"):
        d = raw.get(scen)
        if not d or set(d) != set(ARCHETYPES):
            sys.exit(f"FATAL: latent stream rows missing for {scen}")
        wd_mean = sum(d[a] for a in WD if True) / 3.0
        streams[scen] = wd_mean * (5 / 7) * 365 / 1e6  # $M/yr
    return streams


def welfare() -> None:
    lat = parse_latent_streams()
    vals = dict(CANON)
    for s in ("B", "C", "G"):
        vals[s] = (round(CANON[s][1] - lat[s], 1), CANON[s][1])
    # parse-drift guard: derived G captured-only must reproduce the canonical
    # +$3.4M (PLAN 8.9); the PLOT then uses the canonical value, not the derived.
    assert abs(vals["G"][0] - G_CANON_CAPTURED) <= 0.25, \
        f"G captured-only derived {vals['G'][0]} != canonical {G_CANON_CAPTURED}"
    vals["G"] = (G_CANON_CAPTURED, CANON["G"][1])

    order = ["A", "B", "C", "D", "E", "F", "G"]
    notes = {
        "A": "baseline (today)",
        "B": "N adds 8 St; R/W keep it",
        "C": "N local; R/W drop 8 St",
        "D": "R/W headways x0.5",
        "E": "8 St shuttle - exactly zero",
        "F": "kill the R/W stop (Wolk)",
        "G": "combined (N adds AND R/W drop)",
    }
    fig, ax = plt.subplots(figsize=(9.4, 5.6))
    fig.patch.set_facecolor("white")
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.axvline(0, color=BASE, lw=1.2)

    for i, s in enumerate(order):
        band1, bound = vals[s]
        y = len(order) - i
        if bound is not None:
            ax.add_patch(FancyBboxPatch(
                (0, y - 0.42), bound, 0.34,
                boxstyle="round,pad=0,rounding_size=0.04",
                facecolor="none", edgecolor=OUTLINE, lw=1.4, ls=(0, (4, 2)),
                zorder=3))
            ax.text(bound + 0.6, y - 0.25, f"was +${bound:.1f}M latent-incl.",
                    va="center", fontsize=8.5, color=INK2)
            y_solid = y + 0.12
        else:
            y_solid = y
        if abs(band1) < 1e-9:
            ax.text(0.6, y_solid, "$0", va="center", fontsize=9.5, color=INK,
                    fontweight="bold")
        else:
            color = BLUE if band1 > 0 else RED
            ax.barh(y_solid, band1, height=0.34, color=color, zorder=3)
            ax.text(band1 + (0.6 if band1 > 0 else -0.6), y_solid,
                    f"{band1:+.1f}", va="center",
                    ha="left" if band1 > 0 else "right",
                    fontsize=9.5, color=INK, fontweight="bold")
        if s in ("B", "C"):
            ax.text(band1 + (0.6 if band1 > 0 else -0.6), y_solid - 0.30,
                    "served-only", va="center",
                    ha="left" if band1 > 0 else "right", fontsize=8, color=INK2)

    labels = [f"{s}  -  {notes[s]}" for s in order]
    ax.set_yticks([len(order) - i for i in range(len(order))])
    ax.set_yticklabels(labels, fontsize=10, color=INK)
    ax.set_ylim(0.4, len(order) + 0.65)
    ax.set_xlim(-14, 45)
    ax.set_xticks(range(-10, 35, 10))
    ax.set_xticklabels([f"${t}M" for t in range(-10, 35, 10)], fontsize=9, color=INK2)
    ax.tick_params(length=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(BASE)

    handles = [
        Patch(facecolor=BLUE, label="net gain (Band-1 ledger)"),
        Patch(facecolor=RED, label="net loss"),
        Patch(facecolor="none", edgecolor=OUTLINE, lw=1.4, ls=(0, (4, 2)),
              label="dropped latent-inclusive bound (f_new = 0.5)"),
    ]
    ax.legend(handles=handles, loc="upper right", fontsize=9, frameon=False,
              labelcolor=INK)

    ax.set_title("Annual net rider welfare, scenarios A-G: the Band-1 ledger",
                 fontsize=13, color=INK, pad=16, loc="left")
    ax.text(0, 1.015, "ctf, dwell 120 s, VoT $10/h; latent bounds dropped "
            "(measured response <= 10%: Band 1)", fontsize=9.5, color=INK2,
            transform=ax.transAxes)
    fig.text(0.012, 0.012,
             "sources: reports/scenarios_report.txt + PLAN 8.9 canonicals - B/C/G "
             "served-only = bound - latent stream (report annualization); "
             "G captured-only reproduces the canonical +$3.4M",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(VIZ / "scenarios_welfare.png", dpi=DPI, facecolor="white")
    print("wrote viz/scenarios_welfare.png", flush=True)


if __name__ == "__main__":
    forest()
    welfare()
