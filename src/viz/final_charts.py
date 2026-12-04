#!/usr/bin/env python
"""Charts for the 8 St case (corrected 2026-12-04, PLAN sections 8.12-8.13).

Reads:
  data/processed/latent_ml_v2_report.txt   (v2 star-slice DID, 2026 vs 2025 twin)
  reports/scenarios_report.txt             (Phase-4 scenario run: headline rows + the
                                           net-of-operating-cost table, 2026-12-04)

Writes (high-DPI PNGs):
  viz/v2_did_forest.png       the v2 DID estimates, labelled as what they are: placebo
                              comparisons (no W/R service changed at these stations -
                              analysis/service_continuity.py); no decision band
  viz/scenarios_welfare.png   annual value A-G for EXISTING riders (bars) and net of
                              operating cost (diamonds); the withdrawn latent streams are
                              not drawn

Palette: dataviz reference palette (light surface). Forest series: slot-1 blue (2026,
direct-labeled) / slot-2 orange (2025 twin, hollow markers - shape carries identity,
the orange sub-3:1 contrast WARN is relieved by labels + the README table view).
Welfare bars: diverging pair blue(+)/red(-), net of operating cost = ink diamonds
(off-scale nets drawn as an edge arrow with the number). Values are parsed from the
report's headline rows (existing riders, annualized (5*mean(wd) + 2*we)/7 x 365) and its
NET OF OPERATING COST table (PLAN section 8.13).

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
from matplotlib.patches import Patch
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

def expm1_pct(x: float) -> float:
    return (pow(2.718281828459045, x) - 1.0) * 100.0


# ---- v2 forest --------------------------------------------------------------
TE_RE = re.compile(
    r"^\s*main/(?P<label>.+?)(?P<y25> \(2025\))?: TE = (?P<te>[+-]?[\d.]+) log-riders"
    r" = (?P<pct>[+-]?[\d.]+)% \(naive 95% [+-]?[\d.]+\.\.[+-]?[\d.]+;"
    r" cell-cluster 95% (?P<lo>[+-]?[\d.]+)\.\.(?P<hi>[+-]?[\d.]+)\)")
SEC_RE = re.compile(r"^SECTION (\w+)")

# (section, report label, plot label) - plot labels say what the stations are, not the
# withdrawn re-plan reading (PLAN 8.12)
ARMS = [
    ("W", "B1 mid-corridor adds = THE 8st analog",
     "Midtown W stops (B1)\nW-side panel"),
    ("POOL", "B1 mid-corridor adds = THE 8st analog", "Midtown W stops (B1)\npooled W+R panel"),
    ("R", "B4 R tail (16 stops)", "R stops in Brooklyn (B4)"),
    ("R", "B5 pure add (Borough Hall)", "Borough Hall / Court St (B5)"),
    ("W", "W-removed arm (79, consistency)", "86 St, Sea Beach line"),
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

    handles = [
        Line2D([], [], color=BLUE, lw=2, marker="o", ms=9, mfc=BLUE, mec="white",
               label="2026"),
        Line2D([], [], color=ORANGE, lw=2, marker="o", ms=9, mfc="white",
               mec=ORANGE, mew=2, ls="none", label="2025 (same specification)"),
    ]
    ax.legend(handles=handles, loc="lower left", fontsize=9, frameon=False,
              labelcolor=INK)

    fig.text(0.012, 0.965, "v2 DID estimates are placebo comparisons", fontsize=13,
             color=INK)
    fig.text(0.012, 0.925, "No W/R service changed at these stations in 2025-26 "
             "(analysis/service_continuity.py). Sep-Oct vs Jan-Aug monthly OD;\n"
             "bars = the cell-clustered 95% CIs v2 reported, which understate "
             "station-level uncertainty (viz/placebo_in_space.png).",
             fontsize=9, color=INK2, va="top", linespacing=1.4)
    fig.text(0.012, 0.012,
             "source: data/processed/latent_ml_v2_report.txt (v2 FINAL, 2026-12-01); "
             "correction: PLAN section 8.12",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.84))
    VIZ.mkdir(exist_ok=True)
    fig.savefig(VIZ / "v2_did_forest.png", dpi=DPI, facecolor="white")
    print("wrote viz/v2_did_forest.png", flush=True)


# ---- scenarios welfare ------------------------------------------------------
HEAD_RE = re.compile(
    r"^\s+(?P<scen>[A-G](?:_as|_rs)?)\s+(?P<arch>\w+)\s+(?P<dmin>-?\d+)\s+"
    r"(?P<usd>-?\d+)\s+(?P<stu>-?\d+)\s+(?P<lat>-?\d+)\s+(?P<ann>-?\d+)$")
NET_RE = re.compile(
    r"^\s+(?P<scen>[A-G](?:_as|_rs)?)\s+(?P<riders>-?[\d.]+)\s+(?P<carh>-?\d+)\s+"
    r"(?P<op>-?[\d.]+)\s+(?P<net>-?[\d.]+)\s+(?P<be>\S+)$")
ANNUAL_W = {"sem_wd": 5 / 7 / 3, "break_wd": 5 / 7 / 3, "summer_wd": 5 / 7 / 3,
            "weekend": 2 / 7}


def parse_scenarios() -> tuple:
    """-> ({scen: riders $M/yr}, {scen: (op $M/yr, net $M/yr, break-even)},
    stop penalty s, VoT). Riders = existing riders only (the latent streams
    are not used: PLAN 8.12), annualized (5 x mean weekday + 2 x weekend)/7 x 365."""
    lines = SCEN_REPORT.read_text().splitlines()
    usd, net, stop_s, vot, section = {}, {}, None, None, None
    for line in lines:
        if line.startswith("HEADLINE WELFARE"):
            section = "head"
            m = re.search(r"stop penalty ([\d.]+) s", line)
            stop_s = float(m.group(1)) if m else None
            m = re.search(r"VoT \$([\d.]+)/h", line)
            vot = float(m.group(1)) if m else None
            continue
        if line.startswith("NET OF OPERATING COST"):
            section = "net"
            continue
        if not line.strip():
            if section == "head" and usd:
                section = None
            continue
        if section == "head":
            m = HEAD_RE.match(line)
            if m:
                usd.setdefault(m.group("scen"), {})[m.group("arch")] = int(m.group("usd"))
        elif section == "net":
            m = NET_RE.match(line)
            if m:
                net[m.group("scen")] = (float(m.group("op")), float(m.group("net")),
                                        m.group("be"))
    if stop_s is None or not usd or not net:
        sys.exit("FATAL: scenarios_report.txt lacks the 2026-12-04 sections "
                 "(stop penalty / headline / net of operating cost) - rerun "
                 "src/simulation/run_scenarios.py")
    riders = {}
    for scen, d in usd.items():
        if set(d) != set(ANNUAL_W):
            sys.exit(f"FATAL: headline rows missing for {scen}")
        riders[scen] = sum(d[a] * ANNUAL_W[a] for a in ANNUAL_W) * 365 / 1e6
    return riders, net, stop_s, vot


def money(v: float, nd: int = 1) -> str:
    """+$1.5M / \u2212$7.8M (a real minus sign)."""
    return f"{'+' if v > 0 else '\u2212' if v < 0 else ''}${abs(v):,.{nd}f}M"


def welfare() -> None:
    riders, net, stop_s, vot = parse_scenarios()
    # E_as and E_rs are both exactly zero: one row
    for k in ("E_as", "E_rs"):
        if abs(riders.get(k, 0.0)) > 0.05:
            sys.exit(f"FATAL: {k} is no longer zero - give E two rows")
    riders["E"], net["E"] = 0.0, (0.0, 0.0, "--")
    order = ["A", "B", "C", "D", "E", "F", "G"]
    notes = {
        "A": "baseline (today)",
        "B": "N adds 8 St; R/W keep it",
        "C": "N local to Whitehall; R/W keep 8 St",
        "D": "R/W trains twice as often",
        "E": "NYU shuttle, as-is or every 5 min",
        "F": "R/W stop at 8 St removed (Wolk)",
        "G": "N adds 8 St and R/W drop it",
    }
    vals = [riders[s] for s in order]
    nets = [net[s][1] for s in order]
    span = max(abs(v) for v in vals + [n for n in nets if abs(n) < 60])
    lim = max(4.0, 1.3 * span)
    fig, ax = plt.subplots(figsize=(9.6, 5.8))
    fig.patch.set_facecolor("white")
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.axvline(0, color=BASE, lw=1.2)
    for i, s in enumerate(order):
        y = len(order) - i
        v, (op, nv, be) = riders[s], net[s]
        if abs(v) >= 0.05:
            ax.barh(y, v, height=0.36, color=BLUE if v > 0 else RED, zorder=3)
        ax.text(v + (0.012 * lim if v >= 0 else -0.012 * lim), y + 0.30,
                money(v) if abs(v) >= 0.05 else "$0", va="center",
                ha="left" if v >= 0 else "right", fontsize=9, color=INK,
                fontweight="bold")
        if abs(op) < 0.05:
            continue
        if abs(nv) <= lim:  # net of operating cost: the diamond
            ax.plot([nv], [y], marker="D", ms=8, mfc=INK, mec="white", mew=1.5,
                    zorder=5)
            ax.text(nv, y - 0.36, f"net {money(nv)}", va="center", ha="center",
                    fontsize=8.5, color=INK2)
        else:  # off scale (D): arrow at the edge + the number
            edge = -lim if nv < 0 else lim
            ax.annotate("", xy=(edge, y), xytext=(edge + (0.16 if nv < 0 else -0.16) * lim, y),
                        arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.6),
                        zorder=5)
            ax.text(edge + (0.18 if nv < 0 else -0.18) * lim, y - 0.36,
                    f"net {money(nv, 0)} (operating cost ${op:,.0f}M/yr)",
                    va="center", ha="left" if nv < 0 else "right",
                    fontsize=8.5, color=INK, parse_math=False)
    ax.set_yticks([len(order) - i for i in range(len(order))])
    ax.set_yticklabels([f"{s}  -  {notes[s]}" for s in order], fontsize=10, color=INK)
    ax.set_ylim(0.4, len(order) + 0.7)
    ax.set_xlim(-lim, lim)
    ticks = [t for t in range(-int(lim), int(lim) + 1) if t % (5 if lim > 12 else 2) == 0]
    ax.set_xticks(ticks)
    ax.set_xticklabels([money(t, 0) if t else "$0" for t in ticks], fontsize=9,
                       color=INK2)
    ax.tick_params(length=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    handles = [
        Patch(facecolor=BLUE, label="riders' time saved"),
        Patch(facecolor=RED, label="riders' time lost"),
        Line2D([], [], marker="D", ms=8, mfc=INK, mec="white", ls="none",
               label="net of operating cost"),
    ]
    ax.legend(handles=handles, loc="lower right", fontsize=9, frameon=False,
              labelcolor=INK)
    ax.set_title("Scenarios A-G: value to existing riders and net of operating cost, $M/yr",
                 fontsize=12.5, color=INK, pad=18, loc="left")
    ax.text(0, 1.02, f"first-train waits, one measured stop penalty ({stop_s:.0f} s), "
            f"VoT ${vot:.0f}/h; induced demand not estimated", fontsize=9.5,
            color=INK2, transform=ax.transAxes)
    fig.text(0.012, 0.012,
             "source: reports/scenarios_report.txt; operating cost = car-hours x $295.07 "
             "(NTD 2024, MTA NYCT heavy rail, fully allocated), 10-car trains",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(VIZ / "scenarios_welfare.png", dpi=DPI, facecolor="white")
    print("wrote viz/scenarios_welfare.png", flush=True)


if __name__ == "__main__":
    forest()
    welfare()
