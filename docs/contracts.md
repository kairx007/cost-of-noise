# Contracts (frozen after Phase 0)

Every phase reads this file. Only Phase 0 edits it. Items marked `[?]` are unverified: the owning phase confirms them
and writes the real value to `docs/published/<phase>.md`.

## 1. Environment variables and ports

| Name | Meaning | Values |
|---|---|---|
| `TELEMETRY_PROFILE` | `legacy` keeps every original trap (all labels, PII, DEBUG). `optimized` is the new behaviour. Read by `services/common/telemetry.py` and the three apps. | `legacy` \| `optimized` (default `optimized`) |
| `ALLOY_CONFIG` | Alloy config filename inside `telemetry/alloy/`. | `config.legacy.alloy` \| `config.alloy` (default) |
| `DISABLE_OTLP_EXPORT`, `DISABLE_HEARTBEAT`, `HEARTBEAT_INTERVAL_S`, `INITIAL_FAULT_MODE`, `TRAFFIC_INTERVAL_S` | existing | unchanged |
| `TRAFFIC_SEED` | makes traffic-gen deterministic | integer, default unset |

Ports: UI 8080, gateway 8011, ledger 8012, fraud 8013, Grafana 3000, Alloy UI 12345, Prometheus 9090, Loki 3100, Tempo 3200, OTLP 4317/4318.
`make before` = legacy profile, `make after` = optimized profile (Phase 0 creates these).

## 2. Domain values

- Corridors: `upi_collect`, `upi_qr`, `imps`, `card_3ds`. Unknown or not applicable: `na`.
- Merchant tiers: `retail`, `enterprise`, `smb`. Unknown or not applicable: `na`.
- Status bucket (`status`): `ok`, `client_err`, `error`. Status class (`status_class`): `2xx`, `4xx`, `5xx`.
- High-value payment: `amount_inr >= 5000`. Slow: duration `> 800 ms`.
- Fault modes: `normal`, `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`. Set with `POST http://localhost:8011/admin/fault {"mode": "..."}`.

## 3. Application metrics (Prometheus, scraped by Alloy)

| Metric | Labels (final, bounded) |
|---|---|
| `fintech_http_requests_total` | `service, endpoint, status_code, status_class, corridor, merchant_tier` |
| `fintech_request_duration_seconds` (histogram, buckets unchanged) | `service, endpoint, status` |
| `fintech_payment_volume_inr_total` | `service, status, corridor, merchant_tier` (recorded by `payment-gateway` only) |
| `fintech_payment_settled_inr_total` (new) | `service, corridor, merchant_tier` (gateway only, increments by settled amount) |
| `fintech_silent_settlement_mismatch_total` | `service, corridor`. **Pre-initialized to 0** for every corridor at startup. |
| `fintech_active_fault_mode` | `service, mode`. Chaos state. **Never use it in an alert.** |

Forbidden labels on any metric in the `optimized` profile: `user_id`, `tx_id`, `request_id`, `instance_ip`.
In the `legacy` profile the original label sets stay exactly as they are today.
Also pre-initialize `fintech_http_requests_total` for `status_code` in `200, 502, 503, 504` at startup where cheap.

## 4. Span attributes (traces)

Existing: `fintech.tx_id`, `fintech.corridor`, `fintech.amount_inr` (float), `fintech.fault_mode`, `fintech.risk_score`,
`fintech.silent_mismatch` (bool), `fintech.charged_inr`, `fintech.settled_inr`, `fintech.ledger_mismatch` (bool), `fintech.settlement_delay_s`.
New: `fintech.merchant_tier` on `payment.authorize`.
Resource: `service.name` in `payment-gateway`, `ledger-service`, `fraud-check`; `deployment.environment=fintech-prod`.
HTTP attribute names depend on the instrumentation version: `[?]` P2 confirms (`http.target` vs `url.path` vs `http.route`; `http.status_code` vs `http.response.status_code`).

## 5. Log contract

Level is the OTel severity. Message markers (substring match):

