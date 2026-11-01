#!/usr/bin/env python
"""
Calibration pass for the feed-corruption containment. The prior run showed:
  * ZERO time corruption (no non-monotone arrivals/departures, no seq dups,
    no dep<arr anywhere in the 20,621-trip feed)
  * 33% of trips with an implied inter-stop speed > 55 km/h
That profile matches a stop-LIST injection corruption (trips whose
stop_sequences contain stops from OTHER physical lines — e.g. the N trip
BSP26GEN-N102-... carries IRT Flushing stops R11-R15, BMT 36th stops
N02-N10, and a Sea Beach terminus D43S). Time-based signals can't see it
when the injected segment's own times are internally consistent.

This script calibrates geometry-based discriminators per trip:
  max_speed  max implied km/h between consecutive stops
  max_jump   max km between consecutive stops
  max_angle  max path-reversal angle between consecutive segments (deg)
and reports percentiles + per-route incidence at candidate thresholds, so the
containment threshold can be chosen with eyes open.
"""
from __future__ import annotations
import os
import re
import time

import numpy as np
import pandas as pd

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = os.path.join(PROJECT, "data", "raw", "gtfs_subway")
EARTH = 6371e3
_TRE = re.compile(r"^(\d{1,3}):(\d{2}):(\d{2})$")


def t_to_min(s):
    if not isinstance(s, str):
        return np.nan
    m = _TRE.match(s)
    if not m:
        return np.nan
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 60.0


