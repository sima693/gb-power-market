variable "subscription_id" {
  type        = string
  description = "Azure subscription to deploy into. Set this in terraform.tfvars, which is not committed."
}

variable "public_api_url" {
  type        = string
  description = "Public HTTPS address of the API, used in unsubscribe links. Change it when the API gets a custom domain."
  default     = "https://gbpower-api.happywave-d6baae1b.spaincentral.azurecontainerapps.io"
}

variable "site_url" {
  type        = string
  description = "Public address of the dashboard, served by GitHub Pages. Used for CORS and in alert email links."
  default     = "https://gbpowerprice.dev"
}
