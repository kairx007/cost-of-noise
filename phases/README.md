# Phases: how two people (or two AI agents) build this without merge conflicts

Read order for any agent: `AGENTS.md` -> this file -> `docs/contracts.md` -> your phase file.
Master context and rationale: `project.md`. The brief: `PROBLEM_STATEMENT.md`.

Goal: a **working prototype** for the hackathon final (19 Dec 2026), a before/after proof, a live fault replay and a presentation.
It is not production software. Prefer the smallest thing that is demonstrably correct.

## The anti-conflict rule

**Every file has exactly one owning phase, and every phase has exactly one owner.**
You may only edit files your phase owns. If you need something changed in someone else's file, do not edit it:
comment on that phase's GitHub issue with label `contract-change`. Shared facts (names, labels, paths) live in
`docs/contracts.md`, which is frozen after Phase 0. Values that are decided late are published by their owner in
`docs/published/<phase>.md` (one file per phase, so nobody collides).

| Owner | Role | Phases |
|---|---|---|
| **A** (`kairx`) | Data, alerts, scaffold and Alloy pipeline | P0, P1, P2, P3, P4, P6, P8, P10 |
| **B** (`bytekandy`) | Platform and delivery | P5, P7, P9 (more phases can be moved to B: see TRACK.md) |

## Phase index

| Phase | Title | Owner | Priority | Time box | Depends on |
|---|---|---|---|---|---|
| [P0](phase-0-scaffold-contracts.md) | Scaffold, compose wiring, contracts | A | must | 25 min | none (do first) |
| [P1](phase-1-instrumentation.md) | Instrumentation and metric hygiene | A | must | 60 min | contracts only |
| [P2](phase-2-alloy-pipeline.md) | Alloy pipeline (metrics, logs, traces) | A | must | 90 min | P0 |
| [P3](phase-3-alerts-slo.md) | Alerts, SLOs, recording rules | A | must | 60 min | contracts only |
| [P4](phase-4-proof-measurement.md) | Measurement and proof invariants | A | must | 60 min | P1, P2 running |
| [P5](phase-5-dashboards.md) | Grafana dashboards | B | must | 60 min | P0, contracts |
| [P6](phase-6-mcp-replay.md) | mcp-grafana and fault replay runbook | A | must | 45 min | P3 |
| [P7](phase-7-recorder-stretch.md) | Incident recorder container | B | stretch | 60 min | P2, P3 |
| [P8](phase-8-sample-data.md) | Sample data and recorded before/after | A | should | 45 min | P4 |
| [P9](phase-9-presentation.md) | Presentation, demo script, README | B | must | 60 min | P4, P5 |
| [P10](phase-10-aws-deploy.md) | AWS deployment (single EC2 node, HTTPS, teardown) | A | should | 75 min | P0 (infra files can start any time); I1 for the smoke test |

## Dependency waves (what can run in parallel)

```
Wave 0:  A: P0 (25 min), then P1, P3         B: P0-independent work while P0 merges: spikes V1,V3,V4 on the unmodified stack, draft P9 deck, read P2 docs
Wave 1:  A: P1, P3        B: P2 (starts when P0 is merged)                           (parallel, disjoint files)
  ---- I1 integration gate: B pulls A's work, brings the stack up, runs the 8 checks in project.md section 9 ----
Wave 2:  A: P4, P6        B: P5
Wave 3:  A: P8, P10       B: P9, then P7 only if everything else is green
         (P10 infrastructure files have no dependencies and can be written at any time in waves 1-2)
  ---- I2 final gate: full replay rehearsal twice, results in reports/RESULTS.md ----
```

Cut line if time runs short: drop P7, then P10, then P8, then the SLO multi-window part of P3. P0-P6 and P9 are the minimum.

## File ownership map (no overlaps)

| Path | Owner phase |
|---|---|
| `docker-compose.yml`, `.env.example`, `Makefile` | P0 (kairx), then P7 (bytekandy). Strictly sequential: P7 starts only after P0 is merged. |
| `docs/contracts.md`, `phases/**`, `AGENTS.md` | P0 (frozen after) |
| `telemetry/alloy/config.legacy.alloy` | P0 (copy of original, never edited again) |
| `telemetry/alloy/config.alloy` | P2 (kairx), then P7 (bytekandy). Strictly sequential: P7 starts only after P2 is merged. |
| `telemetry/grafana/provisioning/datasources/**`, `.../dashboards/provider.yaml` | P0 |
| `telemetry/grafana/dashboards/cost-of-noise.json`, `service-health.json`, `incident-triage.json` | P5 |
| `telemetry/grafana/dashboards/recorded-before-after.json` | P8 |
| `telemetry/grafana/provisioning/alerting/**` | P3 |
| `telemetry/prometheus/prometheus.yml`, `telemetry/prometheus/rules/**` | P3 |
| `services/**` (except frontend) | P1 |
| `services/tests/**` | P1 |
| `scripts/measure.py`, `scripts/verify_invariants.py`, `reports/**`, `.github/workflows/ci.yml` | P4 |
| `docs/mcp/**`, `scripts/create_grafana_token.sh`, `scripts/replay_rehearsal.sh` | P6 |
| `recorder/**`, `docker-compose.recorder.yml` | P7 |
| `sample-data/**`, `scripts/seed_sample_data.py` | P8 |
| `presentation/**`, `README.md` | P9 |
| `deploy/aws/**`, `docker-compose.aws.yml` | P10 |
| `docs/published/pN.md` | phase N only |

## Git protocol

- Branch per phase: `phase-<n>/<slug>`, for example `phase-2/alloy-pipeline`. Small commits.
- Open a PR into `main` when the phase's acceptance criteria pass. The other person merges it (or self-merge if they are away). Squash is fine.
- Because file ownership is disjoint, `git merge` never conflicts. If git reports a conflict, someone edited a file they do not own. Stop and fix that.
- Pull `main` before starting each phase. Never force-push. Never rewrite another person's branch.
- Do not delete Docker volumes you did not create. Keep `COMPOSE_PROJECT_NAME` unique per person if you both run the stack on one machine.

## Definition of done (every phase)

1. All acceptance criteria in the phase file pass.
2. Everything you changed is inside the files your phase owns.
3. If you decided a late-bound name or number, it is written in `docs/published/<phase>.md`.
4. The stack still starts with `docker compose up --build -d` and `docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15` still runs.
5. The GitHub issues for the phase are closed with a one-line result.

## Integration gates

- **I1 (after wave 1):** B merges P1, P2, P3. Bring up the stack. Run the verification spikes V1-V8 from `project.md` section 9. Record outcomes in `docs/published/i1.md`. Any failing check becomes a fix inside the owning phase.
- **I2 (after wave 3):** run the full replay twice. Check every invariant in P4. Freeze the demo.
