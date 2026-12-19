# Track 2: The Cost of Noise. Master Plan (KuberPay / cost-of-noise)

Hackathon: Observability Hackathon 2026, Grafana & Friends Mumbai. Final **19 Dec 2026**. Team of 3.
Judging: 5 criteria x 20 marks. Rule from the brief: *cutting telemetry without proving Before vs After
savings AND passing the live fault replay via Grafana + mcp-grafana "will not qualify".*

How to read this file:
- **[V]** = verified by reading this repo's code.
- **[R]** = from research on the Grafana docs (no run). Run `alloy validate` before trusting it.
- **[?]** = unverified assumption. It has a verification step in section 9. Do that first.
- Nothing here has been executed (Docker was not running when this was written).

---

## 0. Verdict on the earlier idea ("Incident Mode")

The old idea (alert-triggered detail switch plus a 30-minute pre-alert buffer Loki/Tempo plus a Python
controller) does **not** solve Track 2 by itself, and the full version is **not worth building**
for this track. Reasons:

1. **Quality-aware tail sampling already gives retroactive coverage.** Every trace that is an error, slow,
   high-value or a silent mismatch is kept 100% *on its own merits, whether or not an alert has fired*.
   So the lead-up to an incident is already in Tempo. The only data a buffer adds is DEBUG logs of healthy
   requests, which has almost no diagnostic value for these 4 faults.
2. **All 4 faults already leave evidence at WARN/ERROR or in a retained trace [V]:**
   `gateway_503` logs ERROR and has an error span. `fraud_timeout` logs ERROR. `silent_mismatch` logs
   `SILENT_SETTLEMENT_MISMATCH` at ERROR (gateway) and WARN `ledger_amount_divergence` (ledger).
   `slow_settlement` logs **nothing** but has a slow trace (fixed in 4.1).
3. **Cost and risk.** A buffer Loki, buffer Tempo and controller do not fit the laptop memory budget
   (alloy 256m, loki 256m, tempo 384m, prometheus 384m [V]). A buffer holds unredacted PII unless
   redaction runs before it. It also adds an on-call surface the track does not ask for.

So the new plan is: **make the mandatory pipeline excellent and provable (P0), then add depth (P1),
then optional polish (P2)**. Incident Mode survives only as a *stretch* (section 8) in a much lighter form.

---

## 1. Where the repo is today [V]

| Area | State |
|---|---|
| Services (`payment-gateway`, `ledger-service`, `fraud-check`), 4 fault modes, traffic-gen, frontend, tests, CI | Done. Not part of the judging criteria. |
| `telemetry/alloy/config.alloy` | Starter. Passthrough for everything. No filtering, no spanmetrics, no tail sampling, no redaction. |
| `noisy-alerts.yaml` | Original 4 noisy rules. No symptom alerts, no notification policy. |
| Grafana dashboards, `mcp-grafana`, before/after numbers | **None.** |
| Datasources | Done: Prometheus exemplar link to Tempo, Loki derived field `trace_id`, Tempo to Loki and to metrics. |

### Traps found in the code (all must be handled)

1. `fintech_http_requests_total` has labels `user_id, tx_id, request_id, instance_ip`. `tx_id` and
   `request_id` are unique per request, so a new series is created per request. `fintech_payment_volume_inr_total`
   has `user_id` (about 5000 values) and `tx_id`. The brief says to **preserve `corridor` and `merchant_tier`**, but
   `requests_total` has neither, and volume has no `corridor`. They must be **added** (bounded) while the bad
   labels are removed.
2. `/health` is hit on all 3 services every traffic tick, about 3 of every 4 requests. Each probe makes a FastAPI
   server span, internal ASGI `http send/receive` spans, and a DEBUG log. Plus a DEBUG heartbeat every 2 s per service.
