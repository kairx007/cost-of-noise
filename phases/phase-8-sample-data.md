# Phase 8: Sample data and recorded before/after

**Owner:** A | **Priority:** should | **Time box:** 45 min | **Depends on:** P4 (reports exist) | **Unblocks:** P9

## Goal
Convince judges even if the live stack is slow, cold or flaky: a deterministic sample dataset and a recorded before/after dashboard that works on a fresh `docker compose up`,
plus a script that uploads before and after sample data into the stack so the difference is visible side by side.

## In scope
1. `sample-data/workload.json`: the deterministic workload (seed, request count, mix of corridors and tiers, which requests are high-value, fault timeline). Used by P4 and P9.
2. `sample-data/snapshots/`: copies of `before.json` and `after.json` (from `reports/`), plus CSVs for charting (`series.csv`, `log_bytes.csv`, `spans.csv`, `alerts.csv`).
3. `sample-data/logs/before.jsonl` and `after.jsonl`: a small sample of real log lines from each run (synthetic PII only, `@example.in`) showing, side by side, raw lines with DEBUG, `/health` and emails vs the redacted, filtered result.
4. `sample-data/traces/`: one retained error trace and one healthy trace that was dropped, as JSON excerpts for the deck.
5. `scripts/seed_sample_data.py`: uploads the sample logs to Loki **directly** (push API, bypassing Alloy) as streams labelled `dataset="sample_before"` and `dataset="sample_after"`, so Explore shows both. Idempotent; prints how to query them.
6. `telemetry/grafana/dashboards/recorded-before-after.json` (uid `recorded-before-after`): panels fed from the `testdata` datasource (CSV content embedded) showing before vs after series, log bytes, spans and alerts, plus a "kept vs dropped" table. Works with an empty stack.

## Out of scope
- Re-running the measurements (P4) or changing the numbers by hand. Everything here is derived from `reports/*.json`; regenerate rather than edit.
- Pushing sample metrics or traces into Prometheus/Tempo (clock and cardinality side effects). Keep upload to logs only.
- Real customer data. All PII in samples is synthetic.
- The live dashboards (P5).

## Files owned
`sample-data/**`, `scripts/seed_sample_data.py`, `telemetry/grafana/dashboards/recorded-before-after.json`, `docs/published/p8.md`.

## Steps
1. Branch `phase-8/sample-data`. Build `snapshots/` from `reports/`.
2. Extract log and trace samples from the legacy and optimized runs.
3. Write the seed script; test with `python scripts/seed_sample_data.py` on a running stack, then query in Explore.
4. Build the recorded dashboard; verify it renders on a fresh stack with no live traffic.

## Acceptance criteria
- `python scripts/seed_sample_data.py` loads both datasets and prints working LogQL queries; running it twice does not duplicate data.
- The recorded dashboard shows before vs after with the same numbers as `reports/RESULTS.md`.
- The sample log pair makes the redaction and filtering obvious in under 10 seconds of looking.

## Risks and fallbacks
- TestData CSV scenario unavailable: render the numbers as a Text panel with a Markdown table and keep the CSVs as downloadable proof.
- Loki rejects old timestamps: use timestamps within the last hour at upload time.
