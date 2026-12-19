# Phase 7: Incident recorder container (stretch)

**Owner:** B | **Priority:** stretch (start only when P0-P6 and P9 are green) | **Time box:** 60 min | **Depends on:** P2, P3 | **Unblocks:** nothing

## Goal
The differentiator: on a red alert, a small **recorder** stack starts and stores full-detail telemetry for the incident; when the alert resolves
(or a TTL expires) it stops. Pitch: "pay for debug data only when something is broken."
The lead-up to the incident is already covered by tail sampling (every bad trace is kept on its own merits), so no buffer is built.

## In scope
1. `docker-compose.recorder.yml` (separate override file) with a small `recorder-loki` and `recorder-tempo`, short retention, strict `mem_limit`, started by profile `recorder`. Not part of the default stack.
2. `recorder/controller.py` (standard library only): a tiny HTTP receiver for the Grafana webhook (`POST /webhook`) that, on `firing` for a configured alert, (a) writes `recorder/state/incident.json` `{active, service, started_at, ttl}` and (b) starts the recorder containers (`docker compose -f docker-compose.recorder.yml --profile recorder up -d`); on `resolved` or TTL, flips the flag and stops them. `GET /healthz`, `GET /state`.
3. Alloy gate (edit `telemetry/alloy/config.alloy` **after P2 is merged**, at the marked `// EXTENSION POINT: recorder`): `local.file` watching `incident.json`; while active, additionally send **already redacted** full logs (including DEBUG) and 100% traces for the affected service to the recorder endpoints. No change to the main path.
4. Grafana datasources `recorder-loki` and `recorder-tempo` appended in a **new file** `telemetry/grafana/provisioning/datasources/recorder.yaml` (so `datasources.yaml` is not touched).
5. Webhook contact point: ask P3's owner (A) via a `contract-change` comment to add a second contact point or route pointing at the controller. B must not edit alerting files.
6. Safety: TTL (default 10 min), a cooldown, max one active service, `incident_recorder_active` metric on the controller, README section in `recorder/README.md` explaining the Docker socket shortcut (demo only; Kubernetes in production).

## Out of scope
- A pre-alert buffer store, backfill/copy of old data, persisted multi-service state machines, HMAC-signed webhooks beyond a shared secret, high availability.
- Unredacted data in the recorder (must receive only post-redaction data).
- Extra detail metric labels. The four banned labels must never return.
- Anything that could destabilize the main stack: if memory is tight, cut this phase.

## Files owned
`docker-compose.recorder.yml`, `recorder/**`, `telemetry/grafana/provisioning/datasources/recorder.yaml`, `telemetry/alloy/config.alloy` (the extension point only), `docs/published/p7.md`.

## Steps
1. Branch `phase-7/recorder`. Confirm free RAM with the main stack up.
2. Start with the controller and compose override; trigger it manually with `curl`.
3. Add the Alloy gate and verify main-path numbers do not change.
4. Wire the alert webhook (with A). Run the `gateway_503` fault end to end.

## Acceptance criteria
- Default `docker compose up` is unchanged and unaffected (recorder is opt-in).
- Fault on -> within about 30 s the recorder is up and Grafana shows DEBUG logs and 100% traces for the affected service in the recorder datasources.
- Fault off or TTL -> recorder stops; main-path savings numbers unchanged.
- Recorder data contains zero PII.

## Risks and fallbacks
- Not enough memory: cut. Demo the idea as a slide plus a manual `curl` toggle.
- Docker socket access refused: run the controller on the host instead of in a container.
