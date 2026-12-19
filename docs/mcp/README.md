# mcp-grafana setup (5 minutes)

Prereqs: stack up (`make after`), Docker.

1. Token (Viewer service account, local only, never commit): `export T=$(scripts/create_grafana_token.sh)`
2. Pull the official server once: `docker pull mcp/grafana`
3. Add to your MCP client (see `client-config.example.json`; replace `<TOKEN>`):
   `docker run -i --rm -e GRAFANA_URL=http://host.docker.internal:3000 -e GRAFANA_SERVICE_ACCOUNT_TOKEN=$T mcp/grafana -t stdio`
4. Check: ask the client to "list Grafana datasources". Expect `prometheus`, `loki`, `tempo`, `testdata`.

Fallback without a token: replace the token variable with `-e GRAFANA_USERNAME=admin -e GRAFANA_PASSWORD=admin`.
Linux hosts: add `--add-host=host.docker.internal:host-gateway`.

Verified: `tools/list` over stdio against this stack returned the tools in `tools.md`. The Viewer token reads datasources and alert rules (HTTP 200).
Diagnostics client only; MCP is not part of the telemetry pipeline.
