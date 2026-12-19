# Phase 2: Alloy pipeline (metrics, logs, traces)

**Owner:** A (kairx), reassigned from B | **Priority:** must | **Time box:** 90 min | **Depends on:** P0 | **Unblocks:** P4, P5, P7, I1

## Goal
One file, `telemetry/alloy/config.alloy`, that cuts noise on all three signals and keeps everything needed to diagnose the four faults.
This is the heart of the submission. The brief explicitly requires the work to live in this file.

## In scope
Pipeline order (see `project.md` section 2): `receiver -> memory_limiter -> filter(/health) -> transform(PII) -> fan-out`.

**Metrics path**
- `prometheus.relabel` with `labeldrop` for `user_id|tx_id|request_id|instance_ip` (backstop even if P1 already removed them).
- `sample_limit`, `label_limit`, `label_value_length_limit` on `prometheus.scrape` as guardrails.

**Logs path**
- `otelcol.processor.filter`: drop `/health` and `health_probe` records.
- `otelcol.processor.attributes` hint `loki.resource.labels = "service.name"` (and a bounded level label) so `{service_name=...}` works `[?]` V1.
- `loki.process`: first `stage.metrics` counter with `match_all` + `count_entry_bytes` (live "bytes in", `[?]` V4), then `stage.drop` DEBUG-level lines (heartbeat, precheck, parsed, serialization, fraud lookups) **with an explicit exemption** for `SILENT_SETTLEMENT_MISMATCH` and WARN/ERROR; then `stage.replace` for email and card (patterns in `docs/contracts.md` section 5); then a second counter for "bytes out".
- Same two regexes in an OTTL `otelcol.processor.transform` on log bodies and span attributes (defense in depth).
- Ensure a 32-hex trace id survives in each stored line (V2); add it from the log record trace id if the exporter does not.

**Traces path**
- `otelcol.processor.filter`: drop `/health` spans and ASGI `http send/receive` spans (attribute names per V3).
- `otelcol.connector.spanmetrics` **before sampling**: histogram buckets around 0.8 s, dimensions `http.route`, status code, `fintech.corridor`, `fintech.merchant_tier`, `exemplars { enabled = true }` `[?]` V4/V5; output to `otelcol.exporter.prometheus` then `prometheus.remote_write` (check exemplars are sent).
- `otelcol.processor.tail_sampling` (`decision_wait` about 5 s): policies `errors` (status ERROR), `slow` (>=800 ms), `high_value` (`fintech.amount_inr` >= 5000), `silent_mismatch` and `ledger_mismatch` (boolean attrs), then `baseline` probabilistic 10% **last**.
- Batch, then export to Tempo.

**Hardening and hygiene**
- `otelcol.processor.memory_limiter`, bounded batches, `GOMEMLIMIT` (set in P0).
- `alloy fmt --test` and `alloy validate` clean.
- Publish the real metric names and label names to `docs/published/p2.md`: bytes in/out counters, spans received/exported, spanmetrics series names, any Loki labels, the HTTP attribute names found, and the V1-V8 results that concern Alloy.

## Out of scope
- Changing the services (P1) or Prometheus/Grafana rules (P3), dashboards (P5).
- The recorder gate (P7 adds it later to this same file; leave a marked comment `// EXTENSION POINT: recorder` after the log and trace fan-outs).
- Multi-instance Alloy or load-balancing exporters (document the single-instance limitation instead).
- Bumping versions unless `alloy validate` proves a component or argument is unsupported on v1.5.1 (then bump Alloy only, note it in `docs/published/p2.md`).

## Files owned
`telemetry/alloy/config.alloy`, `docs/published/p2.md`. (An Alloy image bump needs a change in `docker-compose.yml`, which P0's owner kairx controls until P7: post a `contract-change` comment on the P0 issue.)

## Steps
1. Branch `phase-2/alloy-pipeline`. Run `make after` (profile `optimized` is fine even before P1 merges; it only changes labels).
2. Run V1, V3, V4 first (Loki labels, span attribute names, accepted args). Write the answers to `docs/published/p2.md` immediately so A can use them.
3. Build metrics path, then logs path, then traces path. Reload with `curl -X POST localhost:12345/-/reload` and watch the Alloy UI graph for red components.
4. Prove each path with a query: Prometheus head series trend; LogQL for DEBUG count = 0; LogQL for the email pattern = 0 and for `SILENT_SETTLEMENT_MISMATCH` > 0 during the fault; Tempo search for `fintech.silent_mismatch=true`.
5. Run the replay: `docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15`.

## Acceptance criteria
- `alloy fmt --test` and `alloy validate` pass.
- No DEBUG lines and no `/health` lines in Loki; zero email or card-last4 matches; every `SILENT_SETTLEMENT_MISMATCH` line still present with a trace id.
- No `/health` spans in Tempo; error, slow, high-value and mismatch traces present; healthy ones about 10%.
- RED series from spanmetrics exist in Prometheus, with exemplars (`/api/v1/query_exemplars` returns trace ids `[?]`).
- Prometheus shows none of the four banned labels even when running the legacy services (backstop works).
- `docs/published/p2.md` lists the final names.

## Risks and fallbacks
- Exemplars not reaching Prometheus: keep RED metrics without exemplars, link via Tempo `tracesToMetrics` instead, and note it for P5/P9.
- `count_entry_bytes` unsupported: use `loki_write_sent_bytes_total` for "after" and compute "before" in P4 from the legacy run.
- Tail sampling memory: lower `num_traces`; the load is about 1 request/s.
