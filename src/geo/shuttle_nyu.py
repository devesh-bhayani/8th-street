#!/usr/bin/env python
"""
NYU shuttle — headways, waits, and the intervention-E baseline.

Reads the 4 published schedule sheets (data/raw/shuttle/, pulled by
src/ingest/pull_nyu_shuttle.py) plus the Phase-1 walkshed building table,
and answers the side-quest question:

    Is the existing campus shuttle a viable substitute for the subway on the
    campus <-> 14 St axis — i.e., is the owner's "~10-min shuttle wait" real?

Sheet format (all 4): one row per trip; columns = stops in circuit order;
cells = the scheduled time the bus is at that stop ("7:05 AM"); "-" / blank =
the trip doesn't touch that stop (half-loop trips). Header = first row whose
first cell starts with "715 Broadway". Section-label rows ("AM Schedule" …)
and note rows are skipped. The Friday sheet has one row listed out of
chronological order — harmless (events are sorted on their parsed times).
The "715 Broadway Departure" and "715 Broadway Arrival" columns are merged
into one stop group (both are bus events at the hub); the loop departure /
arrival are the FIRST / LAST *HUB* columns (3 of the 4 sheets end in a
'*Internal Use Only' column, so the sheet's last column is NOT the arrival).

Computed, per day class (e_mthu / e_fri / w / e_summer):
  * per-stop event census + headways (median/max) for the stops that matter:
      715 Broadway (hub) · 14th & Irving Place (EB+WB) · 14th & 3rd Ave · 1st & 17th St
  * wait distribution for a rider arriving at a uniformly random minute within
    the service window (median / p75 / p90 / max) + an hourly profile
  * ride times (715B -> 14th & Irving; full-loop duration)
  * Silver Center door-to-door table vs the Phase-1 walk options

Outputs:
  data/processed/shuttle_report.txt
  data/processed/shuttle_events.csv     (long: day class, stop, minute, clock, trip, section)
  data/processed/shuttle_headways.csv   (day class, stop, hour-or-overall, events, wait stats)

Run: ./.venv/bin/python src/geo/shuttle_nyu.py
"""
from __future__ import annotations

import csv
import os
import re
import time
from datetime import datetime

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW_SHUTTLE = os.path.join(PROJECT, "data", "raw", "shuttle")
PROCESSED = os.path.join(PROJECT, "data", "processed")

DAY_CLASSES = {
    "route_e_mthu_schedule.csv": "Route E (Mon-Thu)",
    "route_e_fri_schedule.csv": "Route E (Fri)",
    "route_w_schedule.csv": "Route W (Sat-Sun)",
    "route_e_summer_schedule.csv": "Route E (summer)",
}

FOCUS_STOPS = ["715 Broadway (hub)", "14th & Irving Place", "14th & 3rd Ave", "1st & 17th St"]

T_RE = re.compile(r"(\d{1,2}):(\d{2})\s*(AM|PM)", re.IGNORECASE)


def parse_time(raw: str) -> int | None:
    """'7:05 AM' -> 425 (minutes since midnight); '-' / blank / junk -> None."""
    raw = (raw or "").strip()
    if raw in ("", "-", "–", "—"):
        return None
    m = T_RE.search(raw)
    if not m:
        return None
    h, mnt = int(m.group(1)), int(m.group(2))
    ap = m.group(3).upper()
    if ap == "PM" and h != 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    return h * 60 + mnt


def norm_stop(name: str) -> str:
    s = (name or "").lower()
    if "715 broadway" in s:
        return "715 Broadway (hub)"
    if "irving" in s:
        return "14th & Irving Place"
    if "3rd" in s and "14th" in s:
        return "14th & 3rd Ave"
    if "17th" in s and "1st" in s:
        return "1st & 17th St"
    return name.strip()


def clock(minutes: int) -> str:
    h, m = divmod(int(minutes), 60)
    return f"{h % 12 or 12}:{m:02d}{'pm' if h >= 12 else 'am'}"


