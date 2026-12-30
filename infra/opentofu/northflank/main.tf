# OpenTofu-preferred (Terraform-compatible) Northflank stack for Vitryc.
#
# Reads the canonical Northflank JSON manifests in infra/northflank/, enforces
# deployment invariants (VITRYC_LOCAL_MODE=0, private Postgres, private runner,
# bounded replicas), and emits a deterministic plan that Vitryc's own
# `examples.domains.deploy_guard` verifies before `tofu apply`.

locals {
  manifest_dir = "${path.module}/../../northflank"

  project_spec  = jsondecode(file("${local.manifest_dir}/project.json"))
  studio_spec   = jsondecode(file("${local.manifest_dir}/vitryc-studio.json"))
  runner_spec   = jsondecode(file("${local.manifest_dir}/vitryc-runner.json"))
  postgres_spec = jsondecode(file("${local.manifest_dir}/vitryc-postgres.json"))

  studio_env = merge(
    local.studio_spec.runtimeEnvironment,
    {
      VITRYC_LOCAL_MODE       = "0"
      VITRYC_HIDE_OWNER_TOKEN = "1"
      VITRYC_STUDIO_BIND      = "0.0.0.0"
      VITRYC_ENVIRONMENT      = var.environment
    }
  )

  # Rendered specs consumed by OpenTofu state + Vitryc's deploy_guard policy check
  rendered_studio = merge(local.studio_spec, {
    deployment         = merge(local.studio_spec.deployment, { instances = var.studio_instances })
    runtimeEnvironment = local.studio_env
    vcsData            = merge(local.studio_spec.vcsData, { projectBranch = var.git_branch })
  })

  rendered_runner = merge(local.runner_spec, {
    deployment = merge(local.runner_spec.deployment, { instances = var.runner_instances })
    vcsData    = merge(local.runner_spec.vcsData, { projectBranch = var.git_branch })
  })
}

resource "terraform_data" "northflank_project" {
  input = {
    resource_kind = "northflank_project"
    name          = var.project_name
    region        = var.region
    environment   = var.environment
    spec          = local.project_spec
  }
}

resource "terraform_data" "northflank_postgres" {
  input = {
    resource_kind         = "northflank_postgres_addon"
    project               = terraform_data.northflank_project.output.name
    name                  = local.postgres_spec.name
    version               = local.postgres_spec.version
    externally_accessible = local.postgres_spec.spec.externalAccessEnabled
    tls_enabled           = local.postgres_spec.spec.tlsEnabled
    storage_mb            = local.postgres_spec.billing.storage
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "terraform_data" "northflank_studio" {
  input = {
    resource_kind       = "northflank_service"
    project             = terraform_data.northflank_project.output.name
    name                = local.rendered_studio.name
    instances           = var.studio_instances
    local_mode          = local.studio_env.VITRYC_LOCAL_MODE
    hide_owner_token    = local.studio_env.VITRYC_HIDE_OWNER_TOKEN
    public_ports        = length([for p in local.rendered_studio.ports : p if p.public])
    git_branch          = var.git_branch
    release_image       = var.release_image_tag != "" ? "ghcr.io/vitro-dynamics/vitryc-studio:${var.release_image_tag}" : ""
    autoscaling_enabled = var.enable_autoscaling
    min_instances       = var.studio_min_instances
    max_instances       = var.studio_max_instances
    target_cpu_pct      = var.target_cpu_utilization
    target_memory_pct   = var.target_memory_utilization
    cloudflare_waf      = var.enable_cloudflare_waf
    custom_domain       = var.custom_domain
  }
}

resource "terraform_data" "northflank_runner" {
  input = {
    resource_kind = "northflank_service"
    project       = terraform_data.northflank_project.output.name
    name          = local.rendered_runner.name
    instances     = var.runner_instances
    public_ports  = length([for p in local.rendered_runner.ports : p if p.public])
    git_branch    = var.git_branch
  }
}
