#!/usr/bin/env python
"""Config-driven Socrata OData downloader for data.ny.gov.

Pulls a dataset row-by-row-set through the OData endpoint
(https://data.ny.gov/resource/{id}.json) with `$where`/`$limit`/`$offset`
paging, retries on HTTP errors and Socrata 500 JSON blobs, and resumes
from a state file.

Usage:
  ./.venv/bin/python src/ingest/pull_oadata.py src/ingest/jobs/od_2026.json

Job file fields:
  dataset        Socrata id, e.g. "28vm-gjqr"
  out            output CSV path (relative to repo root)
  state          state JSON path (default: <out>.state.json)
  select         comma-joined SoQL select list
  where_prefix   SoQL conditions applied to every page
  month_column   column name used to scope per month (default "month")
  months         list of month values to pull
  page_size      rows per request (default 10000)
  pause          seconds between requests (default 0.3)

NOTE (data.ny.gov SoQL dialect): use `=` for equality and `contains(col,"x")`;
`eq` is REJECTED; params must be `$`-prefixed or they are silently ignored.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://data.ny.gov/resource/{ds}.json"


def fetch(url: str, tries: int = 6):
    """GET url; return parsed JSON list or None after exhausting retries."""
    last_err = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "8th-street-research/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
            data = json.loads(raw)
            if isinstance(data, dict) and data.get("error"):
                last_err = f"socrata error: {data.get('message')}"
            else:
                return data
        except Exception as e:  # URLError, timeout, JSON decode
            last_err = repr(e)
        time.sleep(min(60, 2 * (2 ** attempt)))
    raise RuntimeError(f"failed after {tries} tries: {last_err}")


def run(job_path: str) -> None:
    job = json.loads(Path(job_path).read_text())
    ds = job["dataset"]
    out = ROOT / job["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    state_path = ROOT / job.get("state", str(out) + ".state.json")
    page_size = int(job.get("page_size", 10000))
    pause = float(job.get("pause", 0.3))
    select = job.get("select", "*")
    where_prefix = job.get("where_prefix", "")
    month_column = job.get("month_column", "month")

    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    done: dict = state.get("done", {})
    partial: dict = state.get("partial", {})  # month -> offset next to fetch

    t0 = time.time()
    months = ["all"] if "all" in job["months"] else job["months"]
    for m in months:
        mkey = str(m)
        if mkey in done:
            print(f"[{ds}] month {m}: already done ({done[mkey]} rows)", flush=True)
            continue
        offset = int(partial.get(mkey, 0))
        if mkey == "all":
            where = where_prefix or "1 = 1"
        else:
            where = (f"{where_prefix} and {month_column} = {m}"
                     if where_prefix else f"{month_column} = {m}")
        q = {
            "$where": where,
            "$select": select,
            "$limit": str(page_size),
            "$offset": str(offset),
        }
        url = BASE.format(ds=ds) + "?" + urllib.parse.urlencode(q)
        month_rows = 0
        while True:
            rows = fetch(url)
            if not isinstance(rows, list):
                raise RuntimeError(f"non-list response: {str(rows)[:200]}")
            if rows:
                import csv
                need_header = not out.exists() or out.stat().st_size == 0
                with open(out, "a", newline="") as f:
                    w = csv.writer(f)
                    if need_header:
                        w.writerow(rows[0].keys())
                    for row in rows:
                        w.writerow(list(row.values()))
                month_rows += len(rows)
            if len(rows) < page_size:
                break
            offset += page_size
            partial[mkey] = offset
            state["partial"] = partial
            state_path.write_text(json.dumps(state))
            if month_rows % 100000 < page_size:
                print(f"[{ds}] month {m}: {month_rows} rows "
                      f"(elapsed {time.time()-t0:.0f}s)", flush=True)
            time.sleep(pause)
            url = BASE.format(ds=ds) + "?" + urllib.parse.urlencode(
                {**q, "$offset": str(offset)})
        done[mkey] = month_rows
        partial.pop(mkey, None)
        state.update({"done": done, "partial": partial})
        state_path.write_text(json.dumps(state))
        print(f"[{ds}] month {m}: DONE {month_rows} rows "
              f"(elapsed {time.time()-t0:.0f}s)", flush=True)
    print(f"[{ds}] all done in {time.time()-t0:.0f}s; output {out}", flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