3. Emails and card last-4 are logged at DEBUG, in `emit_noisy_request_logs`. They do not appear in spans or metrics.
4. Sampling must keep the mismatch trace. The span attributes already exist: `fintech.silent_mismatch=true`
   (gateway), `fintech.ledger_mismatch=true` (ledger), `fintech.amount_inr`, `fintech.fault_mode`.
5. `fintech_silent_settlement_mismatch_total{service,corridor}` is **lazily created**. The series first
   appears with value 1, so `increase()`/`rate()` can miss the first increment (Prometheus never saw 0).
   **Fix:** pre-initialize the counter to 0 for every corridor at startup. The same applies to `status_code` series
   (503/502/504 appear only on first failure).
6. `fintech_active_fault_mode` is chaos *state*, not a symptom. **Never alert on it.** Alerting on it would
   be cheating, and it will not exist on a real fault. Alert on the symptoms only.
7. Duplicate bookkeeping for INR: only the gateway passes `amount_inr` [V], so INR volume is not triple counted.
   Good. Keep it that way.
8. Loki labels [?]: `otelcol.exporter.loki` only turns resource attributes into labels if the `loki.resource.labels`
   hint attribute is set [R]. The starter config does not set it, but the README queries `{service_name=~".+"}`.
   Check what labels exist today before any change (section 9, V1).
9. Pinned images are old: Alloy v1.5.1, Grafana 11.4.0, Loki 3.3.2, Tempo 2.6.1, Prometheus 3.0.1.
   Some Alloy args (spanmetrics `exemplars`, tail_sampling `boolean_attribute`, `string.format`) may be rejected
   by v1.5.1. If `alloy validate` complains, bump Alloy (v1.22 is documented [R]). Bump only if needed, and re-run all verifications.

---

## 2. Target architecture

```
 services --OTLP--> Alloy ---------------------------------------------------------------+
 (traces+logs)       |                                                                    |
                     |  memory_limiter                                                    |
                     |  -> filter  : drop /health + ASGI send/receive spans, /health logs |
                     |  -> transform: PII scrub (email, card), bounded attrs              |
                     |      |                                                             |
                     |      +--> spanmetrics (+exemplars)  [sees 100% of non-health spans]|
                     |      |        --> prometheus remote_write (RED, exact)             |
                     |      +--> tail_sampling (keep 100% bad/slow/high-value/mismatch,   |
                     |               10% of healthy) --> batch --> Tempo                  |
                     |  logs: -> exporter.loki -> loki.process                            |
                     |         [count_in bytes] -> drop DEBUG, drop /health -> redact     |
                     |         -> [count_out bytes] -> Loki   (WARN/ERROR/AUDIT exempt)   |
 /metrics scrape --> prometheus.relabel (labeldrop banned labels + label allow-list)       |
                     --> remote_write --> Prometheus (exemplar storage on) [V]            |
                     +--------------------------------------------------------------------+
 Prometheus: recording rules (SLIs, burn rates)   Grafana: provisioned alerts + dashboards
 mcp-grafana --> Grafana (service account) --> live diagnosis during fault replay
```

Rules the pipeline must obey:
- **Filter `/health` first**, so health traffic cannot pollute RED metrics or sampling.
- **Derive span metrics before sampling**, so rates and latency stay exact.
- **Redact before anything is stored**, including any future buffer.
- **Never drop by an unbounded key.** Policies match on status, latency, attributes or severity, never on `tx_id`.

---

## 3. Workstreams (for 3 people, parallel)

| Owner | Scope | Files |
|---|---|---|
| **A: Metrics and instrumentation** | 4.1 and 4.2 and recording rules | `services/common/telemetry.py`, 3 `app.py`, `prometheus.yml`, `telemetry/prometheus/rules/` |
| **B: Alloy pipeline** | 4.3, 4.4, 4.5, 4.6 | `telemetry/alloy/config.alloy`, `docker-compose.yml` |
| **C: Alerts, dashboards, mcp-grafana, proof** | 4.7 to 4.10 | `telemetry/grafana/**`, `scripts/`, `README.md`, CI |

