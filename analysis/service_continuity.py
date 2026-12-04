#!/usr/bin/env python
"""Did the "mid-2026 Broadway re-plan" change W/R service at Act Two's treated stations?

Act Two's v2 DID (src/analysis/latent_ml_v2.py) treats a set of OD complexes as having
GAINED W or R service in a July-2026 re-plan (B1 midtown W stops, B2/B3 W corridor and
Astoria, B4/B5 the R's Brooklyn stops incl. Court St) and complex 79 (86 St, Sea Beach
line) as having LOST W service. This script checks that premise month by month in ONE
consistent source, the MTA's published schedules:

    MTA Subway Schedules: 2025 (q9nv-uegs) and 2026 (g8es-h7gb), data.ny.gov
    -> scheduled calls per month by the route at the station's GTFS stop

and, when a local GTFS feed is present, which service calendar the W/R trips run on.

Finding (2026-12-04 snapshot): every station kept the same W/R service in every month of
2025 and of 2026 through August (the last full month published) - no service was added at
the "treated" stations and the W never stopped running to 86 St (Gravesend). In the local
Oct-2026 regular GTFS, all weekday W and R trips (including the W's rush-hour Gravesend /
Bay Pkwy trips and the 45-stop R) sit on ONE weekday calendar valid 2026-05-26..2026-10-31,
i.e. they were already scheduled before the claimed mid-July change. See PLAN section 8.12.

Modes
  (default)      live: ~1 small GROUP BY query per station-year against the Socrata API;
                 rewrites the committed snapshot (analysis/service_continuity_snapshot.csv)
  --snapshot     offline: read the committed snapshot instead of the API
  --all          live only: also check every other v2 anchor (report table only)
  --gtfs DIR     GTFS feed to summarize (default data/raw/gtfs_subway when present;
                 pass --gtfs none to skip)

Outputs
  reports/service_continuity_report.txt   (gitignored; reproducible)
  viz/service_continuity.png              (committed)

Run:  ./.venv/bin/python analysis/service_continuity.py            # live
      ./.venv/bin/python analysis/service_continuity.py --snapshot # offline
Optional: export SOCRATA_APP_TOKEN=... to raise the API rate limit. If urllib fails
certificate verification inside a sandbox, see DATA_DICTIONARY latent-ML gotcha #17.
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "analysis" / "service_continuity_snapshot.csv"
REPORT = ROOT / "reports" / "service_continuity_report.txt"
FIG = ROOT / "viz" / "service_continuity.png"
GTFS_DEFAULT = ROOT / "data" / "raw" / "gtfs_subway"

API = "https://data.ny.gov/resource/{ds}.json"
DATASETS = {2025: "q9nv-uegs", 2026: "g8es-h7gb"}       # MTA Subway Schedules 2025 / 2026
CLAIMED_CHANGE = date(2026, 7, 16)                      # latent_ml_v2: "eff. ~2026-07/16"
DID_POST = ("2026-09", "2026-10")                       # the v2 main-spec post months

# Representative stations, one or more per v2 bucket: (bucket, OD complex, route, GTFS stop, name)
STATIONS = [
    ("B1", 611, "W", "R16", "Times Sq-42 St"),
    ("B1", 607, "W", "R17", "34 St-Herald Sq"),
    ("B1", 613, "W", "R11", "Lexington Av/59 St"),
    ("B2", 9, "W", "R14", "57 St-7 Av"),
    ("B3", 1, "W", "R01", "Astoria-Ditmars Blvd"),
    ("removed", 79, "W", "N10", "86 St (Sea Beach line, Gravesend)"),
    ("B5", 620, "R", "R28", "Court St (Borough Hall)"),
    ("B4", 608, "R", "R33", "4 Av-9 St"),
    ("B4", 32, "R", "R36", "36 St"),
    ("B4", 39, "R", "R45", "Bay Ridge-95 St"),
]
# Every other v2 anchor with a W/R treatment label (live --all only; report table only)
OTHER_ANCHORS = [
    ("B3", 2, "W", "R03", "Astoria Blvd"),
    ("B2", 4, "W", "R05", "Broadway"),
    ("B2", 5, "W", "R06", "36 Av"),
    ("B2", 6, "W", "R08", "39 Av-Dutch Kills"),
    ("B2", 8, "W", "R13", "5 Av/59 St"),
    ("B2", 10, "W", "R15", "49 St"),
    ("B2", 13, "W", "R18", "28 St"),
    ("B2", 14, "W", "R19", "23 St"),
    ("B4", 636, "R", "R29", "Jay St-MetroTech"),
    ("B4", 26, "R", "R30", "DeKalb Av"),
    ("B4", 617, "R", "R31", "Atlantic Av-Barclays Ctr"),
    ("B4", 28, "R", "R32", "Union St"),
    ("B4", 30, "R", "R34", "Prospect Av"),
    ("B4", 31, "R", "R35", "25 St"),
    ("B4", 33, "R", "R39", "45 St"),
    ("B4", 34, "R", "R40", "53 St"),
    ("B4", 35, "R", "R41", "59 St"),
    ("B4", 36, "R", "R42", "Bay Ridge Av"),
    ("B4", 37, "R", "R43", "77 St"),
    ("B4", 38, "R", "R44", "86 St (4 Av line)"),
]
BUCKET_LABEL = {
    "B1": "B1 midtown W stops (the '8 St analog')",
    "B2": "B2 W corridor",
    "B3": "B3 W Astoria end",
    "removed": "'removed' W terminus",
    "B4": "B4 R Brooklyn tail",
    "B5": "B5 'pure add' Court St",
}


# --------------------------------------------------------------------------- API
def _ssl_context() -> ssl.SSLContext:
    try:  # certifi's CA bundle works inside TLS-filtering sandboxes (dictionary gotcha #17)
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def soql(ds: str, params: dict, retries: int = 4) -> list:
    url = API.format(ds=ds) + "?" + urllib.parse.urlencode(params)
    headers = {"User-Agent": "8th-street-service-continuity/1.0"}
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if token:
        headers["X-App-Token"] = token
    ctx = _ssl_context()
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=150, context=ctx) as resp:
                return json.load(resp)
        except Exception as exc:  # cold starts on the 84M-row datasets take 45-90 s
            if attempt == retries:
                raise RuntimeError(f"Socrata query failed after {retries} tries: {url}") from exc
            time.sleep(10 * attempt)
    return []


def monthly_calls(ds: str, route: str, stop: str) -> dict:
    rows = soql(ds, {"$select": "date_trunc_ym(service_date) as m, count(*) as n",
                     "$where": f"trip_line='{route}' AND gtfs_stop_id='{stop}'",
                     "$group": "m", "$order": "m"})
    return {r["m"][:7]: int(r["n"]) for r in rows}


def dataset_last_date(ds: str) -> str:
    return soql(ds, {"$select": "max(service_date) as last"})[0]["last"][:10]


def fetch_live(stations: list) -> pd.DataFrame:
    retrieved = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = []
    for year, ds in DATASETS.items():
        last = dataset_last_date(ds)
        print(f"  {ds}: service dates through {last}", flush=True)
        for bucket, cx, route, stop, name in stations:
            got = monthly_calls(ds, route, stop)
            for ym, n in sorted(got.items()):
                if ym.startswith(str(year)):
                    out.append(dict(dataset=ds, year=year, month=ym, route=route, gtfs_stop_id=stop,
                                    complex_id=cx, station=name, bucket=bucket, scheduled_calls=n,
                                    dataset_last_date=last, retrieved=retrieved))
            print(f"    {route} @ {stop:4s} {name:34s} {sum(got.values()):>9,} calls", flush=True)
    return pd.DataFrame(out)


# ---------------------------------------------------------------------- analysis
def full_months(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (station, calendar month) for every month a dataset fully covers; a
    month with no scheduled call appears as 0 (a missing month IS the signal)."""
    keys = ["bucket", "complex_id", "route", "gtfs_stop_id", "station"]
    rows = []
    for (year, ds), g in df.groupby(["year", "dataset"]):
        last = date.fromisoformat(str(g["dataset_last_date"].iloc[0]))
        for m in range(1, 13):
            mend = date(int(year), m, calendar.monthrange(int(year), m)[1])
            if mend > last:
                break
            ym = f"{int(year)}-{m:02d}"
            for st, gs in g.groupby(keys):
                hit = gs.loc[gs["month"] == ym, "scheduled_calls"]
                calls = int(hit.iloc[0]) if len(hit) else 0
                rows.append(dict(zip(keys, st), year=int(year), month=ym, calls=calls,
                                 per_day=calls / calendar.monthrange(int(year), m)[1]))
    return pd.DataFrame(rows)


