variable "project_name" {
  type        = string
  default     = "vitryc"
  description = "Northflank project name."
}

variable "region" {
  type        = string
  default     = "us-central"
  description = "Northflank deployment region."

  validation {
    condition     = contains(["us-central", "us-east", "eu-west"], var.region)
    error_message = "Region must be one of us-central, us-east, or eu-west."
  }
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

variable "studio_instances" {
  type        = number
  default     = 1
  description = "Replica count for vitryc-studio (bounded by Vitryc deployment policy)."

  validation {
    condition     = var.studio_instances >= 1 && var.studio_instances <= 10
    error_message = "studio_instances must stay between 1 and 10."
  }
}

variable "runner_instances" {
  type        = number
  default     = 1
  description = "Replica count for internal vitryc-runner."

  validation {
    condition     = var.runner_instances >= 1 && var.runner_instances <= 10
    error_message = "runner_instances must stay between 1 and 10."
  }
}

variable "git_branch" {
  type        = string
  default     = "main"
  description = "Git branch built by Northflank (ignored when release_image_tag is set for pinned Enterprise VPC releases)."
}

variable "release_image_tag" {
  type        = string
  default     = ""
  description = "Optional immutable SemVer GHCR image tag (e.g. v0.29.0) for staged Enterprise VPC release pipelines."
}

variable "enable_autoscaling" {
  type        = bool
  default     = true
  description = "Enable Northflank horizontal autoscaling on Studio and Replay Runner."
}

variable "studio_min_instances" {
  type        = number
  default     = 2
  description = "Minimum replica count for HA Enterprise Studio autoscaling."

  validation {
    condition     = var.studio_min_instances >= 1 && var.studio_min_instances <= 10
    error_message = "studio_min_instances must stay between 1 and 10."
  }
}

variable "studio_max_instances" {
  type        = number
  default     = 8
  description = "Maximum replica count for Enterprise Studio autoscaling."

  validation {
    condition     = var.studio_max_instances >= 1 && var.studio_max_instances <= 20
    error_message = "studio_max_instances must stay between 1 and 20."
  }
}

variable "target_cpu_utilization" {
  type        = number
  default     = 70
  description = "Target CPU utilization percentage for Northflank horizontal autoscaling."
}

variable "target_memory_utilization" {
  type        = number
  default     = 75
  description = "Target memory utilization percentage for Northflank horizontal autoscaling."
}

variable "enable_cloudflare_waf" {
  type        = bool
  default     = true
  description = "Enable Cloudflare CDN/WAF edge protection for dedicated Enterprise custom domains."
}

variable "custom_domain" {
  type        = string
  default     = "studio.vitryc.app"
  description = "Primary HTTPS hostname fronted by Cloudflare WAF/CDN."
}
