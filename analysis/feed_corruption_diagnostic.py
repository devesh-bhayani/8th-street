#!/usr/bin/env python
"""
Diagnostic: quantify stop-sequence / time corruption in the REG GTFS feed
(open problem from the session-15 handoff). Per trip, over its stop_times
rows sorted by stop_sequence:

  seq_dup       duplicate stop_sequence values
  arr_nonmono   arrival times non-monotone after per-trip midnight-unwrapping
  dep_nonmono   departure times non-monotone after unwrapping
  dep_lt_arr    any departure < arrival at the same stop (>2 s tolerance)
  run_bad       inter-stop running (arr_i - dep_{i-1}, unwrapped) > CAP_RUN
                or < -5 min
  speed_bad     implied speed between consecutive stops > CAP_KMH km/h
  geo_bad       corridor-node visit order contradicts trip direction
                (10-BMT-node north->south positions must be monotone)
  CORRUPT       any of the above

NOTE: 'BSP26GEN' is the ENTIRE feed's id prefix (10,870/20,621 trips; the
supplemented feed is byte-identical), so corruption cannot be attributed to a
sub-set by id shape — the checks above must do the attribution.

Writes data/processed/feed_corruption_by_trip.csv + feed_corruption_report.txt.
"""
from __future__ import annotations
import os
import re
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = os.path.join(PROJECT, "data", "raw", "gtfs_subway")
OUT_CSV = os.path.join(PROJECT, "data", "processed", "feed_corruption_by_trip.csv")
OUT_TXT = os.path.join(PROJECT, "data", "processed", "feed_corruption_report.txt")

CAP_RUN = 12.0    # minutes, max plausible single inter-stop running time
CAP_KMH = 55.0    # implied speed between consecutive stops
EARTH = 6371e3

# BMT-4th corridor nodes in NORTH->SOUTH order (corridor.py NODE_BASE_STOPS)
NODE_POS = {"times": 0, "34st": 1, "28st": 2, "23st": 3, "14st": 4,
            "8st": 5, "prince": 6, "canal": 7, "hall": 8, "whitehall": 9}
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
ROUTES = ["N", "Q", "R", "W", "1", "2", "3", "4", "5", "6", "6X",
          "7", "7X", "A", "C", "E", "B", "D", "F", "M", "FX", "L"]


def t_to_min(s):
    if not isinstance(s, str):
        return np.nan
    m = re.match(r"^(\d{1,3}):(\d{2}):(\d{2})$", s)
    if not m:
        return np.nan
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 60.0


def expand(base_ids):
    out = set()
    for b in base_ids:
        out.add(b)
        out.add(b + "N")
        out.add(b + "S")
    return out


def unwrap_per_trip(x: np.ndarray, trip: np.ndarray) -> np.ndarray:
    """Unwrap HH:MM:SS minute values per trip across midnight crossings.
    step = (x[i]-x[i-1] + 1440) % 1440, accumulated; resets at trip boundaries
    and at NaN rows. Result is NaN where x is NaN."""
    out = np.full(len(x), np.nan)
    prev = None
    prev_trip = None
    for i in range(len(x)):
        t = trip[i]
        v = x[i]
        if np.isnan(v):
            prev = None
            continue
        if t != prev_trip:
            prev = v
        else:
            step_raw = v - prev
            # a drop of >12 h means the clock wrapped past 24:00 (healthy
            # overnight trip) -> add one day; any smaller drop is a genuine
            # time REVERSAL (corruption) and is kept negative so the
            # monotonicity check fires on it.
            step = 1440 + step_raw if (step_raw < 0 and -step_raw > 720) else step_raw
            prev = prev + step
        out[i] = prev
    return out


