#!/usr/bin/env python
"""Phase 0/1 — Extract & verify the REAL stop patterns from the MTA GTFS.

Ground-truth claims under test (from the project owner, who rides this daily):
  1. 8 St-NYU is the doorstep station to the NYU campus (BMT Broadway).
  2. The D stops at W 4 St-Washington Sq (5th & W 4th) — the owner's main train.
  3. The N stops at 14 St-Union Sq, SKIPPING 8 St-NYU (and W 4 St) — "one stop too far north".
  4. Weekends: the N runs local and DOES stop at 8 St-NYU.

Outputs (data/processed/):
  - patterns_summary.md   : human-readable verification
  - patterns_summary.json : machine-readable summary
  - target_stops.csv      : all stop structures for 8 St-NYU / W 4 St / 14 St (downtown)
  - callers.csv           : which routes call at which stop, weekday vs weekend
  - headways.csv          : scheduled per-hour headways at the 3 stations
  - sequences_*.csv       : full stop sequences for sample N/D/R/W trips
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)

# Read GTFS CSVs directly with pandas (gtfs-kit demands a distance_units
# field the MTA feed omits; reading raw also keeps us close to the spec).
GT = RAW / "gtfs_subway"


def gread(name: str) -> pd.DataFrame:
    df = pd.read_csv(GT / f"{name}.txt")
    return df


stops = gread("stops")
routes = gread("routes")
trips = gread("trips")
stop_times = gread("stop_times")
calendar = gread("calendar")
caldates = gread("calendar_dates")

stops["stop_lat"] = stops.stop_lat.astype(float)
stops["stop_lon"] = stops.stop_lon.astype(float)
stops["location_type"] = stops.location_type.fillna(0).astype(int)
trips["direction_id"] = trips.direction_id.fillna(0).astype(int)
print(f"stops={len(stops)} routes={len(routes)} trips={len(trips)} stop_times={len(stop_times)}", flush=True)

# ---------------------------------------------------------------- weekday/weekend map
def svc_day_type(svc_id: str) -> str:
    row = calendar[calendar.service_id == svc_id]
    if row.empty:
        # service defined only in calendar_dates -> infer from a sample date's weekday
        if not caldates.empty:
            ds = caldates[caldates.service_id == svc_id]["date"]
            if len(ds):
                return "weekend" if pd.Timestamp(ds.iloc[0]).dayofweek >= 5 else "weekday"
        return "unknown"
    r = row.iloc[0]
    wd = all(int(r[d]) == 1 for d in ["monday", "tuesday", "wednesday", "thursday", "friday"])
    we = int(r["saturday"]) == 1 and int(r["sunday"]) == 1
    if wd and not we:
        return "weekday"
    if we and not wd:
        return "weekend"
    if wd and we:
        return "daily"
    return "mixed"

trips["day_type"] = trips.service_id.map(svc_day_type)
print("day_type counts:", trips.day_type.value_counts().to_dict(), flush=True)

rt = stop_times.merge(trips[["trip_id", "route_id", "service_id", "day_type"]], on="trip_id") \
               .merge(routes[["route_id", "route_short_name", "route_long_name"]], on="route_id")

# ---------------------------------------------------------------- 1. find target stop structures
def near_downtown(df: pd.DataFrame) -> pd.DataFrame:
    return df[(df.stop_lat > 40.720) & (df.stop_lat < 40.745) & (df.stop_lon > -74.015) & (df.stop_lon < -73.980)]

downtown = near_downtown(stops)
dn = downtown.stop_name
t8 = stops[stops.stop_name.str.contains(r"8 St|8th St", case=False, na=False) & stops.stop_name.str.contains("NYU", case=False, na=False)]
t4 = downtown[dn.str.contains(r"W 4 St|4 St-Wash|W 4th", case=False, na=False, regex=True)]
t14 = downtown[dn.str.contains(r"14 St", case=False, na=False)]

targets = pd.concat([t8, t4, t14]).drop_duplicates(subset="stop_id")
targets.to_csv(PROC / "target_stops.csv", index=False)
print("\n=== TARGET STOP STRUCTURES (downtown core) ===")
print(targets[["stop_id", "stop_name", "stop_lat", "stop_lon", "location_type", "parent_station"]].to_string(index=False))

# ---------------------------------------------------------------- 2. who calls where
def callers(stop_ids: list[str], day_type: str | None = None) -> pd.DataFrame:
    sub = rt[rt.stop_id.isin(stop_ids)]
    if day_type:
        sub = sub[sub.day_type.eq(day_type) | sub.day_type.eq("daily")]
    g = sub.groupby(["stop_id", "route_short_name"]).agg(
        n_trips=("trip_id", "nunique"),
    ).reset_index()
    return g

sids = list(targets.stop_id)
call = callers(sids)
call = call.merge(stops[["stop_id", "stop_name"]], on="stop_id")
call.to_csv(PROC / "callers.csv", index=False)
print("\n=== CALLERS (all day types combined) ===")
print(call.pivot_table(index="stop_name", columns="route_short_name", values="n_trips", fill_value=0).to_string())

for dt in ["weekday", "weekend"]:
    c = callers(sids, day_type=dt)
    c = c.merge(stops[["stop_id", "stop_name"]], on="stop_id")
    print(f"\n=== CALLERS {dt.upper()} only ===")
    print(c.pivot_table(index="stop_name", columns="route_short_name", values="n_trips", fill_value=0).to_string())

# ---------------------------------------------------------------- 3. full stop sequences
def sequence(trip_id: str) -> pd.DataFrame:
    s = stop_times[stop_times.trip_id == trip_id].sort_values("stop_sequence").merge(
        stops[["stop_id", "stop_name", "stop_lat", "stop_lon"]], on="stop_id")
    return s

def sample_trip(short: str, day_type: str, direction: int) -> str | None:
    sub = rt[(rt.route_short_name == short) & (rt.day_type == day_type)]
    t = trips[(trips.route_id.isin(sub.route_id.unique())) & (trips.direction_id == direction)]
    if t.empty:
        return None
    return t.iloc[0].trip_id

KEY_STOPS = ["8 St-NYU", "W 4 St", "14 St"]
seq_out = {}
for short, dt, d, label in [
    ("N", "weekday", 1, "N_weekday_nb"), ("N", "weekday", 0, "N_weekday_sb"),
    ("N", "weekend", 1, "N_weekend_nb"), ("N", "weekend", 0, "N_weekend_sb"),
    ("D", "weekday", 1, "D_weekday_nb"),
    ("R", "weekday", 1, "R_weekday_nb"),
    ("W", "weekday", 1, "W_weekday_nb"),
    ("Q", "weekday", 1, "Q_weekday_nb"),
    ("A", "weekday", 1, "A_weekday_nb"),
]:
    tid = sample_trip(short, dt, d)
    if tid is None:
        print(f"!! no {short} trip found for {dt} dir={d}")
        continue
    s = sequence(tid)
    s.to_csv(PROC / f"sequences_{label}.csv", index=False)
    seq_out[label] = {
        "route": short, "direction": d, "day_type": dt,
        "n_stops": len(s),
        "stops": s.stop_name.tolist(),
    }
    stops_list = " -> ".join(s.stop_name.tolist())
    print(f"\n=== {label} ({len(s)} stops) ===\n{stops_list}")

# ---------------------------------------------------------------- 4. route termini from long names
print("\n=== ROUTE LONG NAMES (termini) for key routes ===")
for r in ["N", "Q", "W", "R", "D"]:
    row = routes[routes.route_short_name == r].iloc[0]
    print(f"{r}: {row.route_long_name}")

# ---------------------------------------------------------------- 5. scheduled headways at the 3 stations
def to_min(t: str) -> float:
    try:
        h, m, sec = t.split(":")
        return int(h) * 60 + int(m) + int(sec) / 60.0
    except Exception:
        return float("nan")

rt2 = rt.copy()
rt2["arr_min"] = rt2.arrival_time.map(to_min)
rt2 = rt2[rt2.stop_id.isin(sids)].merge(stops[["stop_id", "stop_name"]], on="stop_id")
rt2["hour"] = (rt2.arr_min // 60) % 24

# group stops into the 3 "stations" (structures) the owner cares about
def station_of(name: str) -> str:
    if "8 St-NYU" in name or "8th St-NYU" in name:
        return "8 St-NYU"
    if re.search(r"W 4 St|4 St-Wash", name, re.I):
        return "W 4 St"
    # 14 St structures downtown: IND 14 St-Union Sq + BMT 14 St (Broadway).
    # Explicitly EXCLUDE 14 St-8 Av / 14 St-6 Av (separate complexes, 1/2/3 and 6/BS trains).
    if re.search(r"14 St", name, re.I) and not re.search(r"8 Av|6 Av", name, re.I):
        return "14 St-Union Sq"
    return None

rt2["station"] = rt2.stop_name.map(station_of)
rt2 = rt2.dropna(subset=["station"])

rows = []
for (station, day_type), g in rt2.groupby(["station", "day_type"]):
    for (route, hour), h in g.groupby(["route_short_name", "hour"]):
        t = sorted(h.arr_min.dropna())
        if len(t) < 2:
            continue
        gaps = [b - a for a, b in zip(t, t[1:])]
        rows.append(dict(station=station, day_type=day_type, route=route, hour=int(hour),
                          n_arrivals=len(t), headway_med=round(float(pd.Series(gaps).median()), 1),
                          headway_p90=round(float(pd.Series(gaps).quantile(0.9)), 1)))
hd = pd.DataFrame(rows)
hd.to_csv(PROC / "headways.csv", index=False)

print("\n=== SCHEDULED HEADWAYS, median minutes by hour (weekday) ===")
wk = hd[hd.day_type.eq("weekday") | hd.day_type.eq("daily")].groupby(["station", "hour"])["headway_med"].mean().unstack()
if not wk.empty:
    print(wk.round(1).to_string())

# ---------------------------------------------------------------- 6. combined "any train" headway at 8 St-NYU & W 4 St
rows = []
for (station, day_type), g in rt2.groupby(["station", "day_type"]):
    for (hour, h) in g.groupby("hour"):
        t = sorted(h.arr_min.dropna())
        if len(t) < 2:
            continue
        gaps = [b - a for a, b in zip(t, t[1:])]
        rows.append(dict(station=station, day_type=day_type, hour=int(hour),
                          n_trains=len(t), any_train_med=round(float(pd.Series(gaps).median()), 1),
                          any_train_p90=round(float(pd.Series(gaps).quantile(0.9)), 1)))
anyh = pd.DataFrame(rows)
anyh.to_csv(PROC / "headways_any_train.csv", index=False)

# ---------------------------------------------------------------- write summary
summary = {
    "targets": targets[["stop_id", "stop_name", "stop_lat", "stop_lon"]].to_dict("records"),
    "sequences": seq_out,
    "headways": hd.to_dict("records")[:2000],
}
with open(PROC / "patterns_summary.json", "w") as f:
    json.dump(summary, f, indent=2, default=str)
print(f"\nwrote: {sorted(p.name for p in PROC.iterdir())}")
print("DONE")
