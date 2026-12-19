# Phase 5: Grafana dashboards

**Owner:** B | **Priority:** must | **Time box:** 60 min | **Depends on:** P0, `docs/contracts.md`; real data from P1/P2/P3 for polish | **Unblocks:** P9

## Goal
Three provisioned dashboards (JSON as code) that tell the story on screen: **what we saved**, **is the business healthy**, **what is broken right now**.

## In scope
1. `cost-of-noise.json` (uid `cost-of-noise`), the money slide:
   - Active series: frozen **before** value (from `reports/before.json`, entered as a constant) vs live **after**, with percent saved.
   - Log bytes/s: gross (bytes-in counter from P2) vs net (bytes-out), percent saved. Spans/s received vs exported, percent saved.
   - Alerts: notifications before vs after.
   - Rupee cost panel with dashboard variables `$price_per_gb_logs`, `$price_per_gb_traces`, `$price_per_1k_series` (defaults clearly labelled as assumptions to be set from the vendor's current price list).
   - "What we kept" row: percent of error, slow, high-value and mismatch traces retained.
2. `service-health.json` (uid `service-health`): RED per service and corridor from the recording rules and spanmetrics, INR volume vs settled INR, p50/p95/p99, fault gauge shown only as an **annotation**. Exemplars enabled on latency panels; panel links to Explore.
3. `incident-triage.json` (uid `incident-triage`): firing alerts at the top, the four fault signatures side by side (5xx ratio, p95, settlement gap, fraud error ratio), a Loki panel of WARN/ERROR/audit with the trace-id derived link, and a Tempo panel for recent error/slow traces.
4. Use only series that exist: names come from `docs/contracts.md` and `docs/published/p2.md`/`p3.md`. Confirm every panel returns data after a replay.

## Out of scope
- Recorded/offline before-after dashboard (P8 owns `recorded-before-after.json`).
- Changing datasources (P0), alert rules (P3), Alloy (P2).
- Pixel-perfect design. Clear and readable on a projector is the bar.
- Plugins that need installing.

## Files owned
`telemetry/grafana/dashboards/cost-of-noise.json`, `service-health.json`, `incident-triage.json`.

## Steps
1. Branch `phase-5/dashboards`. Build panels in the Grafana UI against the running stack, export JSON, set `uid`, `title`, `tags`, `refresh`, time range `now-15m`. Provisioned JSON must not contain a numeric `id`.
2. Re-provision by restarting Grafana (or wait for the provider interval). Verify each dashboard loads with no "No data" except where noted.
3. Capture screenshots for P9 into `presentation/assets/` **only via P9's owner**: post the images on the P9 issue or give them to B's presentation work (same owner, so B can place them directly).

## Acceptance criteria
- All three dashboards provision automatically on `docker compose up`.
- After a replay, every panel shows data; the cost dashboard shows non-zero percent saved for series, log bytes and spans.
- Clicking an exemplar on a latency panel opens the trace in Tempo; from the trace, the logs link works.
- No panel queries a banned label or the fault gauge as an alert source.

## Risks and fallbacks
- Exemplars unavailable: show the trace link via the Loki derived field only and note the limit.
- "Before" live view unavailable: use the frozen `before.json` constants plus the recorded dashboard from P8 for the side by side.
