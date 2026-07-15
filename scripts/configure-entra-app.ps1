$ErrorActionPreference = "Stop"

$vscodeClientId = "aebc6443-996d-45c2-90f0-388ff96faa56"
$azureCliClientId = "04b07795-8ddb-461a-bbee-02f9e1bf7b46"
$environmentName = azd env get-value AZURE_ENV_NAME
$displayName = "app-service-ema-mcp-$environmentName"

$clientId = azd env get-value AZURE_AUTH_CLIENT_ID 2>$null
if ([string]::IsNullOrWhiteSpace($clientId) -or $clientId -like "ERROR*") {
    $clientId = az ad app list --display-name $displayName --query "[0].appId" -o tsv
}

if ([string]::IsNullOrWhiteSpace($clientId) -or $clientId -eq "None") {
    $serviceManagementReference = $env:AZURE_SERVICE_MANAGEMENT_REFERENCE
    if ([string]::IsNullOrWhiteSpace($serviceManagementReference)) {
        $serviceManagementReference = azd env get-value AZURE_SERVICE_MANAGEMENT_REFERENCE 2>$null
    }

    $arguments = @(
        "ad", "app", "create",
        "--display-name", $displayName,
        "--sign-in-audience", "AzureADMyOrg"
    )
    if (-not [string]::IsNullOrWhiteSpace($serviceManagementReference) -and $serviceManagementReference -notlike "ERROR*") {
        $arguments += @("--service-management-reference", $serviceManagementReference)
    }
    $arguments += @("--query", "appId", "-o", "tsv")
    $clientId = az @arguments
    Write-Host "Created Microsoft Entra application $displayName ($clientId)."
}
else {
    Write-Host "Reusing Microsoft Entra application $displayName ($clientId)."
}

$objectId = az ad app show --id $clientId --query id -o tsv
$scopeId = az rest --method GET `
    --uri "https://graph.microsoft.com/v1.0/applications/$objectId`?`$select=api" `
    --query "api.oauth2PermissionScopes[?value=='user_impersonation'].id | [0]" -o tsv
if ([string]::IsNullOrWhiteSpace($scopeId) -or $scopeId -eq "None") {
    $scopeId = [guid]::NewGuid().ToString()
}

$permissionScope = @{
    id = $scopeId
    value = "user_impersonation"
    type = "User"
    isEnabled = $true
    adminConsentDisplayName = "Access the App Service MCP server"
    adminConsentDescription = "Allow this client to access the App Service MCP server on behalf of the signed-in user."
    userConsentDisplayName = "Access the App Service MCP server"
    userConsentDescription = "Allow this client to access the App Service MCP server on your behalf."
}

$scopePatch = @{
    identifierUris = @("api://$clientId")
    api = @{
        requestedAccessTokenVersion = 2
        oauth2PermissionScopes = @($permissionScope)
    }
} | ConvertTo-Json -Depth 8 -Compress

az rest --method PATCH `
    --uri "https://graph.microsoft.com/v1.0/applications/$objectId" `
    --headers "Content-Type=application/json" `
    --body $scopePatch | Out-Null

$preauthorizationPatch = @{
    api = @{
        requestedAccessTokenVersion = 2
        oauth2PermissionScopes = @($permissionScope)
        preAuthorizedApplications = @(
            @{ appId = $vscodeClientId; delegatedPermissionIds = @($scopeId) },
            @{ appId = $azureCliClientId; delegatedPermissionIds = @($scopeId) }
        )
    }
} | ConvertTo-Json -Depth 8 -Compress

az rest --method PATCH `
    --uri "https://graph.microsoft.com/v1.0/applications/$objectId" `
    --headers "Content-Type=application/json" `
    --body $preauthorizationPatch | Out-Null

azd env set AZURE_AUTH_CLIENT_ID $clientId
Write-Host "Configured api://$clientId/user_impersonation and preauthorized VS Code and Azure CLI."
