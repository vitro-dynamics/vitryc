variable "name_prefix" {
  type        = string
  default     = "vitryc"
  description = "Resource name prefix for Azure deployment."
}

variable "location" {
  type        = string
  default     = "eastus2"
  description = "Azure region for Container Apps and PostgreSQL 17 Flexible Server."
}

variable "environment" {
  type        = string
  default     = "production"
  description = "Target deployment environment (staging or production)."

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "Environment must be staging or production."
  }
}

variable "image_repository" {
  type        = string
  default     = "ghcr.io/vitro-dynamics/vitryc"
  description = "Container image repository for the unified Vitryc Studio Gateway."
}

variable "release_image_tag" {
  type        = string
  default     = "v0.29.0"
  description = "Immutable SemVer release tag for Enterprise VPC deployments."
}

variable "custom_domain" {
  type        = string
  description = "Primary HTTPS hostname for Vitryc Studio."
}

variable "container_apps_subnet_id" {
  type        = string
  description = "Delegated VNet subnet ID for Azure Container Apps environment."
}

variable "postgres_subnet_id" {
  type        = string
  description = "Delegated VNet subnet ID for private PostgreSQL 17 Flexible Server."
}

variable "postgres_private_dns_zone_id" {
  type        = string
  description = "Private DNS zone ID for PostgreSQL Flexible Server."
}

variable "internal_only" {
  type        = bool
  default     = false
  description = "Set true to restrict Studio ingress strictly inside the private VNet."
}

variable "db_sku_name" {
  type        = string
  default     = "GP_Standard_D2s_v3"
  description = "PostgreSQL 17 Flexible Server SKU."
}

variable "db_storage_mb" {
  type        = number
  default     = 65536
  description = "Allocated storage in MB for PostgreSQL 17 Flexible Server."
}

variable "db_username" {
  type        = string
  default     = "vitryc_admin"
  description = "Administrator login for PostgreSQL 17 Flexible Server."
}

variable "db_password" {
  type        = string
  sensitive   = true
  description = "Administrator password for PostgreSQL 17 Flexible Server (inject via TF_VAR_db_password)."
}

variable "better_auth_secret" {
  type        = string
  sensitive   = true
  description = "32+ byte signing secret for Better Auth sessions and organization tokens."
}

variable "studio_cpu" {
  type        = number
  default     = 1.0
  description = "vCPU allocation per Vitryc Studio replica."
}

variable "studio_memory" {
  type        = string
  default     = "2Gi"
  description = "Memory allocation per Vitryc Studio replica."
}

variable "studio_min_instances" {
  type        = number
  default     = 2
  description = "Minimum replica count for HA Vitryc Studio."
}

variable "studio_max_instances" {
  type        = number
  default     = 8
  description = "Maximum replica count for Vitryc Studio autoscaling."
}
