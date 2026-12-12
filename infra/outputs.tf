output "api_url" {
  value = "https://${azurerm_container_app.api.ingress[0].fqdn}"
}

output "site_url" {
  value = var.site_url
}

output "old_site_url" {
  value = local.site_origin
}

output "registry_login_server" {
  value = azurerm_container_registry.main.login_server
}

output "database_host" {
  value = azurerm_postgresql_flexible_server.main.fqdn
}

output "database_url" {
  value     = "postgresql+psycopg://gbpower:${random_password.db.result}@${azurerm_postgresql_flexible_server.main.fqdn}:5432/gbpower?sslmode=require"
  sensitive = true
}