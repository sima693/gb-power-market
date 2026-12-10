# Price-alert email through Azure Communication Services.
# An Azure-managed domain needs no DNS records: it sends from
# DoNotReply@<random>.azurecomm.net. Provisioning the domain is free; sending
# is billed per email. Azure-managed domains have low sending limits, which is
# fine for one alert per subscriber per day.

resource "azurerm_email_communication_service" "alerts" {
  name                = "gbpower-email"
  resource_group_name = azurerm_resource_group.main.name
  data_location       = "UK"
  tags = {
    Monitoring = "None"
  }
}

resource "azurerm_email_communication_service_domain" "alerts" {
  name              = "AzureManagedDomain"
  email_service_id  = azurerm_email_communication_service.alerts.id
  domain_management = "AzureManaged"
}

resource "azurerm_communication_service" "alerts" {
  name                = "gbpower-comms"
  resource_group_name = azurerm_resource_group.main.name
  data_location       = "UK"
  tags = {
    Monitoring = "None"
  }
}

resource "azurerm_communication_service_email_domain_association" "alerts" {
  communication_service_id = azurerm_communication_service.alerts.id
  email_service_domain_id  = azurerm_email_communication_service_domain.alerts.id
}

# Signs unsubscribe links. Rotating it invalidates links in emails already sent.
resource "random_password" "alert_secret" {
  length  = 48
  special = false
}

locals {
  email_sender = "DoNotReply@${azurerm_email_communication_service_domain.alerts.from_sender_domain}"
}