def station_table(fm: pd.DataFrame) -> pd.DataFrame:
    def mean_pd(g, months):
        v = g.loc[g["month"].isin(months), "per_day"]
        return float(v.mean()) if len(v) else float("nan")

    pre26 = [f"2026-{m:02d}" for m in range(1, 7)]
    out = []
    for (bucket, cx, route, stop, name), g in fm.groupby(
            ["bucket", "complex_id", "route", "gtfs_stop_id", "station"]):
        n_months = len(g)
        served = int((g["calls"] > 0).sum())
        out.append(dict(bucket=bucket, complex_id=cx, route=route, stop=stop, station=name,
                        months=n_months, months_served=served,
                        per_day_2025=mean_pd(g, [f"2025-{m:02d}" for m in range(1, 13)]),
                        per_day_2026_jan_jun=mean_pd(g, pre26),
                        per_day_2026_jul=mean_pd(g, ["2026-07"]),
                        per_day_2026_aug=mean_pd(g, ["2026-08"])))
    t = pd.DataFrame(out)
    order = {b: i for i, b in enumerate(["B1", "B2", "B3", "removed", "B5", "B4"])}
    return t.sort_values(["bucket", "stop"], key=lambda s: s.map(order) if s.name == "bucket" else s)


# ------------------------------------------------------------------------- GTFS
def gtfs_summary(gtfs_dir: Path, stops: list) -> list:
    """Which calendar the W/R trips run on and what share of them call each stop."""
    lines = []
    cal = pd.read_csv(gtfs_dir / "calendar.txt", dtype=str)
    trips = pd.read_csv(gtfs_dir / "trips.txt", dtype=str)
    st = pd.read_csv(gtfs_dir / "stop_times.txt", dtype=str, usecols=["trip_id", "stop_id"])
    st["base"] = st["stop_id"].str.replace(r"[NS]$", "", regex=True)
    valid = {r.service_id: f"{r.start_date[:4]}-{r.start_date[4:6]}-{r.start_date[6:]}.."
                           f"{r.end_date[:4]}-{r.end_date[4:6]}-{r.end_date[6:]}"
             for r in cal.itertuples()}
    lines.append(f"GTFS feed: {gtfs_dir}")
    for route in ("W", "R"):
        t = trips[trips["route_id"] == route]
        calls = st[st["trip_id"].isin(t["trip_id"])].groupby("trip_id")["base"].agg(set)
        for sid, g in t.groupby("service_id"):
            sets = calls.reindex(g["trip_id"]).dropna()
            if not len(sets):
                continue
            nstops = sets.map(len).value_counts().sort_index().to_dict()
            lines.append(f"  {route} {sid:<28s} valid {valid.get(sid, '?'):<22s} {len(sets):>4} trips; "
                         f"stops/trip {nstops}")
            share = {s: f"{100 * sets.map(lambda x, s=s: s in x).mean():.1f}%" for s in stops[route]}
            lines.append(f"      share of these trips calling: {share}")
    return lines