| Marker | Level | Meaning |
|---|---|---|
| `SILENT_SETTLEMENT_MISMATCH` | ERROR | audit line, HTTP 200 with charged != settled. **Never dropped.** |
| `ledger_amount_divergence` | WARN | ledger side of the mismatch |
| `payment_gateway_rejected` | ERROR | 503 path |
| `fraud_model_timeout` | ERROR | fraud timeout path |
| `downstream_http_error` | ERROR | 504 path |
| `settlement_slow` (new, P1) | WARN | slow-settlement fault: `tx_id=... delay_s=...` |
| `health_probe`, `heartbeat_ok`, `ledger_precheck`, `request_headers_parsed`, `payload_serialization_complete`, `fraud_feature_lookup`, `fraud_model_inference` | DEBUG | noise, dropped by Alloy in `optimized` |

PII patterns in log bodies: `email=<address>` and `card_last4=<4 digits>`. After Alloy: `<email:redacted>` and `card_last4=****`.
Loki labels expected: `service_name`, bounded `level` `[?]` (P2 confirms and publishes). Each stored line carries a 32-hex trace id (derived field in the Loki datasource matches it `[?]`).

## 6. Pipeline-produced metrics (savings accounting)

P2 produces and publishes the exact names in `docs/published/p2.md`. Required capabilities (names `[?]`):
log bytes in and out, spans received and exported, spanmetrics RED series with exemplars, Alloy export failures.
Expected spanmetrics series (Alloy defaults `[?]`): `traces_span_metrics_calls_total`, `traces_span_metrics_duration_seconds_{bucket,sum,count}`
with labels `service_name, span_name, span_kind, status_code` + dimensions `http_route`, `http_status_code`, `fintech_corridor`, `fintech_merchant_tier`.

## 7. Recording rules (P3 produces, P5/P6 consume), file `telemetry/prometheus/rules/sli.yml`

| Series | Meaning |
|---|---|
| `fintech:requests:rate1m` | request rate by `service` |
| `fintech:error_ratio:rate5m` | 5xx ratio by `service` (payment-gateway is the SLI) |
| `fintech:latency_p95_seconds:5m` | p95 by `service` |
| `fintech:settlement_gap_ratio:rate2m` | `1 - settled_inr / charged_inr` (gateway) |

## 8. Alerts (P3 produces, P5/P6 consume). Grafana folder `Fintech-Symptoms`, rule uids:

`slo_availability_fast_burn`, `slo_availability_slow_burn`, `latency_p95_degradation`, `silent_settlement_mismatch_counter`,
`silent_settlement_mismatch_ratio`, `fraud_check_degradation`, `pipeline_deadman`, `cardinality_budget`.
Labels on every rule: `severity` (`page` or `ticket`), `service`, `team=payments`. Annotations: `summary`, `description`, `runbook_url`.
Legacy folder `Fintech-Noise` is **deleted** by P3.

## 9. Dashboards (uids, provisioned from `telemetry/grafana/dashboards/`)

`cost-of-noise` (P5), `service-health` (P5), `incident-triage` (P5), `recorded-before-after` (P8).
Datasource uids: `prometheus`, `loki`, `tempo` (existing), `testdata` (new, P0, for recorded data `[?]` works in Grafana 11.4).

## 10. Reports (P4 produces, P5/P8/P9 consume), `reports/<label>.json`

```json
{
  "label": "before",
  "profile": "legacy",
  "window_seconds": 300,
  "workload": {"requests": 0, "seed": 0, "total_inr_ok": 0.0},
  "metrics": {"head_series": 0, "series_requests_total": 0, "series_volume_inr": 0, "samples_per_s": 0.0},
  "logs": {"bytes": 0, "lines": 0, "debug_lines": 0, "pii_matches": 0},
  "traces": {"spans_received_per_s": 0.0, "spans_exported_per_s": 0.0, "interesting_total": 0, "interesting_kept": 0},
  "alerts": {"notifications": 0},
  "invariants": {"inr_exact": null, "interesting_traces_100pct": null, "pii_zero": null, "audit_complete": null}
}
```
`reports/before.json`, `reports/after.json`, and the generated `reports/RESULTS.md`.

## 11. Directory layout created in Phase 0

`telemetry/prometheus/rules/`, `telemetry/grafana/dashboards/`, `telemetry/grafana/provisioning/dashboards/provider.yaml`,
`reports/`, `sample-data/`, `presentation/`, `docs/published/`, `docs/mcp/`, `scripts/`, `recorder/` (each with `.gitkeep`).
