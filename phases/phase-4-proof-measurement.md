# Phase 4: Measurement and proof invariants

**Owner:** A | **Priority:** must | **Time box:** 60 min | **Depends on:** P1 and P2 running (needs both stacks) | **Unblocks:** P5, P8, P9

## Goal
Produce trustworthy numbers: a frozen **before** run, an **after** run on the same code and workload, and automated checks that prove nothing important was lost.
This is what turns "we cut stuff" into a qualifying submission.

## In scope
1. `scripts/measure.py <label>`: runs a fixed workload (seeded traffic-gen, N minutes, default 5), then writes `reports/<label>.json` in the schema of `docs/contracts.md` section 10:
   head series, series of the two main counters, samples/s, Loki bytes and lines and DEBUG lines and PII matches (`bytes_over_time`, LogQL), spans received/exported per second, alert notification count.
   Reads names published in `docs/published/p2.md` and `p3.md`.
2. `scripts/verify_invariants.py`: four checks that write their result into the report and exit non-zero on failure:
   - **INR exact:** sum of successful `amount_inr` in the traffic journal equals `increase(fintech_payment_volume_inr_total{status="ok"})` over the window; request counts match.
   - **Interesting traces kept:** every journal entry classed error, slow, high-value or mismatch is found in Tempo by `fintech.tx_id`; healthy are found at roughly 5-15%.
   - **PII zero:** LogQL (and a Tempo search) for the email and card patterns returns nothing, after a run that deliberately emitted them (canary).
   - **Audit complete:** every `SILENT_SETTLEMENT_MISMATCH` in the journal has a Loki line with a trace id.
3. Capture `reports/before.json` with `make before`, then `reports/after.json` with `make after`. **Commit both.**
4. Generate `reports/RESULTS.md` (table: before, after, percent saved, invariants pass/fail) from the two JSON files. P9 pastes it into the README and deck.
5. Extend `.github/workflows/ci.yml`: add `alloy validate`/`alloy fmt --test` (Alloy container), `promtool check rules`, YAML/JSON lint of provisioning and dashboards, and `pytest`. Keep the existing jobs.

## Out of scope
- Changing the pipeline, services or alerts to make a number look better. If a check fails, file an issue against the owning phase.
- A full load/benchmark suite or long soak tests. 5-minute windows are enough.
- Cost in rupees (P5 does the pricing variables; P4 only supplies bytes, series and spans).
- Dashboards (P5) and recorded sample data (P8).

## Files owned
`scripts/measure.py`, `scripts/verify_invariants.py`, `reports/**`, `.github/workflows/ci.yml`, `docs/published/p4.md`.

## Steps
1. Branch `phase-4/measurement`. Wait for P1 (journal, `TRAFFIC_SEED`) and P2 to be on `main`.
2. `make before`, run `scripts/measure.py before` (keep the stack small: shorten the window if Prometheus nears its memory limit; high cardinality is the point).
3. `make after`, `scripts/measure.py after` and `scripts/verify_invariants.py`.
4. Run the replay once under `after` to capture the number of alert notifications and the invariants during faults.
5. Generate `RESULTS.md`; update CI; push.

## Acceptance criteria
- `reports/before.json` and `reports/after.json` exist, follow the schema and come from the same seed.
- Measured reductions are reported honestly (even if they miss the targets in `project.md` section 5; record the reason).
- All four invariants pass in `after`. A failure blocks the merge of the phase that caused it.
- CI runs the new checks and passes on `main`.

## Risks and fallbacks
- Legacy profile overloads Prometheus: shorten the window to 2-3 minutes and say so in `RESULTS.md`.
- Tempo search by attribute is slow or unsupported on the pinned Tempo: fall back to trace-by-id using the journal's trace ids (the traffic-gen can record the `traceparent` or the response can expose the trace id).