# ------------------------------------------------------------------------- chart
def chart(fm: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    INK, INK2, GRID, BASE, WASH = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#efefef"
    SERIES = ["#257de0", "#f47230", "#00b894"]   # validated slots 1-3 (all-pairs, light)
    panels = [
        ("Midtown W stops (B1, the '8 St analog')", "W", ["R16", "R11"]),
        ("W at Astoria-Ditmars Blvd (B3)", "W", ["R01"]),
        ("W trips to 86 St Gravesend (the 'removed' terminus)", "W", ["N10"]),
        ("R stops in Brooklyn (B4 tail, B5 Court St)", "R", ["R28", "R33", "R45"]),
    ]
    short = {"R16": "Times Sq-42 St", "R11": "Lexington Av/59 St", "R01": "Astoria-Ditmars",
             "N10": "86 St (Gravesend)", "R28": "Court St", "R33": "4 Av-9 St",
             "R45": "Bay Ridge-95 St"}
    fm = fm.copy()
    fm["t"] = pd.to_datetime(fm["month"] + "-15")
    x0, x1 = pd.Timestamp("2024-12-20"), pd.Timestamp("2026-11-10")
    claimed = pd.Timestamp(CLAIMED_CHANGE)
    post0, post1 = pd.Timestamp(DID_POST[0] + "-01"), pd.Timestamp("2026-10-31")

    fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.2), sharex=True)
    fig.patch.set_facecolor("white")
    for ax, (title, route, stops) in zip(axes.flat, panels):
        ax.axvspan(post0, post1, color=WASH, zorder=0, lw=0)
        ax.axvline(claimed, color=INK2, lw=1.0, zorder=1)
        ymax = 0.0
        for i, s in enumerate(stops):
            g = fm[(fm["gtfs_stop_id"] == s) & (fm["route"] == route)].sort_values("t")
            ymax = max(ymax, float(g["per_day"].max()))
            ax.plot(g["t"], g["per_day"], color=SERIES[i], lw=2, solid_joinstyle="round",
                    solid_capstyle="round", zorder=3)
            last = g.iloc[-1]
            ax.plot([last["t"]], [last["per_day"]], "o", ms=7, color=SERIES[i],
                    mec="white", mew=2, zorder=4)
        ax.set_ylim(0, ymax * 1.55)
        # direct labels (text in ink; a short line key carries the colour)
        for i, s in enumerate(stops):
            ylab = ymax * (1.45 - 0.12 * i)
            ax.plot([pd.Timestamp("2025-01-05"), pd.Timestamp("2025-02-10")], [ylab, ylab],
                    color=SERIES[i], lw=2, solid_capstyle="round")
            ax.text(pd.Timestamp("2025-02-20"), ylab, short[s], va="center", fontsize=9, color=INK)
        ax.set_title(title, loc="left", fontsize=10.5, color=INK, pad=6)
        ax.yaxis.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.spines["bottom"].set_color(BASE)
        ax.tick_params(length=0, labelsize=8.5, colors=INK2)
        ax.set_xlim(x0, x1)
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    for ax in axes[:, 0]:
        ax.set_ylabel("scheduled stops per day", fontsize=9, color=INK2)
    top = axes[0, 0]
    yt = top.get_ylim()[1]
    top.text(claimed - pd.Timedelta(days=6), yt * 0.97, "claimed\nre-plan", ha="right",
             va="top", fontsize=8, color=INK2)
    top.text(post0 + pd.Timedelta(days=4), yt * 0.97, "DID 'post'\nmonths\n(not yet\npublished)",
             ha="left", va="top", fontsize=7.5, color=INK2)
    fig.text(0.012, 0.975, "W and R service at Act Two's 'treated' stations did not change",
             fontsize=13.5, color=INK, va="top")
    fig.text(0.012, 0.935, "Monthly scheduled stops per day, MTA Subway Schedules 2025 + 2026 "
             "(published through 2026-09-03; the partial September is dropped).\n"
             "34 St-Herald Sq and 57 St-7 Av match Times Sq month for month. August 2026, the last "
             "full month, has fewer W trips - a reduction, not added service.",
             fontsize=8.8, color=INK2, va="top", linespacing=1.4)
    fig.text(0.012, 0.012, "Source: data.ny.gov q9nv-uegs / g8es-h7gb; analysis/service_continuity.py "
             "(snapshot: analysis/service_continuity_snapshot.csv)", fontsize=7.8, color=INK2)
    fig.tight_layout(rect=(0, 0.035, 1, 0.885))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


