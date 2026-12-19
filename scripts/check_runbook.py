#!/usr/bin/env python3
"""Run every runbook query against the live stack; print rows returned. Exit 1 if any returns nothing."""
import json, sys, time, urllib.parse, urllib.request
def get(u): return json.load(urllib.request.urlopen(u, timeout=20))
now = int(time.time())
PROM = ['fintech:error_ratio:rate5m{service="payment-gateway"}',
 'sum by (status_code)(rate(fintech_http_requests_total{service="payment-gateway",status_class="5xx"}[10m]))',
 'fintech:latency_p95_seconds:5m{service="payment-gateway"}',
 'fintech:settlement_gap_ratio:rate2m',
 'sum(increase(fintech_silent_settlement_mismatch_total[15m]))',
 'sum(rate(fintech_http_requests_total{service="fraud-check",status_class="5xx"}[10m]))']
LOKI = ['{service_name="payment-gateway"} |= "payment_gateway_rejected"',
 '{service_name="payment-gateway",level="WARN"} |= "settlement_slow"',
 '{service_name=~".+"} |= "SILENT_SETTLEMENT_MISMATCH"',
 '{service_name="fraud-check"} |= "fraud_model_timeout"']
TEMPO = ['{ status = error }', '{ duration > 800ms }', '{ span.fintech.silent_mismatch = true }',
 '{ resource.service.name = "fraud-check" && status = error }']
bad = 0
def show(kind, q, n):
    global bad; bad += n == 0; print("%-5s %3d  %s" % (kind, n, q[:90]))
for q in PROM: show("prom", q, len(get("http://localhost:9090/api/v1/query?" + urllib.parse.urlencode({"query": q}))["data"]["result"]))
for q in LOKI:
    r = get("http://localhost:3100/loki/api/v1/query_range?" + urllib.parse.urlencode({"query": q, "limit": 5, "start": (now - 1800) * 10**9, "end": now * 10**9}))["data"]["result"]
    show("loki", q, sum(len(s["values"]) for s in r))
for q in TEMPO:
    r = get("http://localhost:3200/api/search?" + urllib.parse.urlencode({"q": q, "limit": 5, "start": now - 1800, "end": now}))
    show("tempo", q, len(r.get("traces", [])))
sys.exit(1 if bad else 0)
