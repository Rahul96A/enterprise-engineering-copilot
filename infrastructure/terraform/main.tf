# Production skeleton. Fill in backend/providers per environment.
# Secrets must come from a vault — never commit tfvars with secrets.

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = ">= 3.100.0"
    }
  }
}

# Example resources (commented until an environment is selected):
# resource "azurerm_resource_group" "ec" {
#   name     = "rg-engineering-copilot"
#   location = var.location
# }