# -------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--snapshot", action="store_true", help="offline: use the committed snapshot")
    ap.add_argument("--all", action="store_true", help="live: also check every other v2 anchor")
    ap.add_argument("--gtfs", default=None, help="GTFS dir (default data/raw/gtfs_subway; 'none' skips)")
    args = ap.parse_args()

    if args.snapshot:
        df = pd.read_csv(SNAPSHOT)
        source = f"snapshot {SNAPSHOT.relative_to(ROOT)} (retrieved {df['retrieved'].iloc[0]})"
        df_all = df
    else:
        print("== live: MTA Subway Schedules (data.ny.gov) ==", flush=True)
        df = fetch_live(STATIONS)
        df.to_csv(SNAPSHOT, index=False)
        source = f"live API, snapshot rewritten -> {SNAPSHOT.relative_to(ROOT)}"
        df_all = pd.concat([df, fetch_live(OTHER_ANCHORS)], ignore_index=True) if args.all else df

    fm = full_months(df_all)
    tab = station_table(fm)
    rep = [f"Service-continuity check for the Act Two 'treated' stations - {source}",
           f"claimed re-plan date: {CLAIMED_CHANGE} (latent_ml_v2); DID post months {', '.join(DID_POST)}",
           f"full months covered: {fm['month'].min()} .. {fm['month'].max()} "
           "(a month with no scheduled call counts as 0)", ""]
    fmt = tab.copy()
    for c in ("per_day_2025", "per_day_2026_jan_jun", "per_day_2026_jul", "per_day_2026_aug"):
        fmt[c] = fmt[c].map(lambda v: f"{v:7.1f}")
    fmt["bucket"] = fmt["bucket"].map(lambda b: BUCKET_LABEL.get(b, b))
    rep.append(fmt.to_string(index=False))
    gaps = tab[tab["months_served"] < tab["months"]]
    rep.append("")
    if len(gaps):
        rep.append("MONTHS WITHOUT SERVICE (investigate):")
        rep.append(gaps.to_string(index=False))
    else:
        rep.append("VERDICT: every station was served by its route in EVERY full month of 2025 and 2026 -")
        rep.append("no W/R service was added at the 'treated' stations and the W kept serving 86 St (Gravesend).")
        rep.append("The v2 DID compares stations whose W/R service did not change (placebo comparisons).")
    gdir = GTFS_DEFAULT if args.gtfs is None else (None if args.gtfs == "none" else Path(args.gtfs))
    if gdir is not None and (gdir / "trips.txt").exists():
        stops = {"W": ["R16", "R11", "R01", "N10", "N07"], "R": ["R28", "R33", "R45"]}
        rep += [""] + gtfs_summary(gdir, stops)
        rep.append("  (one weekday calendar starting 2026-05-26 => these patterns predate the claimed "
                   f"{CLAIMED_CHANGE} change)")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(rep) + "\n")
    print("\n".join(rep))
    chart(fm[fm["gtfs_stop_id"].isin([s[3] for s in STATIONS])], FIG)
    print(f"\nwrote {REPORT.relative_to(ROOT)} and {FIG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
