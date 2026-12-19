#!/usr/bin/env sh
# Create a Viewer service account in the local Grafana and print a token. Never commit the token.
# Usage: scripts/create_grafana_token.sh   (Grafana on localhost:3000, admin/admin; override GRAFANA_URL, GRAFANA_AUTH)
# Token names must be unique across the org, so the account and token share a timestamped name.
set -eu
URL="${GRAFANA_URL:-http://localhost:3000}"; AUTH="${GRAFANA_AUTH:-admin:admin}"
NAME="mcp-viewer-$(date +%s)"
ID=$(curl -fsS -u "$AUTH" -H 'content-type: application/json' -d "{\"name\":\"$NAME\",\"role\":\"Viewer\"}" "$URL/api/serviceaccounts" | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
curl -fsS -u "$AUTH" -H 'content-type: application/json' -d "{\"name\":\"$NAME\"}" "$URL/api/serviceaccounts/$ID/tokens" | python3 -c 'import json,sys;print(json.load(sys.stdin)["key"])'
