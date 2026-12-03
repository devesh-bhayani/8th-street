# 8th Street — should the N stop at 8 St–NYU?

An operations-research and data-analysis case for adding weekday N-train service at
8 St–NYU (the N currently skips it while the R/W stop). Two acts: a rider-welfare
simulation of seven service scenarios (Act One), and a measurement, from real OD
data, of what a service change like this actually does to ridership (Act Two).

## The verdict (locked, 2026-12-01)

The measured ridership response to a real 2026 add-service change at already-served
stops is **small: about −1.5% [−2.0..−1.0]** — under a pre-set 3-band decision
rule this is **Band 1 (≤10%): latent-demand claims fall out of the case.** The 8 St
decision is therefore a **time-savings case, not a demand-creation case**:

| Scenario | Annual net rider welfare (Band-1 ledger) |
|---|---|
| **D** — R/W headways ×0.5 | **≈ +$26.3M/yr** — the largest lever, never relied on induced demand |
| **B** — N starts stopping at 8 St (R/W keep it) | **small net loss** — its old positive was entirely the dropped latent carrier |
| **C** — N runs lower-local (8 St–Canal–Whitehall), R/W keep the stop | **small net loss** — same latent-carrier story |
| **G** — both at once: N adds 8 St **and** R/W drop it | **≈ +$3.4M/yr captured-only** (was ≈ +$31.0M latent-inclusive) |
| **F** — kill the R/W stop (the "Wolk" proposal) | ≈ −$8.8M/yr — dominated |
| **E** — an 8 St shuttle | exactly $0 |

## The measurement that locked it

The mid-2026 Broadway re-plan (the MTA's own, not ours) moved service at 62
anchor complexes. We difference-in-differenced **31.6M measured OD rows**
(Jan–Oct, one Monday-anchored week per month, every affected station-pair cell)
against a **no-re-plan 2025 twin** on the identical anchors. Every source file is
per-month count-gated against the API: W-2026 (10/10) and the two 2025 twins
(20/20) are exact-to-API (0.0000% drift); R-2026 runs 710 of 20.6M rows short
(0.0034%) — Socrata republish drift between file freeze and recount, documented
in the data dictionary.

![2026 vs 2025 DID, forest plot](viz/v2_did_forest.png)

Two takeaways. **(1) The detector works:** Borough Hall, a *pure add* (a stop that
gained service it never had), is the only bucket that separates from its 2025 twin —
+4.4% vs −1.4%, CIs far apart. The machine has the power to see real demand
responses. **(2) At already-served stops the response is ≈ 0:** the 8 St analog
(B1 midtown adds) moves +1.0 pp year-over-year — exactly the same gap its own
placebo spec shows — i.e., background drift, not the re-plan. Even the most
generous sensitivity is +2.0%, and removals bite ~3× harder than adds (−12.8%):
riders mode-shift; they are loss-averse to service. Every reading sits 10× from the
10% band boundary.

## The welfare ledger

![Scenario welfare, Band-1 ledger](viz/scenarios_welfare.png)

Canonical choice model (measured GTFS + walk graph + OD demand, 120 s dwell,
VoT $10/h): **D is the no-regret lever; G's case is the ~5–6 min/day door-to-door
saving for riders it directly serves, net of the delay it adds to through-riders.**
Two ledgers are kept strictly separate: the one-rider door-to-door view (what a
single 8 St rider gains or loses, the model's `wp=1`) and the system-wide sum over
all affected riders (`wp=2`).

## Honest caveats

- Ranges, not points; the 2025 twins land at −2.0…−2.5% (a persistent fall
  seasonal dip), so year-over-year differences are descriptive point arithmetic,
  not tested interactions (PLAN §8.11b).
- The re-plan's effective date is unknown within (Jul 10, Oct 5]; the main spec is
  safe under every candidate, the Jul/Aug sensitivities straddle.
- The latent-demand streams in B/C/G were an explicit upper bound (f_new = 0.5);
  the measurement says the real-world analogue of f_new is ≈ 0 at already-served
  stops — that is what cut G from $31M to $3.4M.

## Repo map

- `PLAN.md` — living research plan and session log (the full narrative; §8.7–§8.11b)
- `data/DATA_DICTIONARY.md` — every dataset, provenance, verification stats, gotchas
- `src/` — ingest (Socrata/OData pullers), geo, demand, analysis (DID ladder), simulation (A–G), viz
- `reports/scenarios_report.txt` · `data/processed/latent_ml_v2_report.txt` — the two canonical runs
- `viz/` — the two charts above (`./.venv/bin/python src/viz/final_charts.py` regenerates them)
