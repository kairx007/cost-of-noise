# Phase 0: Scaffold, compose wiring, contracts

**Owner:** A (kairx) | **Priority:** must | **Time box:** 25 min | **Depends on:** nothing | **Unblocks:** P2, P5, P7 (and everyone's Docker runs)

## Goal
Make every shared file change **once, up front**, so no later phase needs to touch `docker-compose.yml`, datasources or the directory layout.
After this phase merges, A and B work in fully disjoint files.

## In scope
1. `docker-compose.yml` (the only phase besides P7 that edits it):
   - Alloy: `command` uses `/etc/alloy/${ALLOY_CONFIG:-config.alloy}`.
   - All three apps and `traffic-gen`: pass `TELEMETRY_PROFILE: ${TELEMETRY_PROFILE:-optimized}`; traffic-gen also `TRAFFIC_SEED: ${TRAFFIC_SEED:-}`.
   - Prometheus: also mount `./telemetry/prometheus/rules:/etc/prometheus/rules:ro`.
   - Grafana: mount `./telemetry/grafana/dashboards:/var/lib/grafana/dashboards:ro`.
   - Alloy gets `GOMEMLIMIT` below its `mem_limit`. Keep other memory limits unchanged.
2. `telemetry/grafana/provisioning/dashboards/provider.yaml` pointing at `/var/lib/grafana/dashboards`.
3. `telemetry/grafana/provisioning/datasources/datasources.yaml`: add the `testdata` datasource (`type: grafana-testdata-datasource`, uid `testdata`) `[?]` confirm it loads on Grafana 11.4.0.
4. `telemetry/alloy/config.legacy.alloy`: byte-for-byte copy of the current `config.alloy`. Never edited again.
5. `.env.example`: add `TELEMETRY_PROFILE`, `ALLOY_CONFIG`, `TRAFFIC_SEED` with comments.
6. `Makefile` targets: `up`, `down`, `before` (legacy profile + legacy Alloy), `after` (optimized), `replay`, `validate` (alloy fmt/validate, promtool), `test`.
7. Create the directories and `.gitkeep` files listed in `docs/contracts.md` section 11.
8. Review `docs/contracts.md` with B (bytekandy), fix anything wrong, then **freeze** it.

## Out of scope
- Any change to `services/**`, `config.alloy`, alert rules, dashboards content, scripts.
- Changing image versions. (Bump Alloy/Grafana only if a later phase reports an `alloy validate` or provisioning failure, then B requests it with a `contract-change` comment and A applies it.)
- Adding new services (recorder is P7).

## Files owned
`docker-compose.yml`, `.env.example`, `Makefile`, `telemetry/alloy/config.legacy.alloy`, `telemetry/grafana/provisioning/datasources/datasources.yaml`,
`telemetry/grafana/provisioning/dashboards/provider.yaml`, `docs/contracts.md`, `phases/**`, `AGENTS.md`, all `.gitkeep` files.

## Steps
1. `git checkout -b phase-0/scaffold`.
2. `cp telemetry/alloy/config.alloy telemetry/alloy/config.legacy.alloy`.
3. Edit compose and `.env.example` as above. Run `docker compose config --quiet`.
4. Add provider and datasource. Add Makefile. Create dirs.
5. `docker compose up --build -d`, open Grafana, confirm provisioning logs show no errors.
6. `make before` brings the stack up on the legacy config; `make after` on the (still unchanged) config. Both must start.
7. PR to `main`, ping bytekandy (B) to review and merge, so B can start P2.

## Acceptance criteria
- `docker compose config --quiet` passes; `make before` and `make after` both start the whole stack.
- `ALLOY_CONFIG=config.legacy.alloy` runs Alloy with the legacy file (visible in the Alloy UI at :12345).
- Grafana has the `testdata` datasource (or a note in `docs/published/p0.md` that it does not and the fallback used).
- Prometheus container sees `/etc/prometheus/rules`; Grafana container sees `/var/lib/grafana/dashboards`.
- `docs/contracts.md` reviewed and approved by B (bytekandy).

## Risks and fallbacks
- Testdata plugin id differs on this Grafana version: use `GF_INSTALL_PLUGINS` is not allowed offline, so fall back to embedding recorded data as a plain Prometheus-free "Text/Table" panel (P8 adapts).
- Docker Desktop not running: start it first. Nothing else can be verified without it.
