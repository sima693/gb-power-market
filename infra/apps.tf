locals {
  api_image = "${azurerm_container_registry.main.login_server}/gbpower-api:2"
  # The dashboard is on GitHub Pages at var.site_url. The old storage website
  # now only redirects there, but stays in CORS for anyone with it open.
  site_origin  = trimsuffix(azurerm_storage_account.web.primary_web_endpoint, "/")
  www_site     = replace(var.site_url, "https://", "https://www.")
  cors_origins = join(",", [var.site_url, local.www_site, local.site_origin])
}

resource "azurerm_container_app_environment" "main" {
  name                = "gbpower-env"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags = {
    Monitoring = "None"
  }

  lifecycle {
    ignore_changes = [workload_profile]
  }
}

resource "azurerm_container_app" "api" {
  name                         = "gbpower-api"
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azurerm_container_app_environment.main.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  tags = {
    Monitoring = "None"
  }

  lifecycle {
    ignore_changes = [
      template[0].cooldown_period_in_seconds,
      template[0].polling_interval_in_seconds,
      ingress[0].traffic_weight,
    ]
  }

  secret {
    name  = "database-url"
    value = "postgresql+psycopg://gbpower:${random_password.db.result}@${azurerm_postgresql_flexible_server.main.fqdn}:5432/gbpower?sslmode=require"
  }

  secret {
    name  = "registry-password"
    value = azurerm_container_registry.main.admin_password
  }

  secret {
    name  = "acs-connection-string"
    value = azurerm_communication_service.alerts.primary_connection_string
  }

  secret {
    name  = "alert-secret"
    value = random_password.alert_secret.result
  }

  registry {
    server               = azurerm_container_registry.main.login_server
    username             = azurerm_container_registry.main.admin_username
    password_secret_name = "registry-password"
  }

  ingress {
    external_enabled = true
    target_port      = 8000
    transport        = "http"
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = 1
    max_replicas = 1
    container {
      name   = "api"
      image  = local.api_image
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name        = "DATABASE_URL"
        secret_name = "database-url"
      }
      env {
        name  = "AGILE_PRODUCT_CODE"
        value = "auto"
      }
      env {
        name  = "DEFAULT_GSP"
        value = "C"
      }
      # The app is only reachable through the Container Apps proxy.
      env {
        name  = "FORWARDED_ALLOW_IPS"
        value = "*"
      }
      env {
        name  = "CORS_ORIGINS"
        value = local.cors_origins
      }
      env {
        name  = "EMAIL_BACKEND"
        value = "azure"
      }
      env {
        name        = "ACS_CONNECTION_STRING"
        secret_name = "acs-connection-string"
      }
      env {
        name  = "EMAIL_SENDER_ADDRESS"
        value = local.email_sender
      }
      env {
        name        = "ALERT_SECRET"
        secret_name = "alert-secret"
      }
      env {
        name  = "PUBLIC_SITE_URL"
        value = var.site_url
      }
      env {
        name  = "PUBLIC_API_URL"
        value = var.public_api_url
      }
    }
  }
}

# The API environment is Express, which cannot run jobs. ConsumptionOnly is the
# smallest environment that can run the migration and the half-hour collector.
# Its outbound addresses are allowed on Postgres by the rules
# allow-jobs-158-158-172-234 and allow-jobs-158-158-173-27. The provider cannot
# plan those addresses in the same step that creates the environment, so the
# rules are not Terraform resources.
resource "azapi_resource" "jobs_env" {
  type                      = "Microsoft.App/managedEnvironments@2025-10-02-preview"
  name                      = "gbpower-jobs"
  schema_validation_enabled = false
  parent_id = azurerm_resource_group.main.id
  location  = azurerm_resource_group.main.location
  tags = {
    Monitoring = "None"
  }
  body = {
    properties = {
      environmentMode = "ConsumptionOnly"
    }
  }
}

resource "azurerm_container_app_job" "migrate" {
  name                         = "gbpower-migrate"
  location                     = azurerm_resource_group.main.location
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azapi_resource.jobs_env.id
  replica_timeout_in_seconds   = 300
  replica_retry_limit          = 1
  tags = {
    Monitoring = "None"
  }

  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }

  secret {
    name  = "database-url"
    value = "postgresql+psycopg://gbpower:${random_password.db.result}@${azurerm_postgresql_flexible_server.main.fqdn}:5432/gbpower?sslmode=require"
  }

  secret {
    name  = "registry-password"
    value = azurerm_container_registry.main.admin_password
  }

  registry {
    server               = azurerm_container_registry.main.login_server
    username             = azurerm_container_registry.main.admin_username
    password_secret_name = "registry-password"
  }

  template {
    container {
      name    = "migrate"
      image   = local.api_image
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "app.migrate"]

      env {
        name        = "DATABASE_URL"
        secret_name = "database-url"
      }
    }
  }
}

resource "azurerm_container_app_job" "collect" {
  name                         = "gbpower-collect"
  location                     = azurerm_resource_group.main.location
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azapi_resource.jobs_env.id
  replica_timeout_in_seconds   = 900
  replica_retry_limit          = 0
  tags = {
    Monitoring = "None"
  }

  schedule_trigger_config {
    cron_expression          = "*/30 * * * *"
    parallelism              = 1
    replica_completion_count = 1
  }

  secret {
    name  = "database-url"
    value = "postgresql+psycopg://gbpower:${random_password.db.result}@${azurerm_postgresql_flexible_server.main.fqdn}:5432/gbpower?sslmode=require"
  }

  secret {
    name  = "registry-password"
    value = azurerm_container_registry.main.admin_password
  }

  secret {
    name  = "acs-connection-string"
    value = azurerm_communication_service.alerts.primary_connection_string
  }

  secret {
    name  = "alert-secret"
    value = random_password.alert_secret.result
  }

  registry {
    server               = azurerm_container_registry.main.login_server
    username             = azurerm_container_registry.main.admin_username
    password_secret_name = "registry-password"
  }

  template {
    container {
      name    = "collect"
      image   = local.api_image
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "app.collect"]
      args    = ["--source", "all", "--region", "all"]

      env {
        name        = "DATABASE_URL"
        secret_name = "database-url"
      }
      env {
        name  = "AGILE_PRODUCT_CODE"
        value = "auto"
      }
      env {
        name  = "COLLECT_REGIONS"
        value = "all"
      }
      env {
        name  = "EMAIL_BACKEND"
        value = "azure"
      }
      env {
        name        = "ACS_CONNECTION_STRING"
        secret_name = "acs-connection-string"
      }
      env {
        name  = "EMAIL_SENDER_ADDRESS"
        value = local.email_sender
      }
      env {
        name        = "ALERT_SECRET"
        secret_name = "alert-secret"
      }
      env {
        name  = "PUBLIC_SITE_URL"
        value = var.site_url
      }
      env {
        name  = "PUBLIC_API_URL"
        value = var.public_api_url
      }
    }
  }
}


resource "azurerm_storage_account" "web" {
  name                     = "gbpowerspc6e58670e"
  resource_group_name      = azurerm_resource_group.main.name
  location                 = azurerm_resource_group.main.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  account_kind             = "StorageV2"
  tags = {
    Monitoring = "None"
  }

  static_website {
    index_document     = "index.html"
    error_404_document = "index.html"
  }
}
