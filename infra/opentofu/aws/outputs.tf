output "ecs_cluster_name" {
  value       = aws_ecs_cluster.vitryc.name
  description = "ECS cluster hosting Vitryc Studio Gateway."
}

output "ecs_service_name" {
  value       = aws_ecs_service.vitryc_studio.name
  description = "ECS Fargate service name for Vitryc Studio."
}

output "postgres_endpoint" {
  value       = aws_db_instance.vitryc_postgres.address
  description = "Private RDS PostgreSQL 17 endpoint (publicly_accessible = false)."
}