Merge order: baseline snapshot first (4.0), then A and B in parallel, then C.

---

## 4. Work items

Priority: **P0** = required to qualify, **P1** = what moves a good entry to top 0.1%, **P2** = polish.

### 4.0 (P0) Freeze the baseline *before touching anything*

You cannot show "Before" afterwards.
- Add `TELEMETRY_PROFILE=legacy|optimized` (env) read by `telemetry.py`. `legacy` keeps every trap.
  `optimized` is the new behaviour. Add `ALLOY_CONFIG` to compose (default `config.alloy`) and keep a copy of the original
  as `telemetry/alloy/config.legacy.alloy`. Result: `before` and `after` run the *same code*, reproducibly.
- Script `scripts/measure.py <label>`: run identical load for N minutes (traffic-gen with a fixed seed and rate),
  then write `reports/<label>.json` with:
  - Prometheus: `prometheus_tsdb_head_series`, samples/s, series per metric of the two main counters, `topk` cardinality.
  - Loki: `sum(bytes_over_time({service_name=~".+"}[window]))`, line count, count of DEBUG lines.
  - Tempo/Alloy: spans received vs spans exported per second.
  - Alerts: number of notifications fired for the window.
- Commit `reports/before.json`. It becomes the "Before" column forever.

### 4.1 (P0) Metrics: source cleanup plus Alloy backstop

At source (`telemetry.py`, the three apps): **defense in depth. Do both.**
- `requests_total` labels become `service, endpoint, status_code, status_class, corridor, merchant_tier`.
- `payment_volume_inr_total` becomes `service, status, corridor, merchant_tier`. Add
  `fintech_payment_settled_inr_total{service,corridor,merchant_tier}` so the ratio settled/charged exists (used by 4.7).
- Keep the latency histogram labels `service, endpoint, status`. Add `corridor` only if the series count stays small.
- Pre-initialize `fintech_silent_settlement_mismatch_total` for all 4 corridors, and the error status codes, to 0 (trap 5).
- `FastAPIInstrumentor.instrument_app(app, excluded_urls="/health,/metrics", exclude_spans=["send","receive"])` [R].
  Keep the `/health` DEBUG log line out of the INFO path. (The Alloy drop is still the enforcement and is what judges inspect.)
- Add a WARN log `settlement_slow tx_id=... delay_s=...` for the `slow_settlement` fault (today it logs nothing).
- Add span attribute `fintech.merchant_tier` on `payment.authorize` (used as a spanmetrics dimension).

In Alloy (`prometheus.relabel`): `labeldrop` for `user_id|tx_id|request_id|instance_ip` as the backstop, so a future
regression in source cannot explode cardinality again. Also set `sample_limit`, `label_limit` and
`label_value_length_limit` on `prometheus.scrape` as hard guardrails [R]. These limits fail loudly rather than silently bill.

**Proof:** `before` vs `after` head series, series of the two counters, and the **business-accuracy invariant**:
traffic-gen records the sum of successful INR it sent; Prometheus `increase(fintech_payment_volume_inr_total{status="ok"})`
must equal it, and RED request totals must equal the client's request count, in both profiles. Cardinality is cut and the numbers stay exact.

### 4.2 (P0) Logs: filter, redact, keep audit

In `loki.process` (what the brief names: `stage.drop`, `stage.replace`) [R], plus an `otelcol.processor.filter` earlier:
1. **Count first.** `stage.metrics` counter with `match_all = true` and `count_entry_bytes = true` [?]. This gives a
   live "bytes in" with zero storage, the true *Before* line for the dashboard (4.9).
2. **Drop:** DEBUG-level (heartbeats, `ledger_precheck`, `request_headers_parsed`, `payload_serialization_complete`)
   and `health_probe`. An explicit exemption: never drop a line matching `SILENT_SETTLEMENT_MISMATCH`, or any WARN/ERROR.
   (Order stages so the exemption wins.)
