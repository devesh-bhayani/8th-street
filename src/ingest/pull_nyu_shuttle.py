#!/usr/bin/env python
"""
NYU campus shuttle — pull the PUBLISHED schedules (the intervention-E baseline).

Sources
  nyu.edu "University Transportation — Routes and Schedules" (pulled 2026-10-24):
    https://www.nyu.edu/life/travel-and-transportation/university-transportation.html
    .../routes-and-schedules.html · .../route-e.html · .../route-w.html
  The schedules live in public Google Sheets ("anyone with the link"), exported
  to CSV without auth via https://docs.google.com/spreadsheets/d/{id}/export?format=csv:
    Route E Mon-Thu   1shK20dC2NbZu87IAejKz6AG3Bylm8DUKZjoqBIUsipQ
    Route E Friday    1rD9DAfBdaVqnZF8ubHju-gJxl8GSW4ETXMhEECy42rU
    Route E summer    1ZWj5NJS0FgPbBGb56EinwsLZCLpZcPpNdIC2RKRTako
    Route W weekend   15a2dYG8jU1ondCk7accxpBOvCbBxnZMrG6eOhho8LRM
  Live positions: nyu.passiogo.com is a JS app (firebasejs 8 + websockets) whose
  Firebase backend was found dead in session 8 — so the PUBLISHED SCHEDULES are
  the source of record here, not measured positions.

Sheet format (all 4): one row per trip; columns = stops in circuit order; cells
= the scheduled time the bus is at that stop ("7:05 AM"); "-" / blank = the
trip doesn't touch that stop (half-loop trips). The header row is the first
row whose first cell starts with "715 Broadway". Column counts differ per sheet
(11 / 13 / 17) and the Friday sheet has one row listed out of order — the
analysis (src/geo/shuttle_nyu.py) handles all of it.

Outputs
  data/raw/shuttle/route_e_mthu_schedule.csv · route_e_fri_schedule.csv ·
  route_e_summer_schedule.csv · route_w_schedule.csv      (raw exports)
  data/raw/shuttle/shuttle_meta.json                     (stops/dates/provenance)

Run: ./.venv/bin/python src/ingest/pull_nyu_shuttle.py
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from datetime import datetime

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(PROJECT, "data", "raw", "shuttle")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

PAGES = {
    "index": "https://www.nyu.edu/life/travel-and-transportation/university-transportation/routes-and-schedules.html",
    "route_e": "https://www.nyu.edu/life/travel-and-transportation/university-transportation/routes-and-schedules/route-e.html",
    "route_w": "https://www.nyu.edu/life/travel-and-transportation/university-transportation/routes-and-schedules/route-w.html",
    "overview": "https://www.nyu.edu/life/travel-and-transportation/university-transportation.html",
}

SHEETS = {
    "route_e_mthu_schedule.csv": {
        "days": "Monday-Thursday (academic year)",
        "sheet_id": "1shK20dC2NbZu87IAejKz6AG3Bylm8DUKZjoqBIUsipQ",
    },
    "route_e_fri_schedule.csv": {
        "days": "Friday (academic year)",
        "sheet_id": "1rD9DAfBdaVqnZF8ubHju-gJxl8GSW4ETXMhEECy42rU",
    },
    "route_e_summer_schedule.csv": {
        "days": "Monday-Friday (summer, limited service)",
        "sheet_id": "1ZWj5NJS0FgPbBGb56EinwsLZCLpZcPpNdIC2RKRTako",
    },
    "route_w_schedule.csv": {
        "days": "Saturday-Sunday (Route W = weekend service, encompasses Routes B + E + G stops)",
        "sheet_id": "15a2dYG8jU1ondCk7accxpBOvCbBxnZMrG6eOhho8LRM",
    },
}

SERVICE_FACTS = {
    "system": "7 bus routes (A B C E F G W) with accessible shuttles across Manhattan + Brooklyn; "
              "'7 routes operating 7 a.m. to midnight during the academic term' (nyu.edu overview).",
    "route_e": "Points north of WSQ — 1st Ave medical corridor (Langone), Gramercy Green, Palladium, "
               "Third North, UHall, Stuytown, Dental, Nursing. Circuit: 715 Broadway -> 14th&Irving(EB) "
               "-> 14th&3rd -> 1st&17th -> 1st&24th -> 1st&26th -> Langone -> Lex&31st -> Gramercy "
               "-> 3rd&17th -> 14th&Irving(WB) -> 715 Broadway (~39 min full loop).",
    "route_w": "Saturday & Sunday ONLY. Adds the Route B south side (Broadway&Broome, 80 Lafayette, "
               "Centre&Broome) to the E circuit.",
    "other_routes": "A = Brooklyn (Tandon); B = south of WSQ (Lafayette/Broome halls); C = Stuytown & "
                    "points north; F = 3rd Ave express; G = Greenwich Hall. None of A/B/C/F/G has 14th St stops "
                    "-> Route E (wkdays) + Route W (wknds) is the ONLY shuttle for the 14 St axis.",
    "hub_715b": "715 Broadway stop = 'stand in front of any of the NYU buildings on the west side of "
                "Broadway between Washington Place and Waverly Place' — all routes stop here. "
                "Adjacent to 8 St–NYU (0.16 km straight-line, Phase 1).",
    "fall_2026_service_dates": {
        "first_day": "2026-09-02 (Wed, first day of campus shuttle service)",
        "last_day": "2026-12-22 (Tue)",
        "winter_break": "2026-12-23 .. 2027-01-18: NO service",
        "spring_2027_starts": "2027-01-19",
        "holidays": ["2026-09-07 Labor Day", "2026-10-12 fall break", "2026-11-26..28 Thanksgiving"],
    },
    "summer": "NYU typically operates a modified, limited Route E service (Mon-Fri) during the summer "
              "months and does NOT operate its other routes (A, B, C, F, G, W). The page carried "
              "'Currently suspended until Summer 2026' on pull date.",
    "construction_note": "effective 2026-09-28: Route E skips 1st Ave & 26th St (use 1st Ave & 24th St); "
                          "Route F changes (3rd & 11th -> 3rd & 14th; 3rd & 23rd -> 3rd & 24th).",
    "stop_discrepancy": "the official page lists '1st Ave & E 14th' but the sheets' circuit uses "
                         "'1st Ave at 17th St' (sheets are newer — treat the sheets as the circuit of record).",
    "live_map": "nyu.passiogo.com (JS app; firebasejs 8 + websockets). Session 8 found the Firebase "
                "backend dead. Schedules (not measured positions) are the source of record; a live "
                "positions collector would be a stretch follow-up.",
}


def fetch(url: str, path: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return data


def main() -> None:
    pulled = {}
    for fname, meta in SHEETS.items():
        url = f"https://docs.google.com/spreadsheets/d/{meta['sheet_id']}/export?format=csv"
        try:
            data = fetch(url, os.path.join(RAW, fname))
            md5 = hashlib.md5(data).hexdigest()
            pulled[fname] = {"url": url, "days": meta["days"], "bytes": len(data), "md5": md5,
                             "ok": True, "pulled_at": datetime.now().isoformat(timespec="seconds")}
            print(f"[ok] {fname}: {len(data)} bytes, md5 {md5}")
        except Exception as e:  # noqa: BLE001
            pulled[fname] = {"url": url, "days": meta["days"], "ok": False, "error": str(e),
                             "pulled_at": datetime.now().isoformat(timespec="seconds")}
            print(f"[FAIL] {fname}: {e}")

    meta = {
        "source_pages": PAGES,
        "pulled": pulled,
        "service_facts": SERVICE_FACTS,
    }
    with open(os.path.join(RAW, "shuttle_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    print(f"shuttle_meta.json written; {sum(1 for p in pulled.values() if p['ok'])}/{len(pulled)} sheets pulled")
    if any(not p["ok"] for p in pulled.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