def parse_sheet(path: str) -> dict:
    """One sheet -> {'stops', 'groups', 'trips', 'dq'}.

    Each trip: {'col_times': [int|None per column], 'first_dep', 'last_arr',
                'section', 'half_loop'} — col_times keeps the two merged hub
    columns (departure / arrival) distinct by position.
    """
    with open(path, newline="") as f:
        rows = [r for r in csv.reader(f)]
    header_i = None
    for i, r in enumerate(rows):
        if r and r[0].strip().lower().startswith("715 broadway"):
            header_i = i
            break
    if header_i is None:
        raise ValueError(f"{path}: no header row found (first cell '715 Broadway')")
    stops = [c.strip() for c in rows[header_i]]
    groups = [norm_stop(s) for s in stops]
    # 715 Broadway appears twice (departure + arrival). Three of the four sheets
    # end in a '*Internal Use Only' column, so the arrival column is the LAST
    # HUB column, not the last column of the sheet.
    hub_idx = [j for j, g in enumerate(groups) if g == "715 Broadway (hub)"]
    dep_i, arr_i = (hub_idx[0], hub_idx[-1]) if hub_idx else (0, len(groups) - 1)

    trips: list[dict] = []
    section = ""
    dq = {"note_rows": 0, "section_rows": 0, "unparsed_rows": 0,
          "nonmonotonic": 0, "out_of_order_rows": 0, "half_loops": 0}
    last_dep = None
    for r in rows[header_i + 1:]:
        cells = [c.strip() for c in r]
        nonempty = [c for c in cells if c != ""]
        if not nonempty:
            continue
        if len(nonempty) == 1 and len(cells) > 3:
            section = nonempty[0]                 # "AM Schedule" / "PM Schedule" …
            dq["section_rows"] += 1
            continue
        joined = " ".join(cells).lower()
        if len(nonempty) == 1 or not any(T_RE.search(c) for c in cells):
            dq["note_rows" if ("update" in joined or "in effect" in joined) else "unparsed_rows"] += 1
            continue
        col_times = [parse_time(cells[j]) if j < len(cells) else None for j in range(len(groups))]
        if all(t is None for t in col_times):
            dq["unparsed_rows"] += 1
            continue
        flat = [t for t in col_times if t is not None]
        if any(b < a for a, b in zip(flat, flat[1:])):
            dq["nonmonotonic"] += 1
        first_dep, last_arr = col_times[dep_i], col_times[arr_i]
        if first_dep is None:
            dq["half_loops"] += 1
        elif last_dep is not None and first_dep < last_dep:
            dq["out_of_order_rows"] += 1
        if first_dep is not None:
            last_dep = first_dep
        trips.append({"col_times": col_times, "first_dep": first_dep,
                      "last_arr": last_arr, "section": section})
    return {"stops": stops, "groups": groups, "trips": trips, "dq": dq}


def trip_times(trip: dict, groups: list, group: str) -> list[int]:
    """All times a trip has at a normalized stop group (can be >1: hub dep/arr)."""
    return [t for g, t in zip(groups, trip["col_times"]) if g == group and t is not None]


def wait_stats(times) -> dict | None:
    """Waits for a rider arriving at a uniformly random minute within the service window."""
    t = sorted({int(x) for x in times})
    if len(t) < 2:
        return None
    waits, i = [], 0
    for a in range(t[0], t[-1] + 1):
        while i < len(t) and t[i] < a:
            i += 1
        if i >= len(t):
            break
        waits.append(t[i] - a)
    waits = np.array(waits)
    gaps = np.diff(t)
    return {
        "n_events": len(t), "first": t[0], "last": t[-1],
        "headway_median": float(np.median(gaps)), "headway_max": float(gaps.max()),
        "wait_median": float(np.median(waits)), "wait_p75": float(np.percentile(waits, 75)),
        "wait_p90": float(np.percentile(waits, 90)), "wait_max": float(waits.max()),
    }