def main():
    t0 = time.time()
    stops = pd.read_csv(os.path.join(REG, "stops.txt"), dtype=str)
    trips = pd.read_csv(os.path.join(REG, "trips.txt"), dtype=str)
    cal = pd.read_csv(os.path.join(REG, "calendar.txt"), dtype=str)
    stt = pd.read_csv(os.path.join(REG, "stop_times.txt"),
                       dtype={"trip_id": str, "stop_id": str})
    print(f"loaded {len(stt)} stop_times rows, {len(trips)} trips "
          f"in {time.time() - t0:.1f}s", flush=True)

    slat = stops.set_index("stop_id")["stop_lat"]
    slon = stops.set_index("stop_id")["stop_lon"]
    base = stt["stop_id"].str.rstrip("NS")  # platform id -> base id
    lat = base.map(slat).astype(float).to_numpy()
    lon = base.map(slon).astype(float).to_numpy()
    missing = np.isnan(lat) | np.isnan(lon)
    if missing.any():
        print(f"NOTE: {missing.sum()} stop_times rows lack stop coords "
              f"(excluded from the speed check)", flush=True)

    stt = stt.sort_values(["trip_id", "stop_sequence"]).reset_index(drop=True)
    stt["seq"] = stt["stop_sequence"].astype(int)
    arr_raw = stt["arrival_time"].map(t_to_min).to_numpy()
    dep_raw = stt["departure_time"].map(t_to_min).to_numpy()
    trip = stt["trip_id"].to_numpy()
    same_trip = np.concatenate([[False], trip[:-1] == trip[1:]])

    # per-trip unwrapping (python loop: ~500k rows, fine)
    arr_u = unwrap_per_trip(arr_raw, trip)
    dep_u = unwrap_per_trip(dep_raw, trip)

    # ---- row-level flags (NaN-safe; frame boundary excluded via same_trip)
    a_step = np.where(same_trip & np.isfinite(arr_u) & np.isfinite(np.roll(arr_u, 1)),
                      arr_u - np.roll(arr_u, 1), np.nan)
    d_step = dep_u - np.where(same_trip, np.roll(dep_u, 1), np.nan)
    d_step[~same_trip] = np.nan
    da = dep_raw - arr_raw  # per-stop dep-arr (NaN where either missing)
    run = np.where(same_trip, arr_u - np.roll(dep_u, 1), np.nan)
    run[~same_trip] = np.nan

    # implied speed between consecutive stops of the SAME trip
    d_km = np.full(len(stt), np.nan)
    if (~missing).any():
        la2, lo2, la1, lo1 = lat[1:], lon[1:], lat[:-1], lon[:-1]
        ok = ~(np.isnan(la2) | np.isnan(lo2) | np.isnan(la1) | np.isnan(lo1))
        if ok.any():
            la2, lo2, la1, lo1 = map(np.radians, (la2[ok], lo2[ok], la1[ok], lo1[ok]))
            dla, dlo = la2 - la1, lo2 - lo1
            a = np.sin(dla / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin(dlo / 2) ** 2
            dkm = 2 * EARTH * np.arcsin(np.clip(np.sqrt(a), 0, 1)) / 1000.0
            idx = np.where(ok)[0]
            d_km[idx + 1] = dkm
    # d_km[i] valid only if row i-1 exists and is the same trip
    valid_prev = np.concatenate([[False], same_trip[:-1]])
    d_km = np.where(valid_prev, d_km, np.nan)
    speed = np.where(np.isfinite(run) & np.isfinite(d_km) & (run > 0.05),
                     d_km / (run / 60.0), np.nan)

    # ---- per-trip flags
    g = pd.DataFrame({"trip_id": trip, "route": stt["route_id"].values
                      if "route_id" in stt else np.nan,
                      "dir": np.nan,
                      "a_nonmono": a_step < -1e-6,
                      "d_nonmono": d_step < -1e-6,
                      "dep_lt_arr": (da < -0.02) & np.isfinite(da),
                      "run_bad": (~np.isfinite(run)) & False,  # see below
                      "speed_bad": np.isfinite(speed) & (speed > CAP_KMH),
                      "run_max": run, "speed_max": speed,
                      "seq": stt["seq"].to_numpy(),
                      "nrow": 1})
    # run_bad: any non-finite inter-stop run where BOTH stops have times
    both = np.isfinite(arr_u) & np.isfinite(np.roll(dep_u, 1)) & same_trip
    g["run_bad"] = np.where(both,
                            (~np.isfinite(run)) | (run > CAP_RUN) | (run < -5),
                            False)
    tripid = g["trip_id"].to_numpy()
    seq_dup = pd.Series(g["seq"].values, index=np.arange(len(g))).groupby(tripid).apply(
        lambda x: len(x) != len(set(x.values)))
    f = g.groupby("trip_id", sort=False).agg(
        n_stops=("nrow", "sum"),
        arr_nonmono=("a_nonmono", "any"),
        dep_nonmono=("d_nonmono", "any"),
        dep_lt_arr=("dep_lt_arr", "any"),
        run_bad=("run_bad", "any"),
        speed_bad=("speed_bad", "any"),
        run_max=("run_max", "max"),
        speed_max=("speed_max", "max"),
        first_row=("seq", "min"),
    ).reset_index()
    f["seq_dup"] = f["trip_id"].map(seq_dup)
    # trip metadata
    tm = trips.set_index("trip_id")
    f = f.merge(tm[["route_id", "direction_id", "service_id"]],
                left_on="trip_id", right_index=True, how="left")
    svc2day = dict(zip(cal["service_id"], cal["service_id"]))
    day_of = dict(zip(cal["service_id"],
                      np.where(cal["monday"].astype(int) == 1, "weekday",
                       np.where(cal["saturday"].astype(int) == 1, "sat",
                        np.where(cal["sunday"].astype(int) == 1, "sun", "other")))))
    f["day"] = f["service_id"].map(day_of)

    # ---- corridor-node geography check
    stop2node = {s: k for k, v in NODE_BASE_STOPS.items() for s in expand(v)}
    sub = stt[stt["stop_id"].map(stop2node).notna()].copy()
    sub["node"] = sub["stop_id"].map(stop2node)
    sub = sub[~sub.duplicated(["trip_id", "node"], keep="first")]
    gsub = sub.copy()
    gsub["p"] = gsub["node"].map(NODE_POS).astype(float)
    # position step vs the previous node call of the same trip (sorted by seq)
    gsub["step"] = gsub.groupby("trip_id")["p"].diff()
    # geo_bad: a trip whose node-visit sequence changes direction
    mon = gsub.groupby("trip_id")["step"].agg(
        pos=lambda x: int((x > 0).sum()),
        neg=lambda x: int((x < 0).sum()))
    geo_bad = (mon["pos"] > 0) & (mon["neg"] > 0)
    f["geo_bad"] = f["trip_id"].isin(geo_bad[geo_bad].index)

    f["CORRUPT"] = (f["arr_nonmono"] | f["dep_nonmono"] | f["dep_lt_arr"]
                    | f["run_bad"] | f["speed_bad"] | f["seq_dup"])

    # ---------------------------------------------------------------- report
    n = len(f)
    nc = int(f["CORRUPT"].sum())
    print(f"\n=== ALL REG TRIPS: {n} total, {nc} corrupted ({nc / n:.1%}) ===")
    for s, label, bad in [("seq_dup", "seq duplicates", f["seq_dup"]),
                          ("arr_nonmono", "arrival non-monotone", f["arr_nonmono"]),
                          ("dep_nonmono", "departure non-monotone", f["dep_nonmono"]),
                          ("dep_lt_arr", "dep<arr at a stop", f["dep_lt_arr"]),
                          ("run_bad", f"inter-stop run >{CAP_RUN}/<-5 min", f["run_bad"]),
                          ("speed_bad", f"implied speed >{CAP_KMH} km/h", f["speed_bad"]),
                          ("geo_bad", "corridor-node order vs direction", f["geo_bad"])]:
        print(f"  {label:38s} {int(bad.sum()):6d}  ({bad.mean():.1%})")

    tab = f.groupby("route").agg(trips=("trip_id", "size"),
                                 corrupt=("CORRUPT", "sum"))
    tab["pct"] = (100 * tab["corrupt"] / tab["trips"]).round(1)
    print("\n=== BY ROUTE (all trips) ===")
    print(tab.sort_values("pct", ascending=False).to_string())

    pv = f.groupby(["route", "day"]).agg(trips=("trip_id", "size"),
                                         corrupt=("CORRUPT", "sum"))
    pv["pct"] = (100 * pv["corrupt"] / pv["trips"]).round(1)
    print("\n=== pct corrupted BY ROUTE x DAY ===")
    print(pv.pivot(index="route", columns="day", values="pct").fillna(0).to_string())

    ok = f[~f["CORRUPT"]]
    print(f"\nrun_max (non-corrupt): p50={ok['run_max'].median():.2f} "
          f"p99={ok['run_max'].quantile(.99):.2f} max={ok['run_max'].max():.2f}")
    print(f"speed_max (non-corrupt): p50={ok['speed_max'].median():.1f} "
          f"p99={ok['speed_max'].quantile(.99):.1f} max={ok['speed_max'].max():.1f}")
    bad = f[f["CORRUPT"]]
    print(f"run_max (corrupt): p50={bad['run_max'].median():.2f} "
          f"p99={bad['run_max'].quantile(.99):.2f} max={bad['run_max'].max():.2f}")
    print(f"speed_max (corrupt): p50={bad['speed_max'].median():.1f} "
          f"p99={bad['speed_max'].quantile(.99):.1f} max={bad['speed_max'].max():.1f}")

    # ---- corridor-retained subset (replicate corridor._build_world selection)
    routemap = pd.read_csv(os.path.join(REG, "routes.txt"), dtype=str).set_index("route_id")
    tr2 = trips.copy()
    tr2["route"] = tr2["route_id"].map(
        dict(zip(routemap["route_id"], routemap["route_short_name"])))
    tr2 = tr2[tr2["route"].isin(ROUTES)]
    tr2 = tr2[tr2["service_id"].isin(["Weekday", "Saturday", "Sunday"])]
    st2 = stt[stt["trip_id"].isin(set(tr2["trip_id"]))]
    node_seen = set(st2[st2["stop_id"].map(stop2node).notna()]["trip_id"])
    tr2 = tr2[tr2["trip_id"].isin(node_seen)]
    cor = f[f["trip_id"].isin(set(tr2["trip_id"]))].copy()
    cor["modeled_route"] = cor["trip_id"].map(tr2.set_index("trip_id")["route"])
    cor["day"] = cor["trip_id"].map(tr2.set_index("trip_id")["service_id"]).map(day_of)

    print(f"\n=== CORRIDOR-RETAINED TRIPS (what the sim world contains): {len(cor)} ===")
    print(f"corrupted: {int(cor['CORRUPT'].sum())} ({cor['CORRUPT'].mean():.1%})")
    t3 = cor.groupby("modeled_route").agg(trips=("trip_id", "size"),
                                          corrupt=("CORRUPT", "sum"))
    t3["pct"] = (100 * t3["corrupt"] / t3["trips"]).round(1)
    print(t3.sort_values("pct", ascending=False).to_string())
    pv3 = cor.groupby(["modeled_route", "day"]).agg(trips=("trip_id", "size"),
                                                    corrupt=("CORRUPT", "sum"))
    pv3["pct"] = (100 * pv3["corrupt"] / pv3["trips"]).round(1)
    print("\npct corrupted, corridor trips, route x day:")
    print(pv3.pivot(index="modeled_route", columns="day", values="pct")
          .fillna(0).round(1).to_string())

    # what survives after filtering?
    surv = cor[~cor["CORRUPT"]]
    print("\nSURVIVING corridor trips by route x day (post-filter):")
    ts = surv.groupby(["modeled_route", "day"])["trip_id"].size().unstack(fill_value=0)
    print(ts.to_string())

    # 8st share check on survivors (session-14 anchor: N wd 15.4%)
    print("\nN weekday 8st share, survivors:")
    # need per-trip node lists for N wd survivors
    nwd = tr2[tr2["route"] == "N"]
    nwd = nwd[nwd["service_id"] == "Weekday"]
    nwd_ids = set(nwd["trip_id"]) & set(surv["trip_id"])
    n8 = st2[st2["trip_id"].isin(nwd_ids)]
    n8 = n8[n8["stop_id"].isin(expand(["R21"]))]
    trips8 = set(n8["trip_id"])
    print(f"  {len(nwd_ids)} N wd trips retained, {len(trips8)} stop 8st "
          f"({len(trips8) / len(nwd_ids) if nwd_ids else float('nan'):.1%})")

    # ---- look at a few corrupted corridor trips in detail
    badcor = cor[cor["CORRUPT"]]
    if len(badcor):
        print(f"\n--- example corrupted corridor trips (up to 6) ---")
        for tid in badcor["trip_id"].head(6):
            row = stt[stt["trip_id"] == tid]
            row = row.sort_values("seq")
            seq = " -> ".join(
                f"{r.stop_id}:{('' if pd.isna(r.arrival_time) else r.arrival_time[3:8])}"
                for r in row.itertuples())
            flags = [s for s in ("arr", "dep", "run", "speed", "seqdup", "geo")
                     if bool(badcor.loc[tid, s + "_bad" if s not in ("seq",) else "seq_dup"])]
            print(f"  {tid} [{badcor.loc[tid, 'modeled_route']}/"
                  f"{badcor.loc[tid, 'day']}] flags={flags}")
            print(f"    {seq[:300]}")

    f.to_csv(OUT_CSV, index=False)
    with open(OUT_TXT, "w") as fh:
        fh.write("feed corruption diagnostic — REG GTFS (pulled 2026-10-16)\n")
        fh.write(f"caps: run>{CAP_RUN} min or <-5; speed>{CAP_KMH} km/h; "
                 f"mono after per-trip midnight-unwrap\n\n")
        fh.write(f"ALL TRIPS: {n}, corrupted {nc} ({nc / n:.1%})\n\n")
        fh.write(tab.sort_values("pct", ascending=False).to_string())
        fh.write(f"\n\nCORRIDOR TRIPS: {len(cor)}, corrupted "
                 f"{int(cor['CORRUPT'].sum())} ({cor['CORRUPT'].mean():.1%})\n\n")
        fh.write(t3.sort_values("pct", ascending=False).to_string())
    print(f"\nwrote {OUT_CSV} + {OUT_TXT}; total {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