3. **Redact:** `stage.replace` with
   - email: `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}` becomes `<email:redacted>`
   - card: `card_last4=\d{4}` becomes `card_last4=****`
   Same patterns in the OTTL transform on log bodies and on span attributes (defense in depth). Pseudonymize instead of
   masking (OTTL `SHA256` as the replace function [?]) if you want to keep per-customer joins without PII. Decide in 30 minutes, and do not block on it.
4. **Count out** with a second `stage.metrics` after the drop, or use `loki_write_sent_bytes_total`.
5. Set `loki.resource.labels = "service.name"` (and a bounded `level` label) via the attributes hint so queries by service work [R].
6. **Trace link:** each stored line must keep a 32-hex trace id that the Loki derived field already matches [V regex, ?
   that `otelcol.exporter.loki` puts `traceid` in the line body]. Verify in V2. If not, add `trace_id` to the line in the transform.

**Proof:** `bytes_over_time` before and after. Redaction test: LogQL `{service_name=~".+"} |~ "@example\\.in|card_last4=[0-9]{4}"`
returns **0** results, and a canary log line with a known email proves it was redacted rather than never emitted.
Audit test: every `SILENT_SETTLEMENT_MISMATCH` line the replay produces is present in Loki and carries a trace id.

### 4.3 (P0) Traces: filter, metric-first, quality-aware tail sampling

Order in `config.alloy`: `receiver -> memory_limiter -> filter -> transform -> fan-out`.
- **filter:** drop spans where the route/target is `/health` (check the real attribute: `url.path`, `http.target` or `http.route`
  depends on the instrumentation version [?]) and internal ASGI `http send/receive` spans.
- **spanmetrics** (sees everything except health): explicit histogram buckets covering 10 ms to 5 s (include 0.8 s as an edge because the SLO threshold is 800 ms),
  dimensions `http.route`, status code (`http.status_code` or `http.response.status_code` [?]), `fintech.corridor`,
  `fintech.merchant_tier`. `exemplars { enabled = true }` [R]. Cap cardinality. Output to `otelcol.exporter.prometheus` then `prometheus.remote_write`.
  Prometheus already runs with `--enable-feature=exemplar-storage` [V]. Verify Alloy's `send_exemplars` on the remote write endpoint [?].
