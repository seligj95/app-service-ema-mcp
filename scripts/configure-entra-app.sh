#!/usr/bin/env sh
set -eu

VSCODE_CLIENT_ID="aebc6443-996d-45c2-90f0-388ff96faa56"
AZURE_CLI_CLIENT_ID="04b07795-8ddb-461a-bbee-02f9e1bf7b46"

ENV_NAME="$(azd env get-value AZURE_ENV_NAME)"
APP_DISPLAY_NAME="app-service-ema-mcp-${ENV_NAME}"

CLIENT_ID="$(azd env get-value AZURE_AUTH_CLIENT_ID 2>/dev/null || true)"
case "$CLIENT_ID" in
  ""|ERROR*|*"not found"*)
    CLIENT_ID="$(az ad app list --display-name "$APP_DISPLAY_NAME" --query '[0].appId' -o tsv 2>/dev/null || true)"
    ;;
esac

if [ -z "$CLIENT_ID" ] || [ "$CLIENT_ID" = "None" ]; then
  SMR="${AZURE_SERVICE_MANAGEMENT_REFERENCE:-}"
  if [ -z "$SMR" ]; then
    SMR="$(azd env get-value AZURE_SERVICE_MANAGEMENT_REFERENCE 2>/dev/null || true)"
    case "$SMR" in ERROR*|*"not found"*) SMR="" ;; esac
  fi

  if [ -n "$SMR" ]; then
    CLIENT_ID="$(az ad app create \
      --display-name "$APP_DISPLAY_NAME" \
      --sign-in-audience AzureADMyOrg \
      --service-management-reference "$SMR" \
      --query appId -o tsv)"
  else
    CLIENT_ID="$(az ad app create \
      --display-name "$APP_DISPLAY_NAME" \
      --sign-in-audience AzureADMyOrg \
      --query appId -o tsv)"
  fi
  echo "Created Microsoft Entra application $APP_DISPLAY_NAME ($CLIENT_ID)."
else
  echo "Reusing Microsoft Entra application $APP_DISPLAY_NAME ($CLIENT_ID)."
fi

OBJECT_ID="$(az ad app show --id "$CLIENT_ID" --query id -o tsv)"
SCOPE_ID="$(az rest --method GET \
  --uri "https://graph.microsoft.com/v1.0/applications/${OBJECT_ID}?%24select=api" \
  --query "api.oauth2PermissionScopes[?value=='user_impersonation'].id | [0]" -o tsv)"

if [ -z "$SCOPE_ID" ] || [ "$SCOPE_ID" = "None" ]; then
  SCOPE_ID="$(python3 -c 'import uuid; print(uuid.uuid4())')"
fi

SCOPE_PATCH_BODY="$(jq -n \
  --arg clientId "$CLIENT_ID" \
  --arg scopeId "$SCOPE_ID" \
  '{
    identifierUris: [("api://" + $clientId)],
    api: {
      requestedAccessTokenVersion: 2,
      oauth2PermissionScopes: [{
        id: $scopeId,
        value: "user_impersonation",
        type: "User",
        isEnabled: true,
        adminConsentDisplayName: "Access the App Service MCP server",
        adminConsentDescription: "Allow this client to access the App Service MCP server on behalf of the signed-in user.",
        userConsentDisplayName: "Access the App Service MCP server",
        userConsentDescription: "Allow this client to access the App Service MCP server on your behalf."
      }]
     }
   }')"

az rest --method PATCH \
  --uri "https://graph.microsoft.com/v1.0/applications/${OBJECT_ID}" \
  --headers "Content-Type=application/json" \
  --body "$SCOPE_PATCH_BODY" >/dev/null

PREAUTH_PATCH_BODY="$(jq -n \
  --arg scopeId "$SCOPE_ID" \
  --arg vscode "$VSCODE_CLIENT_ID" \
  --arg azureCli "$AZURE_CLI_CLIENT_ID" \
  '{
    api: {
      requestedAccessTokenVersion: 2,
      oauth2PermissionScopes: [{
       id: $scopeId,
       value: "user_impersonation",
       type: "User",
       isEnabled: true,
       adminConsentDisplayName: "Access the App Service MCP server",
       adminConsentDescription: "Allow this client to access the App Service MCP server on behalf of the signed-in user.",
       userConsentDisplayName: "Access the App Service MCP server",
       userConsentDescription: "Allow this client to access the App Service MCP server on your behalf."
      }],
      preAuthorizedApplications: [
        {appId: $vscode, delegatedPermissionIds: [$scopeId]},
        {appId: $azureCli, delegatedPermissionIds: [$scopeId]}
      ]
    }
  }')"

az rest --method PATCH \
  --uri "https://graph.microsoft.com/v1.0/applications/${OBJECT_ID}" \
  --headers "Content-Type=application/json" \
  --body "$PREAUTH_PATCH_BODY" >/dev/null

azd env set AZURE_AUTH_CLIENT_ID "$CLIENT_ID"
echo "Configured api://${CLIENT_ID}/user_impersonation and preauthorized VS Code and Azure CLI."
