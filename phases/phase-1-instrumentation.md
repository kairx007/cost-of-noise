# Phase 1: Instrumentation and metric hygiene (source side)

**Owner:** A | **Priority:** must | **Time box:** 60 min | **Depends on:** `docs/contracts.md` only | **Unblocks:** P4 (needs it running), I1

## Goal
Clean the metrics, logs and spans **at the source**, behind `TELEMETRY_PROFILE`, so `legacy` reproduces today's noisy behaviour
and `optimized` is bounded and correct. Alloy (P2) remains the enforcement point and backstop.

## In scope
1. `TELEMETRY_PROFILE` switch in `services/common/telemetry.py`:
   - `legacy`: exactly today's label sets, PII logging, DEBUG heartbeat. (This is the "before" run. Do not "fix" anything in legacy.)
   - `optimized`: labels per `docs/contracts.md` section 3. No `user_id`, `tx_id`, `request_id`, `instance_ip` on any metric.
2. Add `corridor` and `merchant_tier` to `fintech_http_requests_total` (use `na` when a service does not know them), add `status_class`,
   add `corridor` to `fintech_payment_volume_inr_total`, add the new `fintech_payment_settled_inr_total`.
3. **Pre-initialize** `fintech_silent_settlement_mismatch_total` to 0 for all four corridors at startup, and request counters for status codes `200, 502, 503, 504` (cheap combos only).
4. `payment.authorize` span gets `fintech.merchant_tier`.
5. New WARN log `settlement_slow tx_id=... delay_s=...` in `slow_settlement` mode (gateway only).
6. `FastAPIInstrumentor.instrument_app(..., excluded_urls="/health,/metrics")` and exclude internal ASGI `send`/`receive` spans (`exclude_spans`) `[?]` confirm the argument exists in `opentelemetry-instrumentation-fastapi==0.50b0`. In `optimized` only.
7. Settled INR: increment `fintech_payment_settled_inr_total` with the settled amount only for successful payments. Mismatch mode settles `0.1x` the charge, which is what makes the ratio detector work.
8. Unit tests in `services/tests/`: label sets per profile, pre-initialized series exist at startup, banned labels absent in `optimized`, mismatch counter present at 0.

## Out of scope
- Any Alloy, Prometheus, Grafana or compose change. Redaction (that is Alloy's job: the app must **keep emitting** emails/card last-4 in both profiles so redaction is provable).
- Changing the fault logic, response shapes or the frontend.
- Alert rules (P3), dashboards (P5).
- Removing the DEBUG heartbeat or `/health` log lines from the app. Alloy must be the thing that drops them.

## Files owned
`services/common/telemetry.py`, `services/payment_gateway/app.py`, `services/ledger_service/app.py`, `services/fraud_check/app.py`,
`services/traffic_gen/runner.py` (only for `TRAFFIC_SEED` and an optional per-request outcome journal, see P4), `services/tests/**`, `services/requirements.txt`.
Do not touch `services/frontend/**`.

## Steps
1. Branch `phase-1/instrumentation`. Read `services/common/telemetry.py` and the three apps first.
2. Implement the profile switch with one helper, for example `labels_for(profile)`; avoid duplicating the metric definitions.
3. Add the new counters and pre-init in `lifespan` or at import time.
4. Add `settlement_slow` and `fintech.merchant_tier`.
5. Traffic-gen: honour `TRAFFIC_SEED` (seed `random`). Write one line per request to a JSON-lines journal at `/tmp/traffic_journal.jsonl` inside the container with
   `{tx_id, user_id, amount_inr, corridor, merchant_tier, fault_mode, http_status, duration_s}` so P4 can compute expected totals and interesting-trace sets. (Needs `tx_id` back from the response body, which already contains it on success.)
6. `pytest -q` passes. Start the stack under both profiles and curl `/metrics` to compare.

## Acceptance criteria
- `TELEMETRY_PROFILE=legacy` `/metrics` still shows `user_id`, `tx_id`, `request_id`, `instance_ip` labels.
- `TELEMETRY_PROFILE=optimized` `/metrics` shows none of them, shows `corridor` and `merchant_tier` on requests and volume, and shows `fintech_silent_settlement_mismatch_total{corridor=...} 0` for all four corridors **before any fault**.
- `sum(fintech_payment_settled_inr_total)` equals `sum(fintech_payment_volume_inr_total{status="ok"})` in normal mode, and is clearly lower in `silent_mismatch` mode.
- The `slow_settlement` fault now produces a `settlement_slow` WARN line.
- `pytest -q` passes.

## Risks and fallbacks
- `exclude_spans` unsupported: skip it (P2 filters those spans anyway) and note it in `docs/published/p1.md`.
- Cardinality of `fintech_request_duration_seconds` must stay as is. Do not add corridor to it unless the series count is still small (a few dozen).
