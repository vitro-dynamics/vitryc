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
  description = "Git branch built by Northflank."
}
