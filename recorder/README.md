# Incident recorder (P7, opt-in)

On a page-level alert, start `recorder-loki` + `recorder-tempo` and keep full detail (all log levels, 100% of traces) for the incident. They stop on resolve or after a TTL. "Pay for debug data only when something is broken."

Run the controller on the host (it drives the docker CLI; this is a demo shortcut, in Kubernetes it would be a Job):

    python3 recorder/controller.py            # :8099, env RECORDER_TTL=600 RECORDER_COOLDOWN=30
    curl -X POST localhost:8099/start         # manual toggle (also /stop), GET /status, GET /metrics

Grafana contact point `recorder-webhook` (host.docker.internal:8099) is routed from `severity=page` alerts. Datasources `recorder-loki` (:3101) and `recorder-tempo` (:3201) are provisioned. Default `docker compose up` does not start the recorder.
