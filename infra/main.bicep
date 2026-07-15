targetScope = 'subscription'

@minLength(1)
@maxLength(24)
param environmentName string

param location string

@description('Microsoft Entra application ID exposed as the MCP API resource.')
param authClientId string

var tags = {
  'azd-env-name': environmentName
  workload: 'app-service-ema-mcp'
}

resource resourceGroup 'Microsoft.Resources/resourceGroups@2024-11-01' = {
  name: 'rg-${environmentName}'
  location: location
  tags: tags
}

module monitoring './modules/monitoring.bicep' = {
  name: 'monitoring'
  scope: resourceGroup
  params: {
    name: environmentName
    location: location
    tags: tags
  }
}

module web './modules/web.bicep' = {
  name: 'web'
  scope: resourceGroup
  params: {
    name: environmentName
    location: location
    tags: tags
    authClientId: authClientId
    applicationInsightsConnectionString: monitoring.outputs.connectionString
  }
}

module monitoringAccess './modules/monitoring-access.bicep' = {
  name: 'monitoring-access'
  scope: resourceGroup
  params: {
    applicationInsightsName: monitoring.outputs.applicationInsightsName
    principalId: web.outputs.principalId
  }
}

output AZURE_RESOURCE_GROUP string = resourceGroup.name
output AZURE_LOCATION string = location
output AZURE_AUTH_CLIENT_ID string = authClientId
output SERVICE_WEB_NAME string = web.outputs.name
output SERVICE_WEB_URI string = web.outputs.uri
output MCP_URL string = '${web.outputs.uri}/mcp'
output APPLICATIONINSIGHTS_NAME string = monitoring.outputs.applicationInsightsName
output LOG_ANALYTICS_WORKSPACE_NAME string = monitoring.outputs.workspaceName
