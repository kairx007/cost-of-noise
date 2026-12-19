# Phase 6: mcp-grafana and the live fault replay runbook

**Owner:** A | **Priority:** must | **Time box:** 45 min | **Depends on:** P3 (alerts) and a running optimized stack | **Unblocks:** P9

## Goal
At the judging table a fault is triggered live. We must show the alert firing and then diagnose it through `mcp-grafana` against `http://localhost:3000`
with no blind spot. This phase makes that repeatable and rehearsed.

## In scope
1. `scripts/create_grafana_token.sh`: creates a Grafana service account with minimum role (Viewer plus alert read) and prints a token via the Grafana HTTP API (`admin`/`admin`). Never commit the token.
2. `docs/mcp/README.md`: exact setup: the official image run with `GRAFANA_URL` and `GRAFANA_SERVICE_ACCOUNT_TOKEN` over stdio, plus an example client config JSON (`docs/mcp/client-config.example.json`). Fallback with `GRAFANA_USERNAME`/`GRAFANA_PASSWORD`.
3. **List the real tool names** the server exposes (`tools/list`) and write them in `docs/mcp/tools.md`; do not rely on memory. Note whether Prometheus, Loki, alerting and Tempo are all reachable. If Tempo is not, document the HTTP API fallback commands (curl).
4. `docs/mcp/runbook.md`: one row per fault (`gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`): the alert that must fire, the exact prompts/queries to give the AI, the evidence expected (metric, log line, trace attribute), and the root-cause sentence.
5. `scripts/replay_rehearsal.sh`: runs each fault for the duration, polls the Grafana rules API, and prints a table: fault, alert that fired, seconds to fire. Record results in `docs/published/p6.md`. Rehearse **twice**.
6. Judge-path checklist: how to verify `POST /admin/fault` also works directly (not only via traffic-gen), and how to reset to `normal`.

## Out of scope
- Building alerts or dashboards (P3, P5).
- Making MCP part of the product pipeline. It is a diagnostics client only.
- Authentication hardening beyond a least-privilege service account.
- Recording the demo video (P9).

## Files owned
`scripts/create_grafana_token.sh`, `scripts/replay_rehearsal.sh`, `docs/mcp/**`, `docs/published/p6.md`.

## Steps
1. Branch `phase-6/mcp-replay`. Get the stack running on `make after`.
2. Create the token; run the official MCP server; connect your AI client; list tools.
3. For each fault: trigger it, wait for the alert, then diagnose using only MCP queries. Write what worked into the runbook, including the exact words that got the right answer.
4. Run `scripts/replay_rehearsal.sh` twice and save the table.

## Acceptance criteria
- A teammate with no prior context can follow `docs/mcp/README.md` and have MCP connected in under 5 minutes.
- For every fault, the runbook shows alert, metric evidence, log evidence and trace evidence, obtained through MCP (or the documented fallback).
- The rehearsal table shows every alert firing within the time budget twice in a row.
- No secrets in git.

## Risks and fallbacks
- A tool is missing or renamed: use the fallback curl commands and say so in the runbook; practice the fallback once.
- Fault shorter than the alert window: tell P3 (comment on its issue) which alert needs a shorter window.
