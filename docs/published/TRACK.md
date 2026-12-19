# TRACK: live status of every phase (agents read THIS first, not the whole repo)

Rule: each phase PR updates ONLY its own section below (keeps merges conflict-free). Keep it short. Facts only, measured not assumed.
Status values: `todo` | `in-progress` | `PR open` | `merged`.

## Repo map (stable)
- Frozen names/labels/paths: `docs/contracts.md` (read only the sections your phase file cites)
- Phase scope/owned files/steps/acceptance: `phases/phase-<n>-*.md`
- Ownership + dependency waves: `phases/README.md` (only if unsure who owns a file)
- Rationale: `project.md` (only sections your phase file points to)
- Branch: `phase-<n>/<slug>`. Owners: A=kairx (P0,1,2,3,4,6,8,10), B=bytekandy (P5,7,9); P2 moved to kairx on 2026-12-19, more can move to B

## Status board
| Phase | Owner | Status | PR | Issues |
|---|---|---|---|---|
| P0 | A | merged | #30 | closed #1, #2, #3 |
| P1 | A | merged | #31 | closed #4, #5, #6 |
| P2 | A | pr-open | (see PR) | #7, #8, #9 |
| P3 | A | pr-open | (see PR) | - |
| P4 | A | todo | - | - |
| P5 | B | PR open | see PR | #16, #17 |
| P6 | A | todo | - | - |
| P7 | B | todo | - | - |
| P8 | A | todo | - | - |
| P9 | B | todo | - | - |
| P10 | A | todo | - | - |

Gates: I1 (after P1,P2,P3 merged; 8 checks in project.md s9) = not run. I2 (final replay x2 -> reports/RESULTS.md) = not run.

## Per-phase handoff (owner fills their section when the PR is opened)
Template:
```
### P<n>: <title>  [status]
- Delivered: <files actually created>
- Verified: <command -> real result>
- Published facts: <names, ports, versions, measured numbers; or link docs/published/p<n>.md>
- Deviations / [?] resolved: <what changed vs plan>
- Next phase must know: <1-3 lines>
- contract-change requests open: <issue links or none>
```

### P0: Scaffold, compose wiring, contracts  [merged]
- Delivered: `docker-compose.yml` + `.env.example` wiring (`ALLOY_CONFIG`, `TELEMETRY_PROFILE`, `TRAFFIC_SEED`, rules/dashboards mounts, Alloy `GOMEMLIMIT=200MiB`), `telemetry/alloy/config.legacy.alloy` (identical copy), `Makefile`, dashboard provider, `testdata` datasource, layout dirs, phase plans, `AGENTS.md`, frozen `docs/contracts.md`, this file.
- Verified: `make before` -> Alloy runs `config.legacy.alloy`, services get `TELEMETRY_PROFILE=legacy`; `make after` -> `config.alloy`, `optimized`; all 10 containers up, UI 8080 / Prometheus 9090 / Grafana 3000 / Alloy ready all OK; `make replay` ran all 4 faults; Grafana lists uid `testdata` (`grafana-testdata-datasource`); rules and dashboards mounts visible in the containers.
- Published facts: compose uses fixed `container_name`, so **always run through `make`** (pins `COMPOSE_PROJECT_NAME=cost-of-noise`). Plain `docker compose` from another folder name conflicts. `make reset CONFIRM=yes` deletes this project's volumes (use before a clean measurement, since Prometheus data survives a profile switch). `TRAFFIC_SEED` is passed as an empty string when unset: treat empty as unset. Docker Desktop here has about 4 GB; the whole stack ran fine.
- Deviations / [?] resolved: `testdata` datasource id works on Grafana 11.4.0. `make validate` (alloy fmt/validate, promtool) was not run: P2 owns `config.alloy`. `alloy validate` availability on v1.5.1 still unchecked.
- Next phase must know: contracts are frozen once P0 merges; changes only via a `contract-change` comment. An Alloy/Grafana image bump needs a `contract-change` on the P0 issue (kairx applies it).
- contract-change requests open: none. Issue #3 closed: cross-owner review is flexible; contract fixes go through a `contract-change` comment.

### P1: Instrumentation and metric hygiene  [merged #31]
- Delivered: `services/common/telemetry.py` (profile switch, `build_metrics`, bounding, pre-init, settlement helpers), the 3 `app.py` files, `services/traffic_gen/runner.py` (seed + journal), `services/tests/` (conftest + 3 new test files), `docs/published/p1.md` (decision log D1-D13).
- Verified: `pytest -q` in the py3.12 service image -> 23 passed. `make after`: 0 banned labels in all 3 `/metrics`; 54 request series (also 54 in Prometheus); mismatch counter 0.0 x 4 corridors before any fault; normal mode settled == charged (45,136.30); `silent_mismatch` 12 s: charged +27,201.44 vs settled +2,720.16, counter 0 -> 14, still HTTP 200; `settlement_slow` WARN logged; `make replay` ok.
- Published facts: label sets and headers in `docs/published/p1.md` s2. `/pay` returns `X-Tx-Id` and `X-Trace-Id` on every outcome. Journal: `docker exec traffic-gen cat /tmp/traffic_journal.jsonl` (lost on container recreate). `TRAFFIC_SEED` empty = unset. Tests run in the py3.12 image (host python 3.15 cannot build pydantic-core).
- Deviations / [?] resolved: `exclude_spans` exists in `opentelemetry-instrumentation-fastapi==0.50b0`. Added the two correlation headers (not in the phase text, reason in D9). Unknown corridor/tier -> `na` in optimized (D4).
- Next phase must know: `/health`, `/metrics` and ASGI send/receive spans exist only under `legacy`, so P2 must prove its span filter against legacy services. Apps still emit DEBUG, emails and card last-4 in both profiles. Settled/charged ratio is ~1.0 normally and ~0.1 in a pure mismatch window.
- contract-change requests open: none.

## P2: Alloy pipeline (kairx, PR open)

Done: metrics, logs and traces paths in `config.alloy`, `make validate` fixed. Full facts, measured numbers, decisions and what was NOT verified are in `docs/published/p2.md`. Key: spanmetrics latency is in milliseconds; high-value sampling uses `fintech.high_value`; optimized-services run was not completed.

## P3: alerts and SLOs (kairx, PR open)

8 rules in `Fintech-Symptoms`, legacy folder deleted, recording rules added. Fault time-to-fire NOT measured; see `docs/published/p3.md`.

### P5: Grafana dashboards  [PR open]
- Delivered: `telemetry/grafana/dashboards/{cost-of-noise,service-health,incident-triage}.json` (uids as in contracts s9).
- Verified: all 3 provision in Grafana; every Prometheus panel query returns data on the live stack (series-saved % is intentionally empty until `before_series` is set); Loki WARN/ERROR and Tempo `{status=error}` queries return results. Screenshots and exemplar click-through NOT checked.
- Published facts: variables `before_series`, `price_per_gb_logs`, `price_per_gb_traces`, `price_per_1k_series` default 0 (assumptions, not prices). Latency panels use `traces_span_metrics_duration_milliseconds_bucket` with exemplars. Fault mode shown only as an annotation.
- Deviations / [?] resolved: alert-notifications and traces-kept panels are text pointers to `reports/*.json` (no live metric exists). Series AFTER is Prometheus head series (includes self metrics).
- Next phase must know: after P4 merges, set `before_series` from `reports/before.json`. P9 needs screenshots.
- contract-change requests open: none.

(P4, P6..P10 sections are added by their owners.)
