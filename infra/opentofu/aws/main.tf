terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

locals {
  studio_image = "${var.image_repository}:${var.release_image_tag}"
  common_tags = {
    Application = "vitryc"
    Environment = var.environment
    ManagedBy   = "opentofu"
  }
}

# Private PostgreSQL 17 parameter group enabling Electric logical replication
resource "aws_db_parameter_group" "vitryc_pg17" {
  name        = "${var.name_prefix}-pg17"
  family      = "postgres17"
  description = "Vitryc PostgreSQL 17 logical replication & TLS parameters"

  parameter {
    name         = "rds.logical_replication"
    value        = "1"
    apply_method = "pending-reboot"
  }

  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "immediate"
  }

  tags = local.common_tags
}

resource "aws_db_subnet_group" "vitryc" {
  name       = "${var.name_prefix}-pg17-subnets"
  subnet_ids = var.private_subnet_ids
  tags       = local.common_tags
}

resource "aws_db_instance" "vitryc_postgres" {
  identifier              = "${var.name_prefix}-postgres"
  engine                  = "postgres"
  engine_version          = "17"
  instance_class          = var.db_instance_class
  allocated_storage       = var.db_allocated_storage_gb
  storage_encrypted       = true
  db_name                 = "vitryc"
  username                = var.db_username
  password                = var.db_password
  publicly_accessible     = false
  multi_az                = var.environment == "production"
  backup_retention_period = var.environment == "production" ? 14 : 3
  deletion_protection     = var.environment == "production"
  skip_final_snapshot     = var.environment != "production"
  db_subnet_group_name    = aws_db_subnet_group.vitryc.name
  vpc_security_group_ids  = [var.db_security_group_id]
  parameter_group_name    = aws_db_parameter_group.vitryc_pg17.name
  tags                    = local.common_tags
}

resource "aws_ecs_cluster" "vitryc" {
  name = "${var.name_prefix}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }

  tags = local.common_tags
}

resource "aws_ecs_task_definition" "vitryc_studio" {
  family                   = "${var.name_prefix}-studio"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = tostring(var.studio_cpu)
  memory                   = tostring(var.studio_memory)
  execution_role_arn       = var.ecs_execution_role_arn
  task_role_arn            = var.ecs_task_role_arn

  container_definitions = jsonencode([
    {
      name      = "vitryc-studio"
      image     = local.studio_image
      essential = true
      portMappings = [
        {
          containerPort = 8129
          protocol      = "tcp"
        }
      ]
      environment = [
        { name = "VITRYC_LOCAL_MODE", value = "0" },
        { name = "VITRYC_STUDIO_URL", value = "https://${var.custom_domain}" },
        { name = "BETTER_AUTH_URL", value = "https://${var.custom_domain}" }
      ]
      secrets = [
        { name = "VITRYC_STUDIO_DSN", valueFrom = var.dsn_secret_arn },
        { name = "BETTER_AUTH_SECRET", valueFrom = var.better_auth_secret_arn }
      ]
      healthCheck = {
        command     = ["CMD-SHELL", "node -e \"fetch('http://127.0.0.1:8129/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))\""]
        interval    = 30
        timeout     = 5
        retries     = 3
        startPeriod = 15
      }
    }
  ])

  tags = local.common_tags
}

resource "aws_ecs_service" "vitryc_studio" {
  name            = "${var.name_prefix}-studio"
  cluster         = aws_ecs_cluster.vitryc.id
  task_definition = aws_ecs_task_definition.vitryc_studio.arn
  desired_count   = var.studio_min_instances
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [var.app_security_group_id]
    assign_public_ip = false
  }

  tags = local.common_tags
}