- **tail_sampling** (`decision_wait` greater than the slowest trace, about 2.2 s, so use 5 s; `num_traces` sized for the load):
  keep a trace if **any** policy matches:

  | Policy | Type | Rule |
  |---|---|---|
  | errors | status_code | ERROR |
  | slow | latency | threshold_ms = 800 |
  | high-value | numeric_attribute | `fintech.amount_inr` >= 5000 (traffic-gen's high value is 5500+) |
  | silent-mismatch | boolean_attribute | `fintech.silent_mismatch` = true |
  | ledger-mismatch | boolean_attribute | `fintech.ledger_mismatch` = true |
  | baseline | probabilistic (last) | 10% |

  (Tempo's guide says put the probabilistic policy last [R].) 10% is the top of the brief's 5-10% range, so the dashboard stays readable at about 1 req/s.
- **Single Alloy instance** is required for tail sampling, because all spans of a trace must reach the same sampler. Say so in the README (scale-out needs a load-balancing exporter).

**Proof:** spans/s received vs exported (Alloy self-metrics `otelcol_receiver_accepted_spans` vs `otelcol_exporter_sent_spans` [?names]), plus the
**sampling invariants test** in 4.10: 100% of error/slow/high-value/mismatch traces are in Tempo, healthy ones are about 10%.

### 4.4 (P0) Alloy hardening

- `GOMEMLIMIT` under the `mem_limit`, `otelcol.processor.memory_limiter`, batch processors with bounded size.
- Config lives in one file (as the brief requires), but split into commented sections and `alloy fmt --test` clean.
- Alloy exposes its own metrics, and Prometheus scrapes `alloy:12345` already [V]. Keep them for the savings dashboard and the pipeline-health alert.

### 4.5 (P0) Alerts: delete noise, add symptoms

Remove (delete the file's 4 legacy rules; do not just mute them):
- "Legacy Latency Warning (20ms)" and "Duplicate Latency Check": too sensitive, redundant. One rule replaces both.
- "Traffic Active Noise Ping": pages whenever there is traffic.
- "TSDB Active Series Over 200": wrong threshold and no `for`. Replace with a **cardinality budget** rule (series > budget for 10 m, severity ticket, not page).

Add (all with `for:`, `noDataState` chosen deliberately, labels `severity`, `service`, `team`, plus `runbook_url` and `summary`/`description` annotations):

| Alert | Query idea | Notes |
|---|---|---|
| **High-value / overall 5xx burn** | multi-window multi-burn-rate on 99.9% `/pay` availability (fast 14.4x over 5m AND 1h; slow 6x over 30m AND 6h; windows scaled down for the demo and documented) | Prometheus recording rules in `telemetry/prometheus/rules/sli.yml`, checked with `promtool` |
| **p95 latency degradation** | p95 of `/pay` (from spanmetrics or the app histogram) > 800 ms for 2 m | Single rule. Replaces the two legacy latency rules. |
| **Silent settlement mismatch (HTTP 200)** | `increase(fintech_silent_settlement_mismatch_total[2m]) > 0` **and** an independent detector: `1 - sum(rate(settled_inr[2m])) / sum(rate(charged_inr[2m])) > 0.005` | Two detectors, two code paths. The ratio still works if the counter is renamed or missing. Needs pre-initialized counter (trap 5). |
| **Fraud-check timeout/degradation** | error ratio on `fraud-check` or `fraud_model_timeout` log rate | Covers the 4th fault. |
| **Pipeline dead-man / blind-spot guard** | no spans received for 2 m, or Alloy export failures > 0 | `noDataState: Alerting`. This is the "zero blind spots" safety net. |

Plus provisioning: a **contact point** (webhook to a local receiver, or Grafana's own) and a **notification policy** that groups by
`alertname, service`, with sane `group_wait`/`repeat_interval` and one severity route. Without it, alerts go to a dead default email. Expect Grafana's
Alertmanager to have no inhibit rules, so de-duplicate **at the source** (one rule per symptom) and by grouping.
Keep `execErrState` sensible. Show in the demo that the pre-change run paged N times with zero real incidents and the new one pages 0 times in
normal traffic. `scripts/measure.py` should count firing/pending transitions in a fixed window.

**Never alert on `fintech_active_fault_mode`** (trap 6).

### 4.6 (P1) Datasource and correlation tuning (20 marks)

- Prometheus exemplars (`trace_id`) to Tempo link [V in datasources]. Confirm the exemplar label name equals `trace_id`.
- Loki derived field to Tempo [V]. Tempo `tracesToLogsV2` currently uses `{service_name=~".+"} |= "<traceId>"`; keep it, but verify the label exists (trap 8).
- Add `tracesToMetrics` queries (rate, error, duration) so a trace pivots to its RED panel.
- Result to show live: dashboard p95 spike, click the exemplar, see the trace waterfall (gateway, fraud, ledger), click to logs by the same trace id.

### 4.7 (P0) Dashboards (as code, `telemetry/grafana/dashboards/`)

1. **Cost of Noise: Before vs After** (the money slide). Tiles and panels:
   - Active series: frozen *before* (from `reports/before.json`) vs live *after*, with the reduction %.
   - Log bytes/s: live **gross** (the `stage.metrics` counter) vs **net** (`loki_write_sent_bytes_total`), plus % saved.
   - Spans/s: received vs exported by Alloy, plus % saved.
   - Alert notifications per hour: before vs after.
   - **Rupee cost** with variables `$price_per_gb_logs`, `$price_per_gb_traces`, `$price_per_1k_series` (set from the vendor's current list price and label it an assumption, do not hardcode a claim).
   - A "what we kept" strip: % of errors/slow/high-value/mismatch traces retained (target 100%).
2. **KuberPay Service Health (RED + business)**: rate, errors, p50/p95/p99 per service and corridor, INR volume and settled vs charged INR, fault gauge as an *annotation only*. Panels link to Explore with exemplars on.
3. **Incident Triage**: top of page shows firing alerts. Then the four fault signatures side by side (503 ratio, p95, mismatch ratio, fraud error ratio) and a logs panel of WARN/ERROR/AUDIT with trace ids.

### 4.8 (P0) mcp-grafana and the live replay (20 marks)

- Run the official server against `http://localhost:3000`. Use a **service account token** with minimum role
  (Viewer plus alert read). `GRAFANA_USERNAME`/`GRAFANA_PASSWORD` is the README fallback. Add it as a compose service or a documented one-liner
  (`docker run --rm -i -e GRAFANA_URL -e GRAFANA_SERVICE_ACCOUNT_TOKEN grafana/mcp-grafana -t stdio` [R]) plus a client config JSON in the repo.
- **List its real tools before the demo** (`tools/list`) and write the exact names in `docs/mcp-runbook.md` [?]. Do not rely on memory for tool names.
  Check that it can query Prometheus, Loki, alerts and Tempo. If Tempo search is unavailable, the fallback is the Grafana HTTP API with `curl`.
- Prepare one runbook row per fault:

| Fault (`POST /admin/fault`) | Alert that must fire | Evidence to pull via mcp-grafana |
|---|---|---|
| `gateway_503` | 5xx burn | 5xx ratio by service, ERROR logs `upstream_bank_503`, an error trace waterfall |
| `slow_settlement` | p95 latency | p95 panel/exemplar, slow trace with `settlement_delay_s`, WARN `settlement_slow` |
| `silent_mismatch` | mismatch counter AND settled/charged ratio | `SILENT_SETTLEMENT_MISMATCH` logs, trace with `fintech.silent_mismatch`, charged vs settled INR |
| `fraud_timeout` | fraud degradation | `fraud_model_timeout` logs, fraud span error, 502 on gateway |

- Rehearse: run `docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15` and also the *judge's* path, a manual
  `POST /admin/fault`. A 15 s fault must still trip the alert, so size `for:` and the evaluation interval for that (10 s interval, short `for`, windows scaled down).
  Rehearse **at least twice**. The detection latency of each alert is a number to put on a slide.

### 4.9 (P1) Cost attribution

Per-service and per-signal cost split (logs vs traces vs metrics) as a panel, so the story is "where the money went", not only "we cut X".

### 4.10 (P0/P1) Proof engineering. This is what separates 0.1% from the rest

`scripts/verify_no_blind_spots.py` and `scripts/measure.py`, run in CI where possible:
1. **Sampling invariant:** traffic-gen tags each request with its outcome (error/slow/high-value/mismatch/healthy) and the `tx_id`. Afterwards, query Tempo by
   `fintech.tx_id`. Assert 100% found for the 4 interesting classes and 5-15% for healthy.
2. **Business accuracy invariant:** INR and request totals equal in both profiles (4.1).
3. **PII invariant:** zero matches for email/card patterns in Loki and Tempo after a run that deliberately emitted them.
4. **Audit invariant:** every `SILENT_SETTLEMENT_MISMATCH` emitted is in Loki with a trace id.
5. **Alert invariants:** each fault trips exactly its alert(s) within a time budget, and **no alert fires** in a 10-minute normal-traffic window.
6. **Static checks in CI:** `alloy fmt --test` and `alloy validate` (in the Alloy container), `promtool check rules`, JSON/YAML lint of
   dashboards and provisioning, the existing pytest, and a unit test that the redaction regexes match and miss what they should. Extend `.github/workflows/ci.yml`.
7. Output a generated `reports/RESULTS.md` (table of Before / After / % saved / invariants passed). Paste it into the README.

---

## 5. Targets (to be *measured*, not claimed)

These are expected from the traffic mix [V: about 3 health probes per payment, 2-3 DEBUG lines per payment, heartbeat every 2 s per service]. Replace them with measured numbers.

| Signal | Expected reduction |
|---|---|
| Active series (the two counters) | 95%+ (per-request series become a bounded set: services x endpoints x status x corridor x tier) |
| Log bytes to Loki | 85-90%+ (DEBUG and health are most of the volume) |
| Spans/s to Tempo | 85-90%+ (health and ASGI spans removed, then 90% of healthy traces) |
| Alert pages in normal traffic | from constant to **0**; during a fault: one grouped page per symptom |
| Retention of error/slow/high-value/mismatch traces | **100%** |
| PII in storage | **0** |

---

## 6. Judging map (what proves each 20 marks)

| Criterion | Evidence |
|---|---|
| 1 Instrumentation and hygiene | pre-initialized counters, bounded labels, `excluded_urls`, a WARN for slow settlement, redaction at Alloy, PII invariant test |
| 2 Tracing and correlation | exemplars to Tempo to Loki by trace id, 3-service waterfall, `tracesToLogs`/`tracesToMetrics`, audit logs with trace id |
| 3 Metrics, cardinality and cost | `before.json` vs `after.json`, labeldrop plus source fix plus scrape limits, INR accuracy invariant, rupee cost panel |
| 4 Reliability, SLOs and alerting | burn-rate SLO alerts, two independent silent-mismatch detectors, deleted noisy rules, notification policy, dead-man alert, 0 pages in normal traffic |
| 5 Dashboards and live demo | 3 dashboards as code, rehearsed runbook per fault, mcp-grafana diagnosis, detection-latency numbers |

---

## 7. Timeline (the final is 19 Dec. Cut to the time you actually have)

Assume a 3-4 hour budget, three people in parallel.

| Time | A (metrics) | B (Alloy) | C (alerts, dashboards, proof) |
|---|---|---|---|
| 0:00-0:20 | **4.0 baseline freeze together**: legacy profile, run, commit `before.json`. Also run V1-V4 (section 9) | | |
| 0:20-1:30 | 4.1 labels, counters, slow-settlement log | 4.2 + 4.3 + 4.4 pipeline, `alloy validate` | 4.5 delete and add alerts, rules, notification policy |
| 1:30-2:30 | accuracy invariant | tune sampling, verify exemplars and labels | 4.7 dashboards, 4.8 mcp-grafana setup |
| 2:30-3:15 | `measure.py after` | fix whatever V-checks broke | 4.10 invariants, replay rehearsal x2 |
| 3:15-3:45 | README results, 3-minute demo script, record a backup video | | |

**Cut line if time runs out:** keep all P0. Drop in this order: 4.9, 4.6 extras, pseudonymization, SLO multi-window (keep a single-window burn alert), stretch.

---

## 8. Stretch (P2, only if all P0 and P1 are green): lightweight "Incident Mode"

Do **not** build the original buffer/controller design. If you want the story anyway:
- A small webhook receiver (Grafana contact point) writes `incident_services.json`. Alloy reads it with `local.file`
  and `encoding.from_json` [R] and builds the log filter condition from it, so the affected service's DEBUG logs stop being dropped
  while the alert fires, then revert on resolve/TTL. No config template, no reload, no hash check. (Needs a 1-hour spike to confirm that Alloy re-evaluates
  the filter condition from the file contents [?].)
- Pre-alert capture is *already* covered by tail sampling (section 0). Say that, rather than build a buffer.
- Safety rails to keep: TTL, cooldown, max concurrent, annotation per switch, `incident_mode_active{service}` metric.
- Never re-add the four banned labels as "extra detail". Use bounded dimensions only.

---

## 9. Verification spikes (run these first; each is minutes)

| # | Check | If it fails |
|---|---|---|
| V1 | `docker compose up`, then in Loki: which labels exist? Does `{service_name=~".+"}` return data? | Add `loki.resource.labels` hint (4.2.5) and fix the Tempo `tracesToLogs` query |
| V2 | Does a stored log line contain a 32-hex trace id that the derived-field regex matches? | Add `trace_id` to the line via the transform |
| V3 | Which attribute names do the HTTP spans carry (`http.target`, `url.path`, `http.route`, `http.status_code` vs `http.response.status_code`)? Check in Tempo. | Adjust filter and spanmetrics dimension names |
| V4 | Does `alloy validate` accept `exemplars`, `boolean_attribute`, `stage.metrics count_entry_bytes`, `string.format` on v1.5.1? | Bump Alloy image (documented v1.22) and re-check everything |
| V5 | Do exemplars reach Prometheus (`/api/v1/query_exemplars`) with label `trace_id`? | Check remote_write `send_exemplars`, spanmetrics `exemplars` |
| V6 | What are Alloy's real self-metric names for in/out counts (receiver accepted vs exporter sent spans)? | Use whatever the `/metrics` page shows. Update the dashboard. |
| V7 | Does `mcp-grafana` list tools for Prometheus, Loki, alerts, Tempo against Grafana 11.4? | Bump Grafana or use the HTTP API fallback |
| V8 | Does a 15 s replay trip each alert within the budget? | Shorten `for:`, evaluation interval and rate windows |

---

## 10. Environment and ground rules [V]

- Stack: Alloy v1.5.1, Prometheus v3.0.1 (`--web.enable-remote-write-receiver`, `--enable-feature=exemplar-storage`, 6 h retention),
  Tempo 2.6.1, Loki 3.3.2 (6 h retention), Grafana 11.4.0. Tempo/Loki run as root so the named volumes are writable (earlier fix).
- Ports: 8080 UI, 3000 Grafana (admin/admin), 12345 Alloy UI (`curl -X POST localhost:12345/-/reload`), 9090 Prometheus, 3100, 3200, 4317/4318.
- Keep laptop-friendly: do not raise container memory limits without a reason. If the `legacy` profile OOMs Prometheus (`tx_id` makes about 4 new series/s),
  shorten the baseline window rather than the cardinality.
- Fork or work in your team's repo. **Do not open PRs back to `grafanamumbai/cost-of-noise`.**
- Team rules from before still apply: never force-push, do not prune Docker or delete volumes you did not create.
- Hackathon license/context: Apache 2.0; judges reward a working live demo, feasibility, metrics + logs + traces used together, reusability.

---

## 11. Lessons carried over from the earlier Incident Mode work (still valid)

- **Compute span metrics before sampling**, or RED metrics are wrong.
- **Verify config after an Alloy reload.** An Alloy reload returns HTTP 400 on a bad config. Check `alloy_config_hash` if a bind mount looks stale. Keep the previous config for rollback.
- Alerts need a deliberate `noDataState`. "No errors yet" must not read as an incident (`OK` for symptom alerts, `Alerting` for the dead-man alert).
- Loki's 24 h minimum applies to `retention_stream`, not `retention_period`. Compaction deletes asynchronously, so tests must not assume instant deletion.
- Tempo can be OOM-killed when large trace batches are re-posted. Do not bulk-replay traces on this laptop stack.
- The `wc` command on the dev Mac is aliased to another program. Use `command wc`.

## 12. Open decisions for the team

1. Pseudonymize vs mask emails (4.2.3): default to **mask**, upgrade only if time permits.
2. High-value threshold: default **INR 5,000**. Announce it in the README so judges see it is deliberate.
3. Bump Alloy/Grafana images: only if V4/V7 force it.
4. Build the stretch (section 8): decide at the 2:30 mark, only if P0 is green.
