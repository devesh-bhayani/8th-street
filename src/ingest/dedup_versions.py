#!/usr/bin/env python
"""
Version dedup + exact-row dedup for MTA planning-file pulls.

The 8.4 GB 2026 planning file is a union of ~130 schedule_file_number
re-issues with overlapping dates (measured session 18: line 1 v001∩v003
= 8 dates, A v001∩v012 = 19/21, 6X v001∩v051 = 14/14): the same
(trip_line, service_date) appears once per version that re-issued it.
Without dedup the world would sample re-issued rows as if they were
separate trips.

Rule 1 (locked session 18): per (trip_line, service_date) keep ONLY the
version with the most rows — the operative published timetable for that
date. Ties break to the higher schedule_file_number (latest re-issue).

Rule 2 (added session 21): drop EXACT-duplicate rows (all 16 columns
equal, keep first). The MTA 2026 file's 05/12/2026 re-issues contain
every (train, dir, stop) call TWICE — measured rows/call = 2.00 in
EVERY version of every line on 05/12 vs 1.00 on 05/11 (the file
generator duplicated the calls; the two copies are interleaved, not
adjacent, so a consecutive-row dedup would miss them). Rule 1's
most-rows tie-break cannot discriminate, so the duplicates must be
collapsed explicitly. 05/12 is the only affected date (anomaly scan of
per-date trip counts, session 21); the rep-day (March) world is
unaffected, and full-file medians are invariant to uniform duplication —
the rule keeps the file honest for any future analysis.

Streaming passes (files are multi-GB):
  pass 1: count rows per (line, date, version) -> winner per (line, date)
  pass 2: keep rows whose version wins, in original order
  pass 3: drop exact-duplicate rows (pandas RAM; ~12 GB peak on the
          27M-row 2026 file, a few minutes; skipped if none found)

Usage:
  ./.venv/bin/python src/ingest/dedup_versions.py <in> <out> [--check]
  ./.venv/bin/python src/ingest/dedup_versions.py --rows <in> [out]
      (--rows runs pass 3 only; out defaults to in-place)
Expected: the 2026 file removes the re-issue duplicates + the 05/12
call-doubling; the 2025 Socrata file is expected to be a single version
with zero exact duplicates (--check should report ~0 removed — the no-op
safety net).
"""
from __future__ import annotations

import csv
import os
import sys
import time
from collections import Counter


def dedup_rows(path: str, out_path: str | None = None) -> int:
    """Pass 3 — drop exact-duplicate rows (all 16 cols equal, keep first),
    preserving row order and column order. out_path=None -> in-place
    (write temp, atomic rename). Returns the number of rows removed.
    """
    import pandas as pd
    t0 = time.time()
    cats = {"service_date", "service_code", "line", "trip_line",
            "direction", "stop_order", "gtfs_stop_id", "date_difference",
            "revenue_service", "path_id", "schedule_file_number",
            "origin_gtfs_stop_id", "destination_gtfs_stop_id"}
    df = pd.read_csv(path, dtype={c: "category" for c in cats},
                     low_memory=False)
    n0 = len(df)
    dup = df.duplicated(keep="first")
    n_dup = int(dup.sum())
    print(f"pass3 (row dedup): {n0:,} rows, {n_dup:,} exact duplicates "
          f"({n_dup / max(n0, 1):.2%}); {time.time() - t0:.0f}s", flush=True)
    if n_dup:
        df = df[~dup]
        target = out_path if out_path else path
        tmp = target + ".rows_tmp"
        df.to_csv(tmp, index=False)
        os.replace(tmp, target)
        print(f"pass3: wrote {len(df):,} rows -> {target}")
    return n_dup


def main() -> None:
    args = sys.argv[1:]
    rows_only = False
    if args and args[0] == "--rows":
        rows_only = True
        args = args[1:]
    if not args:
        raise SystemExit("usage: dedup_versions.py <in> <out> [--check] | "
                         "--rows <in> [out]")
    in_path = args[0]
    out_path = args[1] if len(args) > 1 else None
    check = "--check" in args

    if rows_only:
        if out_path is None:
            dedup_rows(in_path, None)
        else:
            dedup_rows(in_path, out_path)
        return

    # ---------------- pass 1: per-version counts, then winners
    t0 = time.time()
    counts: Counter = Counter()          # (line, date, version) -> rows
    n = 0
    with open(in_path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        header = next(r)
        i_line = header.index("trip_line")
        i_date = header.index("service_date")
        i_ver = header.index("schedule_file_number")
        for row in r:
            if len(row) != len(header):
                continue
            n += 1
            counts[(row[i_line], row[i_date], row[i_ver])] += 1
            if n % 5_000_000 == 0:
                print(f"  pass1 {n/1e6:.0f}M rows, {time.time()-t0:.0f}s",
                      flush=True)
    print(f"pass1 done: {n:,} rows, {len(counts)} (line,date,version) keys, "
          f"{time.time()-t0:.0f}s")

    # winner per (line, date): most rows; tie -> higher version number
    by_ld: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for (line, date, ver), c in counts.items():
        by_ld.setdefault((line, date), []).append((c, ver))
    winner: dict[tuple[str, str], str] = {
        ld: max(lst, key=lambda t: (t[0], t[1]))[1]
        for ld, lst in by_ld.items()
    }

    # ---------------- pass 2: keep winning rows, original order
    t1 = time.time()
    kept = 0
    with open(in_path, newline="", encoding="utf-8") as f, \
            open(out_path, "w", newline="", encoding="utf-8") as fo:
        r = csv.reader(f)
        header = next(r)
        i_line = header.index("trip_line")
        i_date = header.index("service_date")
        i_ver = header.index("schedule_file_number")
        w = csv.writer(fo)
        w.writerow(header)
        for row in r:
            if len(row) != len(header):
                continue
            if row[i_ver] == winner.get((row[i_line], row[i_date]), None):
                w.writerow(row)
                kept += 1
        print(f"pass2 done: {kept:,} kept of {n:,} "
              f"(-{n-kept:,}), {time.time()-t1:.0f}s -> {out_path}")

    # ---------------- pass 3: exact-duplicate rows (the 05/12 artifact)
    dedup_rows(out_path, out_path)

    # ---------------- report
    removed = n - kept
    if check:
        multi = Counter()
        for (line, date), lst in by_ld.items():
            if len(lst) > 1:
                multi[line] += 1
        print("\nper-line multi-version dates (dates with >1 version):")
        for line, d in sorted(multi.items()):
            print(f"  {line}: {d}")
        print(f"total: {sum(multi.values())} (line,date) pairs with >1 version; "
              f"{removed:,} rows removed ({removed/max(n,1):.1%})")
        dates = {d for (l, d) in by_ld}
        print(f"dates covered: {len(dates)} ({min(dates)} .. {max(dates)})")


if __name__ == "__main__":
    main()
