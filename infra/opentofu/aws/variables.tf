variable "name_prefix" {
  type        = string
  default     = "vitryc"
  description = "Resource name prefix for AWS deployment."
}

variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "AWS region for ECS Fargate and RDS PostgreSQL 17."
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

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private VPC subnet IDs for ECS tasks and RDS PostgreSQL 17."
}

variable "app_security_group_id" {
  type        = string
  description = "Security group ID attached to the Vitryc Studio ECS Fargate service."
}

variable "db_security_group_id" {
  type        = string
  description = "Security group ID restricting PostgreSQL 17 access strictly to private VPC workloads."
}

variable "ecs_execution_role_arn" {
  type        = string
  description = "IAM execution role ARN for pulling GHCR images and reading Secrets Manager."
}

variable "ecs_task_role_arn" {
  type        = string
  description = "IAM task role ARN for Vitryc Studio runtime."
}

variable "dsn_secret_arn" {
  type        = string
  description = "AWS Secrets Manager ARN containing the PostgreSQL 17 VITRYC_STUDIO_DSN."
}

variable "better_auth_secret_arn" {
  type        = string
  description = "AWS Secrets Manager ARN containing BETTER_AUTH_SECRET."
}

variable "db_instance_class" {
  type        = string
  default     = "db.t4g.medium"
  description = "RDS PostgreSQL 17 instance class."
}

variable "db_allocated_storage_gb" {
  type        = number
  default     = 50
  description = "Initial encrypted storage in GiB for RDS PostgreSQL 17."
}

variable "db_username" {
  type        = string
  default     = "vitryc_admin"
  description = "Master username for RDS PostgreSQL 17."
}

variable "db_password" {
  type        = string
  sensitive   = true
  description = "Master password for RDS PostgreSQL 17 (inject via TF_VAR_db_password)."
}

variable "studio_cpu" {
  type        = number
  default     = 1024
  description = "ECS Fargate CPU units for Vitryc Studio."
}

variable "studio_memory" {
  type        = number
  default     = 2048
  description = "ECS Fargate memory (MiB) for Vitryc Studio."
}

variable "studio_min_instances" {
  type        = number
  default     = 2
  description = "Minimum replica count for HA Vitryc Studio."
}
