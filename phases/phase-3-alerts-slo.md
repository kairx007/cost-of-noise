# Phase 3: Alerts, SLOs and recording rules

**Owner:** A | **Priority:** must | **Time box:** 60 min | **Depends on:** `docs/contracts.md` only (verify against P1/P2 at I1) | **Unblocks:** P5, P6, P7

## Goal
Remove alert noise and add symptom-based alerts that fire reliably, within seconds, on the four faults, including the HTTP 200 silent mismatch,
without ever paging on normal traffic.

## In scope
1. **Recording rules** `telemetry/prometheus/rules/sli.yml` (series names fixed in `docs/contracts.md` section 7), and `rule_files` in `prometheus.yml`. Check with `promtool check rules`.
2. **Delete** every rule in `noisy-alerts.yaml` (delete the file, add the new ones in new files). Folder `Fintech-Noise` disappears.
3. **New rules** (folder `Fintech-Symptoms`, uids in `docs/contracts.md` section 8), each with `for`, severity, `service`, `team`, `summary`, `description`, `runbook_url`:
   - `slo_availability_fast_burn` and `slo_availability_slow_burn`: 99.9% availability on `payment-gateway` `/pay`, multi-window burn rate. Windows scaled down for the demo (document the real-world values in the annotation).
   - `latency_p95_degradation`: p95 above 0.8 s for 2 m. One rule replaces both legacy latency rules.
   - `silent_settlement_mismatch_counter`: `increase(fintech_silent_settlement_mismatch_total[2m]) > 0`.
   - `silent_settlement_mismatch_ratio`: `fintech:settlement_gap_ratio:rate2m > 0.005` (independent detector).
   - `fraud_check_degradation`: error ratio on `fraud-check` or timeout log rate.
   - `pipeline_deadman`: no spans or no samples received for 2 m, `noDataState: Alerting`.
   - `cardinality_budget`: `prometheus_tsdb_head_series` above a budget for 10 m, severity `ticket`.
4. **Contact point and notification policy** (webhook to a harmless local URL or Grafana itself), group by `alertname, service`, short `group_wait`, sensible `repeat_interval`.
5. `scripts`-free verification: document in the file header how to query rule state through the Grafana API (`/api/prometheus/grafana/api/v1/rules`) for P4/P6.
6. Publish the measured detection latency per fault in `docs/published/p3.md` after I1 (fault on, seconds until firing).

## Out of scope
- Any dashboard (P5), mcp-grafana config (P6), Alloy changes (P2), app changes (P1).
- Alerting on `fintech_active_fault_mode` (forbidden). Alerting on `user_id`/`tx_id`.
- Inhibit rules (Grafana's Alertmanager has none here). De-duplicate with one rule per symptom and grouping.
- External notifiers (Slack, email): a local webhook is enough for a prototype.

## Files owned
`telemetry/prometheus/prometheus.yml`, `telemetry/prometheus/rules/**`, `telemetry/grafana/provisioning/alerting/**` (including deleting `noisy-alerts.yaml`), `docs/published/p3.md`.

## Steps
1. Branch `phase-3/alerts`. Write recording rules first, validate with `promtool`.
2. Write alert rules as provisioned YAML modelled on the existing file structure (datasource uid `prometheus`, reduce and threshold expressions).
3. Short-fault tuning: the judge's fault may last only about 15 s. Use evaluation interval 10 s, `for` 0-30 s, rate windows `[1m]` or `[2m]` for the page-level alerts.
4. At I1, start `make after`, inject each fault with `POST /admin/fault`, record time-to-fire.

## Acceptance criteria
- `promtool check rules` passes; Grafana provisions the folder `Fintech-Symptoms` with all 8 rules and no `Fintech-Noise` folder.
- Normal traffic for 10 minutes: **zero** firing alerts.
- Each fault fires its expected alert(s) within 60 s: `gateway_503` -> burn; `slow_settlement` -> latency; `silent_mismatch` -> both mismatch rules; `fraud_timeout` -> fraud rule.
- `pipeline_deadman` fires when Alloy is stopped, and clears when it restarts.

## Risks and fallbacks
- First-increment problem: relies on P1's pre-initialization. If missing, the ratio detector still catches the mismatch.
- Unit mismatch on threshold expressions in provisioned YAML: test one rule, then copy the pattern.
