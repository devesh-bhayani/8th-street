#!/usr/bin/env python
"""Trip-level stop patterns, parsed straight from GTFS CSVs (gtfs-kit chokes on the
MTA feed: agency.txt lacks `dist_unit`, which gtfs-kit requires).

Usage: python src/geo/trip_patterns.py [feed_dir]
  feed_dir defaults to data/raw/gtfs_subway (regular feed); pass data/raw/gtfs_supplemented
  for the live 7-day feed.

Prints, for each of the N/Q/W/R/D routes:
  - share of trips (by day-type) stopping at 8 St-NYU / W 4 St / 14 St-Union Sq
  - for the N: share stopping at 8 St-NYU by first-stop hour bucket (the express/local mix)
  - termini distribution + a sample sequence
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
feeddir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "gtfs_subway"

def load(name: str) -> pd.DataFrame:
    return pd.read_csv(feeddir / name, dtype=str, low_memory=False)

stops = load("stops.txt")
routes = load("routes.txt")
trips = load("trips.txt")
stop_times = load("stop_times.txt")
cal = load("calendar.txt")

# ---- day type per service
cal = cal.set_index("service_id")
days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
for d in days:
    cal[d] = cal[d].map(lambda v: 1 if str(v).upper() in ("1", "TRUE", "Y") else 0)

def dtyp(r) -> str:
    wd = all(int(r[d]) == 1 for d in days[:5])
    we = int(r["saturday"]) == 1 and int(r["sunday"]) == 1
    if wd and not we:
        return "weekday"
    if we and not wd:
        return "weekend"
    return "other"

svc_type = cal.apply(dtyp, axis=1)
trips = trips.merge(svc_type.rename("day_type"), left_on="service_id", right_index=True, how="left")

rt = stop_times.merge(trips[["trip_id", "route_id", "day_type"]], on="trip_id") \
               .merge(routes[["route_id", "route_short_name", "route_long_name"]], on="route_id") \
               .merge(stops[["stop_id", "stop_name"]], on="stop_id")

def tmin(t):
    try:
        h, m, s = str(t).split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None

rt["arr_min"] = rt["arrival_time"].map(tmin)
rt["hour"] = (rt["arr_min"] // 60) % 24

KEY = {
    "8 St-NYU": {"R21", "R21N", "R21S"},
    "W 4 St": {"D20", "D20N", "D20S", "A32", "A32N", "A32S"},
    "14 St-Union Sq": {"635", "635N", "635S", "L03", "L03N", "L03S"},
    "14 St (other structures)": {"132", "132N", "132S", "D19", "D19N", "D19S", "A31", "A31N", "A31S"},
}

print(f"FEED: {feeddir} | trips={len(trips)} stop_times={len(stop_times)}")
print(f"calendar services: {cal.index.tolist()}")
print(f"day_type: {trips['day_type'].value_counts().to_dict()}")

for route in ["N", "Q", "W", "R", "D", "M"]:
    for dt in ["weekday", "weekend", "other"]:
        s2 = rt[(rt["route_short_name"] == route) & (rt["day_type"] == dt)]
        if s2.empty:
            continue
        ntrips = s2["trip_id"].nunique()
        parts = []
        for key, ids in KEY.items():
            hit = s2[s2["stop_id"].isin(ids)]
            f = hit["trip_id"].nunique() / ntrips
            parts.append(f"{key}={f*100:.0f}%")
        print(f"{route} {dt:8s} {ntrips:5d} trips | " + " ".join(parts))

# ---- N weekday express/local mix by first-stop hour
sub = rt[(rt["route_short_name"] == "N") & (rt["day_type"] == "weekday")]
if not sub.empty:
    per = sub.groupby("trip_id").agg(
        first_hour=("hour", "min"), stops=("stop_id", "count"),
        has_r21=("stop_id", lambda s: bool(set(s) & KEY["8 St-NYU"])),
    )
    per["bucket"] = per.first_hour.map(
        lambda h: "night(22-6)" if (h >= 22 or h < 6)
        else ("AM-PEAK(7-9)" if h in (7, 8)
        else ("PM-PEAK(16-19)" if h in (16, 17, 18) else "offpeak(9-16,19-22)")))
    print("\n=== N WEEKDAY trips stopping at 8 St-NYU, by first-stop hour ===")
    print(per.groupby("bucket").agg(
        n=("has_r21", "size"), pct_stop_8st=("has_r21", "mean"), avg_stops=("stops", "mean")).round(3).to_string())

# ---- N: what does the DAYTIME express N skip vs the NIGHT local N serve (14 St..Canal segment)?
if not sub.empty:
    per = sub.groupby("trip_id").agg(
        first_hour=("hour", "min"),
        has_r21=("stop_id", lambda s: bool(set(s) & KEY["8 St-NYU"])),
    )
    for label, mask in [("DAYTIME (no 8 St stop)", ~per.has_r21), ("LOCAL (stops 8 St)", per.has_r21)]:
        sel = sub[sub.trip_id.isin(per[mask].index)]
        seg = sel[sel.stop_name.str.contains(r"14 St|8 St-NYU|W 4 St|Spring St|Canal St|Prince St|23 St|28 St|34 St", na=False, regex=True)]
        combo = seg.groupby("trip_id")["stop_name"].apply(
            lambda s: "|".join(x for x in s if x in ("14 St-Union Sq", "14 St", "8 St-NYU", "Spring St", "Canal St", "Prince St")))
        print(f"\n=== N weekday {label}: downtown segment pattern (14St..Canal) ===")
        for pat, n in combo.value_counts().head(5).items():
            print(f"  {pat}  x{n}")

# ---- termini + sample sequence
for route in ["N", "Q", "W", "R", "D"]:
    s2 = rt[(rt["route_short_name"] == route)]
    per = s2.groupby("trip_id").agg(first=("stop_name", "first"), last=("stop_name", "last"))
    vc = per[["first", "last"]].value_counts().head(3)
    print(f"\n=== {route} termini (top patterns) ===")
    for (f_, l_), n in vc.items():
        print(f"  {f_} <-> {l_}  x{n}")
    t0 = s2["trip_id"].iloc[0]
    seq = s2[s2["trip_id"] == t0].sort_values("stop_sequence")["stop_name"].tolist()
    print(f"  sample ({len(seq)} stops): " + " -> ".join(seq)[:600])
