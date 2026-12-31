terraform {
  required_version = ">= 1.6.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.16"
    }
  }
}

provider "azurerm" {
  features {}
}

locals {
  studio_image = "${var.image_repository}:${var.release_image_tag}"
  common_tags = {
    application = "vitryc"
    environment = var.environment
    managed_by  = "opentofu"
  }
}

resource "azurerm_resource_group" "vitryc" {
  name     = "${var.name_prefix}-${var.environment}-rg"
  location = var.location
  tags     = local.common_tags
}

# Private PostgreSQL 17 Flexible Server with logical replication enabled for Electric Sync
resource "azurerm_postgresql_flexible_server" "vitryc" {
  name                          = "${var.name_prefix}-${var.environment}-pg17"
  resource_group_name           = azurerm_resource_group.vitryc.name
  location                      = azurerm_resource_group.vitryc.location
  version                       = "17"
  administrator_login           = var.db_username
  administrator_password        = var.db_password
  sku_name                      = var.db_sku_name
  storage_mb                    = var.db_storage_mb
  backup_retention_days         = var.environment == "production" ? 14 : 7
  public_network_access_enabled = false
  delegated_subnet_id           = var.postgres_subnet_id
  private_dns_zone_id           = var.postgres_private_dns_zone_id
  tags                          = local.common_tags
}

resource "azurerm_postgresql_flexible_server_configuration" "wal_level" {
  name      = "wal_level"
  server_id = azurerm_postgresql_flexible_server.vitryc.id
  value     = "logical"
}

resource "azurerm_postgresql_flexible_server_database" "vitryc" {
  name      = "vitryc"
  server_id = azurerm_postgresql_flexible_server.vitryc.id
  charset   = "UTF8"
  collation = "en_US.utf8"
}

resource "azurerm_container_app_environment" "vitryc" {
  name                           = "${var.name_prefix}-${var.environment}-env"
  location                       = azurerm_resource_group.vitryc.location
  resource_group_name            = azurerm_resource_group.vitryc.name
  infrastructure_subnet_id       = var.container_apps_subnet_id
  internal_load_balancer_enabled = var.internal_only
  tags                           = local.common_tags
}

resource "azurerm_container_app" "vitryc_studio" {
  name                         = "${var.name_prefix}-studio"
  container_app_environment_id = azurerm_container_app_environment.vitryc.id
  resource_group_name          = azurerm_resource_group.vitryc.name
  revision_mode                = "Single"
  tags                         = local.common_tags

  secret {
    name  = "vitryc-studio-dsn"
    value = "postgresql://${var.db_username}:${urlencode(var.db_password)}@${azurerm_postgresql_flexible_server.vitryc.fqdn}:5432/vitryc?sslmode=require"
  }

  secret {
    name  = "better-auth-secret"
    value = var.better_auth_secret
  }

  template {
    min_replicas = var.studio_min_instances
    max_replicas = var.studio_max_instances

    container {
      name   = "vitryc-studio"
      image  = local.studio_image
      cpu    = var.studio_cpu
      memory = var.studio_memory

      env {
        name  = "VITRYC_LOCAL_MODE"
        value = "0"
      }
      env {
        name  = "VITRYC_STUDIO_URL"
        value = "https://${var.custom_domain}"
      }
      env {
        name  = "BETTER_AUTH_URL"
        value = "https://${var.custom_domain}"
      }
      env {
        name        = "VITRYC_STUDIO_DSN"
        secret_name = "vitryc-studio-dsn"
      }
      env {
        name        = "BETTER_AUTH_SECRET"
        secret_name = "better-auth-secret"
      }
    }
  }

  ingress {
    external_enabled = !var.internal_only
    target_port      = 8129
    transport        = "http"

    traffic_weight {
      percentage      = 100
      latest_revision = true
    }
  }
}
