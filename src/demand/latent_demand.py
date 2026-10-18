#!/usr/bin/env python
"""LATENT DEMAND v1 — the Wolk mirror.

Question: if the N stopped at 8 St-NYU on weekday daytime (express today),
how many NEW boardings/alightings would that create?

Method (revealed preference from the N's own local world):
  1. In 2026 the N is ALREADY local at 8 St-NYU at night (weekday 22-06)
     and all weekend. In those windows the 8 St OD boardings include real
     N boardings. So:
       b_NQ(period) = [ 8St OD boardings(period) - R/W share x 8St OD boardings(period) ]
                      / (N+Q calls(period))
     where the R/W share = their call count / total calls at 8 St in that
     window (from the schedule-file call scan). This attributes the
     right slice of station demand to the N+Q fleet.
  2. Project onto weekday daytime:
       new boardings(weekday, hour h) = N trips(weekday, h, both dirs) x b_NQ(h)
     with b_NQ(h) shaped by the 8 St hourly OD profile.
  3. Three scenarios for the per-call level:
       LOW  = weekday-night b only (N picks up less at night than in daytime? actually night < daytime demand -> this is the FLOOR)
       MID  = average(weekday-night, weekend-day)
       HIGH = weekend-day b (peak per-call demand)

Inputs:
  data/processed/route_calls_8st.csv   (schedule-file calls at R21, both dirs)
  data/processed/n_trips_true.csv      (de-duplicated S-bound N trips, 14 St hour)
  data/raw/od_2026_targets_oadata.csv  (8 St OD boardings/alightings by hour)

Output: data/processed/latent_demand_report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"

NIGHT = set(range(22, 24)) | set(range(0, 6))


def load_calls() -> pd.DataFrame:
    df = pd.read_csv(PROC / "route_calls_8st.csv", low_memory=False)
    df = df[df["GTFS Stop ID"] == "R21"].copy()
    df["dep_dt"] = pd.to_datetime(df["Departure Time"],
                                  format="%m/%d/%Y %I:%M:%S %p", errors="coerce")
    df = df[df["dep_dt"].notna()]
    df["hour"] = df["dep_dt"].dt.hour
    df["date"] = pd.to_datetime(df["Service Date"], format="%m/%d/%Y")
    df["is_wknd"] = df["date"].dt.dayofweek >= 5
    df["daytype"] = np.where(df["is_wknd"], "weekend", "weekday")
    df["is_night"] = df["hour"].isin(NIGHT)
    return df


def od_hourly() -> pd.DataFrame:
    """8 St OD sums + the NUMBER OF SERVICE DAYS behind each window.

    The 2026 OD file holds 8 weekly chunks (56 dates), NOT the 196 dates of
    the schedule file — so every OD sum must be paired with its own day
    count for per-day normalization.
    """
    df = pd.read_csv(RAW / "od_2026_targets_oadata.csv")
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["hour"] = df["hour_of_day"].astype(int)
    df["is_wknd"] = ~df["day_of_week"].isin(
        {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"})
    df["daytype"] = np.where(df["is_wknd"], "weekend", "weekday")
    df["is_night"] = df["hour"].isin(NIGHT)
    df["cx16"] = ((df["origin_station_complex_id"].astype(int) == 16) |
                  (df["destination_station_complex_id"].astype(int) == 16))
    s = df[df["cx16"]].copy()
    s["kind"] = np.where(s["origin_station_complex_id"].astype(int) == 16,
                         "board", "alight")
    s["date"] = s["timestamp"].dt.date
    sums = (s.groupby(["daytype", "is_night", "hour", "kind"], as_index=False)
            ["estimated_average_ridership"].sum())
    days = (s.groupby(["daytype", "is_night"])["date"]
            .apply(lambda x: x.nunique(), include_groups=False).rename("od_days"))
    return sums.join(days, on=["daytype", "is_night"])


def n_trips_by_hour() -> pd.DataFrame:
    """All N trips per SERVICE DAY by 14 St hour x daytype.

    n_trips_true.csv is S-bound only; x2 for both directions (symmetry).
    Normalized by the number of days of each daytype in the file.
    """
    df = pd.read_csv(PROC / "n_trips_true.csv", low_memory=False)
    df = df.dropna(subset=["manh_hour"]).copy()
    df["hour"] = df["manh_hour"].astype(int)
    g = df.groupby(["daytype", "hour"]).size().rename("n_trips_sb").reset_index()
    days = (df.groupby("daytype")["service_date"]
            .apply(lambda x: x.nunique(), include_groups=False).rename("n_days"))
    g = g.join(days, on="daytype")
    g["both_dirs"] = g["n_trips_sb"] * 2 / g["n_days"]  # trips/day, both dirs
    return g


def window_b(s_od: pd.DataFrame, calls: pd.DataFrame,
             dt: str, night: bool | None) -> dict[str, float]:
    """Per-call N+Q boardings/alightings for a window.

    night=None -> all hours of that daytype; else True/False.
    OD sums (56 od-dates) and call counts (196 sched-dates) are each
    normalized to per-service-day BEFORE the ratio, so the day-count
    mismatch between the two files cancels.
    """
    od = s_od[(s_od["daytype"] == dt)]
    if night is not None:
        od = od[od["is_night"] == night]
    c = calls[(calls["daytype"] == dt)]
    if night is not None:
        c = c[c["is_night"] == night]
    n_od_days = float(od["od_days"].iloc[0]) if len(od) else float("nan")
    n_c_days = c["date"].dt.date.nunique()
    res = {}
    for kind in ("board", "alight"):
        od_per_day = od[od["kind"] == kind]["estimated_average_ridership"].sum() / n_od_days
        c_nq = c[c["Trip Line"].isin(["N", "Q"])]
        c_rw = c[~c["Trip Line"].isin(["N", "Q"])]
        n_nq_d = len(c_nq) / n_c_days
        n_all_d = (len(c_nq) + len(c_rw)) / n_c_days
        if n_all_d == 0 or od_per_day == 0 or np.isnan(n_od_days):
            res[kind] = float("nan")
            continue
        share_nq = len(c_nq) / (len(c_nq) + len(c_rw))
        res[kind] = (share_nq * od_per_day) / max(n_nq_d, 1e-9)
    return res


def main() -> None:
    calls = load_calls()
    s_od = od_hourly()
    trips = n_trips_by_hour()

    # days of coverage for normalization
    n_wd_days = calls[~calls["is_wknd"]]["date"].dt.date.nunique()
    n_we_days = calls[calls["is_wknd"]]["date"].dt.date.nunique()
    od_days = 56  # 8 weekly chunks

    out = ["LATENT DEMAND v1 — 'N local at 8 St-NYU on weekday daytime'",
           "the Wolk mirror: demand the N *would* pick up, inferred from the",
           "worlds where it already stops (night + weekend).",
           "",
           f"coverage: schedule calls over {calls['date'].dt.date.nunique()} days "
           f"({n_wd_days} wd / {n_we_days} we); N-trip table = S-bound x2;",
           f"OD 2026 = 8 weekly chunks ({od_days} days).",
           "",
           "=== 1. CALLS AT 8 ST-NYU per day (both directions, schedule file) ==="]
    days = np.where(calls["is_wknd"], n_we_days, n_wd_days)
    per_day = (calls.groupby(["daytype", "Trip Line"])
               .apply(lambda x: len(x) / x["date"].dt.date.nunique(), include_groups=False))
    out.append(per_day.round(1).to_string())

    out += ["", "=== 2. 8 ST OD per service day (boardings / alightings, 2026 OD) ==="]
    od_per_day = (s_od.groupby(["daytype", "kind"])["estimated_average_ridership"].sum()
                  / s_od.groupby(["daytype", "kind"])["od_days"].max())
    out.append(od_per_day.round(0).unstack().to_string())

    out += ["", "=== 3. PER-CALL N+Q RIDERSHIP in the windows where N is local ==="]
    out.append("   (OD boardings at 8 St x N+Q call share / N+Q calls; R/W share subtracted)")
    for label, dt, night in (("weekday NIGHT (22-06)", "weekday", True),
                             ("weekday DAY (06-22, current express world — REFERENCE)", "weekday", False),
                             ("weekend ALL day", "weekend", None),
                             ("weekend NIGHT (22-06)", "weekend", True),
                             ("weekend DAY (06-22)", "weekend", False)):
        r = window_b(s_od, calls, dt, night)
        out.append(f"   {label:48s} board {r['board']:8.1f}/call   alight {r['alight']:8.1f}/call")

    b_wd_night = window_b(s_od, calls, "weekday", True)["board"]
    b_we_day = window_b(s_od, calls, "weekend", False)["board"]
    a_wd_night = window_b(s_od, calls, "weekday", True)["alight"]
    a_we_day = window_b(s_od, calls, "weekend", False)["alight"]
    wb_day = window_b(s_od, calls, "weekday", False)
    we_all = window_b(s_od, calls, "weekend", None)
    b_wd_day, a_wd_day = wb_day["board"], wb_day["alight"]
    b_we_all, a_we_all = we_all["board"], we_all["alight"]

    out += ["", "=== 4. COUNTERFACTUAL: N local, WEEKDAY (hours 06-22) ==="]
    out.append("   new boardings(hour) = N trips(hour, both dirs) x per-call level")
    out.append("   SCENARIOS (per-call level taken flat from an observed window):")
    out.append("     S1 'night-level'  : b from weekday-NIGHT window (floor)")
    out.append("     S2 'wknd-level'   : b from weekend-DAY window")
    out.append("     S3 'station-parity': b from weekday-DAY reference (R/W-scale;")
    out.append("         every local train through 8 St rides ~this level, so the")
    out.append("         local N should too — the most defensible headline)")
    out.append("   SENSITIVITY: S3 also computed hour-shape-weighted (AM/PM peaks).")

    wd = trips[trips["daytype"] == "weekday"].set_index("hour")
    od_wd = s_od[(s_od["daytype"] == "weekday") & (s_od["kind"] == "board")]
    od_by_hour = (od_wd.groupby("hour")["estimated_average_ridership"].sum()
                  / max(float(s_od[(s_od['daytype'] == 'weekday') & (s_od['kind'] == 'board')]
                              ['od_days'].max()), 1))
    shape = (od_by_hour / max(od_by_hour.sum(), 1)).reindex(range(24), fill_value=0)
    shape = shape / max(shape.sum(), 1e-9)  # sums to 1 over 24h

    scen_b = {"S1": b_wd_night, "S2": b_we_day, "S3": b_wd_day}
    scen_a = {"S1": a_wd_night, "S2": a_we_day, "S3": a_wd_day}

    rows = []
    for h in range(6, 22):  # daytime service window
        rows.append((h, wd["both_dirs"].get(h, 0)))
    t = pd.DataFrame(rows, columns=["hour", "n_trips_both_dirs"])
    for sc in ("S1", "S2", "S3"):
        t[f"new_board_{sc}"] = t["n_trips_both_dirs"] * scen_b[sc]
        t[f"new_alight_{sc}"] = t["n_trips_both_dirs"] * scen_a[sc]
    t["new_board_S3shaped"] = (t["n_trips_both_dirs"] * scen_b["S3"]
                               * t["hour"].map(shape) / max(shape.loc[6:21].mean(), 1e-9))
    t["new_alight_S3shaped"] = (t["n_trips_both_dirs"] * scen_a["S3"]
                                * t["hour"].map(shape) / max(shape.loc[6:21].mean(), 1e-9))
    out.append(t.round(0).to_string(index=False))
    out += ["", "   DAILY TOTALS (new riders per weekday day, hours 06-22):"]
    for sc in ("S1", "S2", "S3", "S3shaped"):
        bcol, acol = f"new_board_{sc}", f"new_alight_{sc}"
        out.append(f"   {sc:9s}: +{t[bcol].sum():8,.0f} boardings  "
                   f"+{t[acol].sum():8,.0f} alightings  "
                   f"(total {t[bcol].sum()+t[acol].sum():,.0f} touches)" +
                   ("" if sc != "S3shaped" else "   [peak-weighted sensitivity]"))
    n_trips_wd = wd["both_dirs"].sum()
    wd_od_days = float(s_od[(s_od["daytype"] == "weekday") &
                            (s_od["kind"] == "board")]["od_days"].max())
    wd_board_od = (s_od[(s_od["daytype"] == "weekday") & (s_od["kind"] == "board")]
                   ["estimated_average_ridership"].sum() / wd_od_days)
    out += ["", f"   N trips per weekday (both dirs, all-day): ~{n_trips_wd:,.0f}",
            f"   per-train check: S1 = {b_wd_night:.1f}, S2 = {b_we_day:.1f}, "
            f"S3 = {b_wd_day:.1f} boardings/train",
            f"   total 8 St OD boardings (wd, current) = {wd_board_od:,.0f}/day  <- "
            f"new-rider share vs. current station volume"]

    out += ["", "=== CAVEATS (read before quoting any number) ===",
            " - per-call ridership assumed flat across hours within a scenario",
            "   (only the OD *shape* rescales hours); reality has AM/PM peaks",
            " - R/W share subtracted by call COUNT, not ridership; R/W may carry",
            "   heavier per-train loads (they are the all-day local services)",
            " - N-trip table is S-bound x2 (symmetry assumption)",
            " - OD = MTA *estimate* of avg ridership (AFC-sampled); chunk-based",
            "   2026 file covers 8 weekly snapshots only",
            " - this counts boardings the N would ADD at 8 St; it does NOT yet",
            "   count induced trips (mode shift from bus/shuttle/walk) or the",
            "   system cost (dwell x every N rider) — that is Phase 4/5.",
            " - the weekend-day per-call level bakes in campus-adjacent",
            "   weekend demand; weekday daytime (student + office) may sit between."]

    rpt = PROC / "latent_demand_report.txt"
    rpt.write_text("\n".join(out))
    print("\n".join(out))
    print(f"\n[written {rpt}]")


if __name__ == "__main__":
    sys.exit(main())
