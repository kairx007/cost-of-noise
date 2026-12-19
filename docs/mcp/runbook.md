# Live fault replay runbook (30 s per fault)

Trigger: `curl -X POST localhost:8011/admin/fault -H 'content-type: application/json' -d '{"mode":"<mode>"}'`, restore with `normal`.
Flow per fault: 1) alert fires in Grafana (folder Fintech-Symptoms) 2) ask the agent via mcp-grafana 3) show the evidence. Queries below are the ones the agent runs; all are tested by `scripts/check_runbook.py`.

| Fault | Alert | Metrics (query_prometheus) | Logs (query_loki_logs) | Trace (curl Tempo, no MCP tool) |
|---|---|---|---|---|
| `gateway_503` | `slo_availability_fast_burn` | `fintech:error_ratio:rate5m{service="payment-gateway"}` and `sum by (status_code)(rate(fintech_http_requests_total{service="payment-gateway",status_class="5xx"}[1m]))` | `{service_name="payment-gateway"} \|= "payment_gateway_rejected"` | `{ status = error }` |
| `slow_settlement` | `latency_p95_degradation` | `fintech:latency_p95_seconds:5m{service="payment-gateway"}` | `{service_name="payment-gateway",level="WARN"} \|= "settlement_slow"` | `{ duration > 800ms }` |
| `silent_mismatch` | `silent_settlement_mismatch_counter` and `_ratio` | `fintech:settlement_gap_ratio:rate2m` and `sum(increase(fintech_silent_settlement_mismatch_total[2m]))` | `{service_name=~".+"} \|= "SILENT_SETTLEMENT_MISMATCH"` | `{ span.fintech.silent_mismatch = true }` |
| `fraud_timeout` | `fraud_check_degradation` | `sum(rate(fintech_http_requests_total{service="fraud-check",status_class="5xx"}[1m]))` | `{service_name="fraud-check"} \|= "fraud_model_timeout"` | `{ resource.service.name = "fraud-check" && status = error }` |

Key point for judges: in `silent_mismatch` every HTTP status is 200, so error-rate alerts stay silent. Only the INR-gap and counter detectors fire.

Trace fetch fallback: `curl -s -G localhost:3200/api/search --data-urlencode 'q=<TraceQL>' --data-urlencode limit=5`. Exemplar click-through: `traces_span_metrics_duration_milliseconds_bucket`.
