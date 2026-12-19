# Phase 9: Presentation, demo script and README

**Owner:** B | **Priority:** must | **Time box:** 60 min | **Depends on:** P4 numbers, P5 dashboards (P6/P8 for polish) | **Unblocks:** nothing (this is the delivery)

## Goal
Everything needed to win the room: a short deck, a rehearsed 3-minute live demo with a backup, answers to the likely questions, and a README that a judge can follow cold.

## In scope
1. `presentation/deck.md`: slide-by-slide outline (copy into Slides/Keynote; speaker notes included). Suggested 10 slides:
   1. Title and one-line pitch ("cut about 90% of the bill, lose no signal, proven live").
   2. The problem: the four noise sources with real numbers from `reports/before.json`.
   3. What we found in the code (the traps: per-request labels, lazy counter, silent 200, PII).
   4. Architecture: Alloy as the gatekeeper (diagram from `project.md` section 2).
   5. Metrics: labels removed, RED and INR still exact.
   6. Logs: noise dropped, PII masked, audit kept.
   7. Traces: spanmetrics before sampling, quality-aware tail sampling.
   8. Alerts: from constant paging to symptom alerts, including the silent-200 detector.
   9. Before vs after (dashboard screenshot + `RESULTS.md` table + invariants passed).
   10. Live demo, then recorder idea / roadmap and close.
2. `presentation/demo-script.md`: second-by-second script for 3 minutes (what to click, what to say, the exact commands), a **Plan B** if the live stack misbehaves (recorded dashboard from P8, screenshots), and a reset checklist.
3. `presentation/qa.md`: 15 likely judge questions with short honest answers (what is sacrificed by sampling, how you know nothing is lost, PII handling, scale-out limits of tail sampling, why 10%, cost assumptions, what you would do next).
4. `presentation/assets/`: screenshots of the three dashboards and the Alloy graph, the sample log before/after pair, one trace waterfall (placed by B; images supplied by P5/P8).
5. `presentation/video-plan.md`: shot list for a 90-second backup screen recording.
6. `README.md` rewrite: what this is, quickstart, architecture, how to reproduce before/after (`make before`, `make after`, `scripts/measure.py`), the invariants, results table (paste `reports/RESULTS.md`), mcp-grafana pointer to `docs/mcp/`, known limits, and the `phases/` map for contributors.

## Out of scope
- Inventing numbers: every figure comes from `reports/*.json`. If a target was missed, say so; honesty scores better than a claim that fails a judge's check.
- New features, config changes, dashboards (other phases).
- Marketing fluff beyond one clear sentence per slide.

## Files owned
`presentation/**`, `README.md`.

## Steps
1. Branch `phase-9/presentation`. Draft deck and script early with placeholders, fill with numbers when P4 lands.
2. Dry-run the demo script with the real stack; time it. Cut to 3 minutes.
3. Do one run with the teammate playing the judge: they trigger a fault with `POST /admin/fault` and ask a question from `qa.md`.
4. Record the backup video.

## Acceptance criteria
- Deck and demo script contain only measured numbers, each traceable to `reports/`.
- A person who has never seen the project can reproduce the before/after from the README in under 15 minutes.
- The demo script has been timed at 3 minutes or less, with a working Plan B.
- `qa.md` covers: sampling trade-offs, PII, silent mismatch detection, how zero blind spots is proven, and limits.

## Risks and fallbacks
- Numbers not final until P4 lands: keep placeholders marked `TODO(P4)` and grep for them before the final gate.
- Live demo fails on the day: switch to Plan B within 10 seconds, with no apologising.
