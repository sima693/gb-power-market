# Signed in with the Aston account that owns Azure for Students.
# That tenant does not allow students to register applications, so GitHub
# Actions cannot be given its own login. Apply this from a machine that is
# already signed in with `az login`.

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
}

provider "azapi" {
  subscription_id = var.subscription_id
}

resource "azurerm_resource_group" "main" {
  name     = "gb-power-rg"
  location = "spaincentral"
}

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "azurerm_postgresql_flexible_server" "main" {
  name                = "gbpower-spc-6e58670e"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  version                = "16"
  administrator_login    = "gbpower"
  administrator_password = random_password.db.result
  sku_name               = "B_Standard_B1ms"
  storage_mb             = 32768
  storage_tier           = "P4"
  auto_grow_enabled      = false
  zone                   = "1"

  backup_retention_days         = 7
  geo_redundant_backup_enabled  = false
  public_network_access_enabled = true

  tags = {
    Monitoring = "None"
  }
}

resource "azurerm_postgresql_flexible_server_database" "main" {
  name      = "gbpower"
  server_id = azurerm_postgresql_flexible_server.main.id
  charset   = "UTF8"
  collation = "en_US.utf8"
}

# Azure services are allowed by the firewall rule allow-azure-services
# (0.0.0.0 to 0.0.0.0) on this server. The Azure provider cannot read that
# rule back, so it is not managed here. It already exists on the server.

# Basic is the smallest registry. Admin login is used because this tenant
# cannot register an application for a token-based pull.
resource "azurerm_container_registry" "main" {
  name                = "gbpowerspc6e58670e"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "Basic"
  admin_enabled       = true
  tags = {
    Monitoring = "None"
  }
}
