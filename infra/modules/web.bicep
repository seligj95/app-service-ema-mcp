targetScope = 'resourceGroup'

param name string
param location string = resourceGroup().location
param tags object = {}

@description('Microsoft Entra application ID exposed as the MCP API resource.')
param authClientId string

@secure()
param applicationInsightsConnectionString string

@description('Python runtime available on Azure App Service Linux.')
param pythonVersion string = '3.14'

@description('App Service plan SKU. Basic B1 keeps this public reference sample inexpensive.')
param skuName string = 'B1'

var suffix = take(uniqueString(subscription().id, resourceGroup().id, name), 6)
var planName = 'asp-${name}-${suffix}-b1'
var webName = take('app-${name}-${suffix}', 60)
var apiScope = 'api://${authClientId}/user_impersonation'

// Known public client IDs. Entra has no Dynamic Client Registration, so MCP
// clients must be preauthorized and allowed explicitly.
var visualStudioCodeClientId = 'aebc6443-996d-45c2-90f0-388ff96faa56'
var azureCliClientId = '04b07795-8ddb-461a-bbee-02f9e1bf7b46'

resource plan 'Microsoft.Web/serverfarms@2024-11-01' = {
  name: planName
  location: location
  tags: tags
  kind: 'linux'
  sku: {
    name: skuName
    tier: 'Basic'
    size: skuName
    capacity: 1
  }
  properties: {
    reserved: true
  }
}

resource web 'Microsoft.Web/sites@2024-11-01' = {
  name: webName
  location: location
  tags: union(tags, {
    'azd-service-name': 'web'
  })
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    reserved: true
    httpsOnly: true
    clientAffinityEnabled: false
    publicNetworkAccess: 'Enabled'
    siteConfig: {
      linuxFxVersion: 'PYTHON|${pythonVersion}'
      alwaysOn: true
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      scmMinTlsVersion: '1.2'
      http20Enabled: true
      remoteDebuggingEnabled: false
      healthCheckPath: '/health'
      appCommandLine: 'python -m uvicorn --app-dir src ema_app_service.app:app --host 0.0.0.0 --port 8000'
      appSettings: [
        {
          name: 'SCM_DO_BUILD_DURING_DEPLOYMENT'
          value: 'true'
        }
        {
          name: 'ENABLE_ORYX_BUILD'
          value: 'true'
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: applicationInsightsConnectionString
        }
        {
          name: 'WEBSITE_AUTH_PRM_DEFAULT_WITH_SCOPES'
          value: apiScope
        }
      ]
    }
  }
}

resource authSettings 'Microsoft.Web/sites/config@2024-11-01' = {
  parent: web
  name: 'authsettingsV2'
  properties: {
    platform: {
      enabled: true
      runtimeVersion: '~1'
    }
    globalValidation: {
      requireAuthentication: true
      unauthenticatedClientAction: 'Return401'
      excludedPaths: [
        '/'
        '/health'
      ]
    }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: {
          clientId: authClientId
          openIdIssuer: '${environment().authentication.loginEndpoint}${subscription().tenantId}/v2.0'
        }
        validation: {
          allowedAudiences: [
            authClientId
            'api://${authClientId}'
          ]
          defaultAuthorizationPolicy: {
            allowedApplications: [
              visualStudioCodeClientId
              azureCliClientId
            ]
          }
        }
      }
    }
    login: {
      tokenStore: {
        enabled: false
      }
    }
  }
}

resource ftpPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-11-01' = {
  parent: web
  name: 'ftp'
  properties: {
    allow: false
  }
}

resource scmPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-11-01' = {
  parent: web
  name: 'scm'
  properties: {
    allow: false
  }
}

output id string = web.id
output name string = web.name
output uri string = 'https://${web.properties.defaultHostName}'
output principalId string = web.identity.principalId