def haversine_km(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(np.radians, (la1, lo1, la2, lo2))
    dla, dlo = la2 - la1, lo2 - lo1
    a = np.sin(dla / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin(dlo / 2) ** 2
    return 2 * EARTH * np.arcsin(np.clip(np.sqrt(a), 0, 1)) / 1000.0


def unwrap_per_trip(x: np.ndarray, trip: np.ndarray) -> np.ndarray:
    out = np.full(len(x), np.nan)
    prev = None
    prev_t = None
    for i in range(len(x)):
        v, t = x[i], trip[i]
        if np.isnan(v):
            prev = None
            continue
        if t != prev_t:
            prev = v
        else:
            s = v - prev
            prev = prev + (1440 + s if (s < 0 and -s > 720) else s)
        prev_t = t
        out[i] = prev
    return out


def main():
    t0 = time.time()
    stops = pd.read_csv(os.path.join(REG, "stops.txt"), dtype=str).set_index("stop_id")
    trips = pd.read_csv(os.path.join(REG, "trips.txt"), dtype=str)
    cal = pd.read_csv(os.path.join(REG, "calendar.txt"), dtype=str)
    stt = pd.read_csv(os.path.join(REG, "stop_times.txt"),
                       dtype={"trip_id": str, "stop_id": str})
    print(f"loaded {len(stt)} rows in {time.time() - t0:.1f}s", flush=True)

    base = stt["stop_id"].str.rstrip("NS")
    lat = base.map(stops["stop_lat"]).astype(float).to_numpy()
    lon = base.map(stops["stop_lon"]).astype(float).to_numpy()
    if np.isnan(lat).any():
        print(f"NOTE: {int(np.isnan(lat).sum())} rows lack stop coords", flush=True)
    stt = stt.sort_values(["trip_id", "stop_sequence"]).reset_index(drop=True)
    base = stt["stop_id"].str.rstrip("NS")
    lat = base.map(stops["stop_lat"]).astype(float).to_numpy()
    lon = base.map(stops["stop_lon"]).astype(float).to_numpy()

    trip = stt["trip_id"].to_numpy()
    same = np.concatenate([[False], trip[:-1] == trip[1:]])
    next_same = np.concatenate([same[1:], [False]])
    valid_prev = np.concatenate([[False], same[:-1]])

    la2, lo2, la1, lo1 = lat[1:], lon[1:], lat[:-1], lon[:-1]
    ok = ~(np.isnan(la2) | np.isnan(lo2) | np.isnan(la1) | np.isnan(lo1))
    ok = ok & valid_prev[1:]
    dist = np.full(len(stt), np.nan)
    if ok.any():
        i = np.where(ok)[0]
        dist[i + 1] = haversine_km(la1[i], lo1[i], la2[i], lo2[i])

    arr_raw = stt["arrival_time"].map(t_to_min).to_numpy()
    dep_raw = stt["departure_time"].map(t_to_min).to_numpy()
    arr_u = unwrap_per_trip(arr_raw, trip)
    dep_u = unwrap_per_trip(dep_raw, trip)
    run = np.where(valid_prev, arr_u - np.roll(dep_u, 1), np.nan)
    run[~same] = np.nan
    speed = np.where(valid_prev & np.isfinite(run) & np.isfinite(dist) & (run > 0.05),
                     dist / (run / 60.0), np.nan)

    # reversal angle between the segment INTO row i and the segment OUT of row i
    dx_in = np.full(len(stt), np.nan)
    dy_in = np.full(len(stt), np.nan)
    dx_in[1:] = lon[1:] - lon[:-1]
    dy_in[1:] = lat[1:] - lat[:-1]
    dx_out = np.full(len(stt), np.nan)
    dy_out = np.full(len(stt), np.nan)
    dx_out[:-1] = lon[1:] - lon[:-1]
    dy_out[:-1] = lat[1:] - lat[:-1]
    denom = np.hypot(dx_in, dy_in) * np.hypot(dx_out, dy_out)
    cosang = (dx_in * dx_out + dy_in * dy_out) / (denom + 1e-12)
    angle = np.degrees(np.arccos(np.clip(cosang, -1.0, 1.0)))
    ang_ok = same & next_same
    angle = np.where(ang_ok & np.isfinite(cosang), angle, np.nan)

    rows = pd.DataFrame({"trip_id": trip, "speed": speed,
                         "dist": dist, "angle": angle})
    tm = trips.set_index("trip_id")
    f = rows.groupby("trip_id").agg(
        n_stops=("speed", "size"),
        max_speed=("speed", "max"), max_jump=("dist", "max"),
        max_angle=("angle", "max")).reset_index()
    f = f.merge(tm[["route_id", "direction_id", "service_id"]],
                left_on="trip_id", right_index=True, how="left")
    day_of = dict(zip(cal["service_id"],
                      np.where(cal["monday"].astype(int) == 1, "weekday",
                       np.where(cal["saturday"].astype(int) == 1, "sat",
                        np.where(cal["sunday"].astype(int) == 1, "sun", "other")))))
    f["day"] = f["service_id"].map(day_of)

    print("\n=== threshold scan: share of ALL trips flagged ===")
    for thr in [45, 50, 55, 60, 65, 70]:
        m = f["max_speed"] > thr
        print(f"  max_speed > {thr} km/h : {m.mean():6.1%}  ({m.sum():5d}/{len(f)})")
    for thr in [1.5, 2.0, 2.2, 2.5, 3.0]:
        m = f["max_jump"] > thr
        print(f"  max_jump  > {thr} km   : {m.mean():6.1%}  ({m.sum():5d}/{len(f)})")
    for thr in [90, 100, 120, 150, 180]:
        m = f["max_angle"] > thr
        print(f"  max_angle > {thr} deg  : {m.mean():6.1%}  ({m.sum():5d}/{len(f)})")

    for col in ["max_speed", "max_jump", "max_angle"]:
        q = "  ".join(f"p{int(q*100)}={f[col].quantile(q):.2f}"
                      for q in [0.5, 0.9, 0.95, 0.99, 0.999])
        print(f"{col}: {q}  max={f[col].max():.2f}")

    f["flag_speed55"] = f["max_speed"] > 55
    f["flag_jump2"] = f["max_jump"] > 2.0
    f["flag_angle150"] = f["max_angle"] > 150
    f["flag_any"] = f["flag_speed55"] | f["flag_jump2"] | f["flag_angle150"]
    tab = f.groupby("route_id").agg(n=("trip_id", "size"),
                                    s55=("flag_speed55", "sum"),
                                    j2=("flag_jump2", "sum"),
                                    a150=("flag_angle150", "sum"),
                                    any_=("flag_any", "sum"))
    tab["pct_any"] = (100 * tab["any_"] / tab["n"]).round(1)
    print("\n=== per route: trips / speed55 / jump2km / angle150 / ANY ===")
    print(tab.sort_values("n", ascending=False).to_string())

    out = os.path.join(PROJECT, "data", "processed", "feed_geom_by_trip.csv")
    f.to_csv(out, index=False)
    print(f"\nwrote {out}; {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