def hourly_waits(times):
    t = sorted({int(x) for x in times})
    if not t:
        return []
    rows = []
    for hour in range(t[0] // 60, t[-1] // 60 + 1):
        a0, a1 = max(t[0], hour * 60), min(t[-1], hour * 60 + 59)
        if a0 > a1:
            continue
        waits, i = [], 0
        for a in range(a0, a1 + 1):
            while i < len(t) and t[i] < a:
                i += 1
            if i >= len(t):
                break
            waits.append(t[i] - a)
        rows.append({
            "hour": hour, "events": sum(1 for x in t if hour * 60 <= x <= hour * 60 + 59),
            "wait_median": float(np.median(waits)), "wait_p90": float(np.percentile(waits, 90)),
            "wait_max": float(max(waits)),
        })
    return rows


def main() -> None:
    t0 = time.time()
    day_data = {}
    for fname, label in DAY_CLASSES.items():
        path = os.path.join(RAW_SHUTTLE, fname)
        if not os.path.exists(path):
            raise SystemExit(f"missing {path} — run src/ingest/pull_nyu_shuttle.py first")
        day_data[fname] = parse_sheet(path)
        trip_groups = day_data[fname]["groups"]
        print(f"[parsed] {label}: {len(day_data[fname]['trips'])} trips, dq {day_data[fname]['dq']}")

    os.makedirs(PROCESSED, exist_ok=True)

    # ---- events (long form) + wait stats per day class x focus stop
    events_rows, stats = [], {}
    for fname, label in DAY_CLASSES.items():
        trip_groups = day_data[fname]["groups"]
        per_stop: dict[str, list] = {}
        for k, trip in enumerate(day_data[fname]["trips"]):
            for g, t in zip(trip_groups, trip["col_times"]):
                if t is None:
                    continue
                per_stop.setdefault(g, []).append(t)
                if g in FOCUS_STOPS:
                    events_rows.append({
                        "day_class": label, "stop": g, "minute": t, "clock": clock(t),
                        "trip": k, "section": trip["section"],
                    })
        for stop in FOCUS_STOPS:
            if stop in per_stop:
                stats[(label, stop)] = wait_stats(per_stop[stop])

    # hourly waits for the two decision stops
    hourly = {}
    for fname, label in DAY_CLASSES.items():
        trip_groups = day_data[fname]["groups"]
        per_stop: dict[str, list] = {}
        for trip in day_data[fname]["trips"]:
            for g, t in zip(trip_groups, trip["col_times"]):
                if t is not None:
                    per_stop.setdefault(g, []).append(t)
        for stop in ("715 Broadway (hub)", "14th & Irving Place"):
            if stop in per_stop:
                hourly[(label, stop)] = hourly_waits(per_stop[stop])

    # ride times from full loops: 715B dep -> 14th & Irving (first crossing), and loop duration
    rides = {}
    for fname, label in DAY_CLASSES.items():
        trip_groups = day_data[fname]["groups"]
        legs, loops = [], []
        for trip in day_data[fname]["trips"]:
            dep, arr = trip["first_dep"], trip["last_arr"]
            if dep is None:
                continue
            if arr is not None and arr >= dep:
                loops.append(arr - dep)
            irv = [t for t in trip_times(trip, day_data[fname]["groups"], "14th & Irving Place") if t >= dep]
            if irv:
                legs.append(min(irv) - dep)
        rides[label] = {
            "n_full_loops": len(loops),
            "loop_min": float(np.median(loops)) if loops else None,
            "hub_to_14th_irving_min": float(np.median(legs)) if legs else None,
        }

    # ---- Silver Center (the owner's building) from the Phase-1 walkshed
    silver = None
    bld_csv = os.path.join(PROCESSED, "walkshed_buildings.csv")
    if os.path.exists(bld_csv):
        b = pd.read_csv(bld_csv)
        row = b[b["name"].astype(str).str.contains("Silver Center", case=False, na=False)]
        if len(row):
            silver = row.iloc[0]

    # ================= report =================
    out = []
    A = out.append
    A("=" * 78)
    A("SHUTTLE SIDE-QUEST — the NYU campus shuttle (intervention-E baseline)")
    A(f"generated {datetime.now():%Y-%m-%d %H:%M} (runtime {time.time() - t0:.1f} s)")
    A("=" * 78)
    A("")
    A("SOURCES")
    A("  * nyu.edu University Transportation pages (pulled 2026-10-24): routes, designated stops,")
    A("    service dates. 4 published Google Sheets, 'Academic Year 2026-2027 (in effect 9/2/26)'.")
    A("  * SCHEDULE = source of record. The live map (nyu.passiogo.com) is a JS app whose")
    A("    Firebase backend was dead in session 8 — measured waits could only be WORSE.")
    A("  * Route E circuit (full loop ~39 min): 715 Broadway -> 14th&Irving(EB) -> 14th&3rd ->")
    A("    1st&17th -> 1st&24th -> 1st&26th -> Langone -> Lex&31st -> Gramercy -> 3rd&17th ->")
    A("    14th&Irving(WB) -> 715 Broadway. 14 St-side stops exist ONLY on E (wkdays) + W (wknds).")
    A("  * Season: term = 7am-midnight; Fall 2026 runs 9/2 -> 12/22; winter break = NO service")
    A("    (12/23 -> 1/18); summer = limited Route E Mon-Fri only; other routes suspended.")
    A("")
    A("HEADWAYS & WAITS — published schedule; wait = time until next bus for a rider")
    A("arriving at a uniformly random minute within the service window (minutes)")
    A("")
    A(f"  {'day class':<22} {'stop':<20} {'events':>6} {'window':<17} {'med wait':>8} {'p90':>6} {'max':>5} {'max gap':>8}")
    A("  " + "-" * 96)
    for fname, label in DAY_CLASSES.items():
        for stop in FOCUS_STOPS:
            s = stats.get((label, stop))
            if not s:
                continue
            A(f"  {label:<22} {stop:<20} {s['n_events']:>6} "
              f"{clock(s['first'])} .. {clock(s['last']):<11} {s['wait_median']:>7.1f} "
              f"{s['wait_p90']:>6.1f} {s['wait_max']:>5.0f} {s['headway_max']:>7.0f}m")
    A("")
    A("  (hub events = union of loop departures + arrivals; 14th&Irving EB+WB merged)")
    A("")
    A("HOURLY — 715 Broadway hub (the campus-side end; 3.4-min walk from the Silver Center)")
    A("")
    for fname, label in DAY_CLASSES.items():
        h = hourly.get((label, "715 Broadway (hub)"))
        if not h:
            continue
        A("  " + label + ": " + " ".join(
            f"{r['hour'] % 12 or 12}{'a' if r['hour'] < 12 else 'p'}:{r['wait_median']:3.0f}/{r['wait_p90']:3.0f}"
            for r in h))
    A("    (hour: median wait / p90 wait, minutes, for an arrival at that hour)")
    A("")
    A("RIDE TIMES (median across full loops, from the published times)")
    A("")
    for fname, label in DAY_CLASSES.items():
        r = rides[label]
        loop = f"{r['loop_min']:.0f} min" if r["loop_min"] else "n/a"
        leg = f"{r['hub_to_14th_irving_min']:.0f} min" if r["hub_to_14th_irving_min"] else "n/a"
        A(f"  {label:<22} full loop {loop:>12} · 715B -> 14th&Irving {leg:>10}  ({r['n_full_loops']} loops)")
    A("")
    if silver is not None:
        A("DOOR-TO-DOOR — the Silver Center (your building) to 14th St, Route E (Mon-Thu, academic year)")
        A("")
        A(f"  Phase-1 walks from the Silver Center: 8 St {silver['t_8st']:.1f} · hub(715B) {silver['t_hub']:.1f} · "
          f"W 4 St {silver['t_w4']:.1f} · 14 St {silver['t_u14']:.1f} min   (gap class {silver['gap_class']})")
        ride_h = rides.get("Route E (Mon-Thu)", {}).get("hub_to_14th_irving_min") or 5.0
        hub_wait = hourly.get(("Route E (Mon-Thu)", "715 Broadway (hub)"))
        A("")
        A(f"  {'hour':<8} {'walk':>6} {'wait med/p90':>14} {'ride':>6} {'door-door med/p90':>19}")
        if hub_wait:
            for r in hub_wait:
                wmed, wp90 = r["wait_median"], r["wait_p90"]
                A(f"  {clock(r['hour'] * 60):<8} {silver['t_hub']:>5.1f}m {wmed:>6.0f}/{wp90:<6.0f} "
                  f"{ride_h:>5.0f}m {silver['t_hub'] + wmed + ride_h:>9.1f}/{silver['t_hub'] + wp90 + ride_h:<9.1f}")
        A("")
        A(f"  vs the walk alternatives (Phase 1, same building): 8 St {silver['t_8st']:.1f} min · "
          f"W 4 St {silver['t_w4']:.1f} min · 14 St {silver['t_u14']:.1f} min — plus the subway wait.")
        A("  Note: the 14 St-side shuttle stops (14th&Irving / 3rd / 1st) are 2-4 blocks EAST of the")
        A("  14 St–Union Sq subway (Broadway & 14th) — an extra ~2-3 min walk toward the station.")
    A("")
    A("ANSWER TO THE '~10-MIN SHUTTLE WAIT' QUESTION")
    A("")
    s = stats.get(("Route E (Mon-Thu)", "715 Broadway (hub)"))
    s14 = stats.get(("Route E (Mon-Thu)", "14th & 3rd Ave"))
    if s:
        A(f"  * Mon-Thu, academic year: a random arrival waits a median {s['wait_median']:.0f} min at the 715B hub "
          f"(p90 {s['wait_p90']:.0f}, max {s['wait_max']:.0f}; worst gap {s['headway_max']:.0f} min)"
          + (f" — and {s14['wait_median']:.0f} (p90 {s14['wait_p90']:.0f}, max {s14['wait_max']:.0f}) at the 14 St-side stops."
             if s14 else ""))
        A("    The '~10-min shuttle' is the best-case MEDIAN of the best day class — not a service")
        A("    level you can rely on for a class at 9:00.")
    s2 = stats.get(("Route W (Sat-Sun)", "715 Broadway (hub)"))
    if s2:
        A(f"  * Weekend (Route W): median wait {s2['wait_median']:.0f} min, max {s2['wait_max']:.0f} (p90 {s2['wait_p90']:.0f}) — and no")
        A("    morning service at all (first bus 10:30 AM).")
    s3 = stats.get(("Route E (summer)", "715 Broadway (hub)"))
    if s3:
        A(f"  * Summer: {s3['n_events']} events in {clock(s3['first'])} .. {clock(s3['last'])} — a no-service hole from")
        A(f"    ~11:50am to 4:41pm (~5.8 h; max wait {s3['wait_max']:.0f} min, p90 {s3['wait_p90']:.0f}), then service")
        A("    ends by 9 PM. Typical headways 45-55 min.")
    A("  * Winter break (12/23 -> 1/18): ZERO shuttle service. The N runs through the break —")
    A("    it just skips 8 St. The shuttle is the least reliable thing in this whole analysis.")
    A("")
    A("VERDICT (intervention E, as it currently exists)")
    A("  * For a core-campus student (Silver Center etc.) who needs 14 St/Union Sq, the shuttle")
    A("    is 14-27 min door-to-door median (walk + wait + ride, Mon-Thu) vs a 7.8-min walk")
    A("    to 14 St or 2.8 min to 8 St — plus the 14 St-side stops sit 2-4 blocks east of the")
    A("    subway entrance. Route E is designed for the NORTH campus (Gramercy/Langone/dorms),")
    A("    not for quick 14 St hops from Washington Square.")
    A("  * It does NOT fill the 8 St gap: the gap is weekday-DAYTIME subway access; the shuttle's")
    A("    published headways (20-60 min M-Thu, up to 80 Fri; a ~5.8-h summer hole; zero in")
    A("    winter break) are the opposite of what a subway stop provides. As-is, intervention E is")
    A("    dominated for this use case — it stays on the menu only as a 'massively re-serviced'")
    A("    option (10-15 min headways + extended season), which is a service expansion, not")
    A("    the existing shuttle.")
    A("")
    A("CAVEATS")
    A("  * PUBLISHED schedule, not measured positions — real waits could be worse (delays,")
    A("    bunching, no-shows); the schedule is a floor on service, not a ceiling on waits.")
    A("  * Hub events = union of the loop-departure and loop-arrival columns (715B is a terminal —")
    A("    an arrived bus sits at the stop and is catchable); 14th&Irving EB/WB stops merged")
    A("    (opposite corners of the same block).")
    A("  * The sheet circuit uses '1st Ave at 17th St' where the official page says '1st & 14th';")
    A("    the 9/28/26 construction skip (1st & 26th) is in effect from that date.")
    A("  * One Friday row is listed out of chronological order in the sheet (a 7:50 AM trip among")
    A("    PM rows) — harmless: events are sorted on their parsed times.")
    A("")
    A("NEXT: these headways + the Phase-1 walks feed the phase-4 intervention scoring (E vs B vs status quo).")

    with open(os.path.join(PROCESSED, "shuttle_report.txt"), "w") as f:
        f.write("\n".join(out) + "\n")

    pd.DataFrame(events_rows).to_csv(os.path.join(PROCESSED, "shuttle_events.csv"), index=False)
    hr_rows = []
    for (label, stop), h in hourly.items():
        for r in h:
            hr_rows.append({"day_class": label, "stop": stop, "scope": f"hour {r['hour']}", **{
                k: v for k, v in r.items() if k != "hour"}})
    st_rows = [{"day_class": label, "stop": stop, "scope": "overall", **s}
               for (label, stop), s in stats.items()]
    pd.DataFrame(hr_rows + st_rows).to_csv(os.path.join(PROCESSED, "shuttle_headways.csv"), index=False)

    print(f"runtime {time.time() - t0:.1f} s — report + events + headways written to data/processed/")


if __name__ == "__main__":
    main()
