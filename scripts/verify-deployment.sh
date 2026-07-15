#!/usr/bin/env sh
set -eu

MCP_URL="$(azd env get-value MCP_URL)"
WEB_URI="$(azd env get-value SERVICE_WEB_URI)"
CLIENT_ID="$(azd env get-value AZURE_AUTH_CLIENT_ID)"

PRM_STATUS="$(curl -sS -o /tmp/app-service-ema-prm.json -w '%{http_code}' \
  "${WEB_URI}/.well-known/oauth-protected-resource")"
if [ "$PRM_STATUS" -ne 200 ]; then
  echo "PRM endpoint returned HTTP $PRM_STATUS." >&2
  exit 1
fi

UNAUTH_STATUS="$(curl -sS -o /dev/null -w '%{http_code}' \
  -X POST "$MCP_URL" \
  -H 'content-type: application/json' \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"verification","version":"1.0"}}}')"
if [ "$UNAUTH_STATUS" -ne 401 ]; then
  echo "Unauthenticated MCP call returned HTTP $UNAUTH_STATUS; expected 401." >&2
  exit 1
fi

TOKEN="$(az account get-access-token --resource "api://${CLIENT_ID}" --query accessToken -o tsv)"
AUTH_HEADER="$(printf '%s: %s %s' Authorization Bearer "$TOKEN")"
AUTH_STATUS="$(curl -sS -o /tmp/app-service-ema-auth.json -w '%{http_code}' \
  -X POST "$MCP_URL" \
  -H "$AUTH_HEADER" \
  -H 'content-type: application/json' \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"verification","version":"1.0"}}}')"
if [ "$AUTH_STATUS" -lt 200 ] || [ "$AUTH_STATUS" -ge 300 ]; then
  echo "Authenticated MCP call returned HTTP $AUTH_STATUS." >&2
  cat /tmp/app-service-ema-auth.json >&2
  exit 1
fi

echo "Verified PRM, unauthenticated rejection, and authenticated MCP access."
