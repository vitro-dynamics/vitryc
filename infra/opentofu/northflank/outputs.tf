output "deployment_summary" {
  description = "Policy-ready deployment summary for Vitryc deploy_guard verification."
  value = {
    project                = var.project_name
    region                 = var.region
    environment            = var.environment
    postgres_private       = !local.postgres_spec.deployment.external.externallyAccessible
    studio_instances       = var.studio_instances
    runner_instances       = var.runner_instances
    studio_local_mode      = local.studio_env.VITRYC_LOCAL_MODE
    runner_public_ports    = length([for p in local.rendered_runner.ports : p if p.public])
    git_branch             = var.git_branch
  }
}
