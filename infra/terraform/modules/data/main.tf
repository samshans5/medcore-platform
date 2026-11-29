variable "project_name" { type = string }
variable "environment" { type = string }
variable "vpc_id" { type = string }
variable "isolated_subnet_ids" { type = list(string) }
variable "eks_node_security_group" { type = string }
variable "db_instance_class" { type = string }
variable "redis_node_type" { type = string }

resource "aws_kms_key" "medcore" {
  description             = "MedCore PHI/PII encryption key"
  deletion_window_in_days = 14
  enable_key_rotation     = true
}

resource "random_password" "db" {
  length  = 28
  special = false
}

resource "random_password" "django_secret" {
  length  = 50
  special = false
}

resource "random_password" "webhook_secret" {
  length  = 40
  special = false
}

# Security Groups for RDS & Redis
resource "aws_security_group" "rds" {
  name   = "${var.project_name}-rds-sg"
  vpc_id = var.vpc_id
  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [var.eks_node_security_group]
  }
}

resource "aws_security_group" "redis" {
  name   = "${var.project_name}-redis-sg"
  vpc_id = var.vpc_id
  ingress {
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [var.eks_node_security_group]
  }
}

resource "aws_db_subnet_group" "this" {
  name       = "${var.project_name}-${var.environment}-db-subnets"
  subnet_ids = var.isolated_subnet_ids
}

resource "aws_db_instance" "postgres" {
  identifier                = "${var.project_name}-${var.environment}-pg16"
  engine                    = "postgres"
  engine_version            = "16.4"
  instance_class            = var.db_instance_class
  allocated_storage         = 50
  max_allocated_storage     = 200
  storage_encrypted         = true
  kms_key_id                = aws_kms_key.medcore.arn
  db_name                   = "medcore"
  username                  = "medcore_app"
  password                  = random_password.db.result
  db_subnet_group_name      = aws_db_subnet_group.this.name
  vpc_security_group_ids    = [aws_security_group.rds.id]
  multi_az                  = true
  backup_retention_period   = 7
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "${var.project_name}-${var.environment}-final"
}

resource "aws_elasticache_subnet_group" "this" {
  name       = "${var.project_name}-${var.environment}-redis-subnets"
  subnet_ids = var.isolated_subnet_ids
}

resource "aws_elasticache_replication_group" "redis" {
  replication_group_id       = "${var.project_name}-${var.environment}-redis"
  description                = "MedCore Celery broker and rate-limit cache"
  node_type                  = var.redis_node_type
  num_cache_clusters         = 2
  engine                     = "redis"
  engine_version             = "7.1"
  port                       = 6379
  subnet_group_name          = aws_elasticache_subnet_group.this.name
  security_group_ids         = [aws_security_group.redis.id]
  automatic_failover_enabled = true
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  kms_key_id                 = aws_kms_key.medcore.arn
}

# Hardened S3 Bucket for PDF Tax Invoices
resource "aws_s3_bucket" "invoices" {
  bucket = "${var.project_name}-${var.environment}-invoices-${random_password.webhook_secret.id != "" ? "ap-south-1" : "prod"}"
}

resource "aws_s3_bucket_public_access_block" "invoices" {
  bucket                  = aws_s3_bucket.invoices.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "invoices" {
  bucket = aws_s3_bucket.invoices.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "invoices" {
  bucket = aws_s3_bucket.invoices.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.medcore.arn
    }
  }
}

# Secrets Manager bundle synced into EKS via External Secrets Operator
resource "aws_secretsmanager_secret" "app" {
  name       = "${var.project_name}/${var.environment}/app-secrets"
  kms_key_id = aws_kms_key.medcore.arn
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id
  secret_string = jsonencode({
    DATABASE_URL           = "postgres://medcore_app:${random_password.db.result}@${aws_db_instance.postgres.endpoint}/medcore?sslmode=require"
    REDIS_URL              = "rediss://${aws_elasticache_replication_group.redis.primary_endpoint_address}:6379/0"
    DJANGO_SECRET_KEY      = random_password.django_secret.result
    PAYMENT_WEBHOOK_SECRET = random_password.webhook_secret.result
  })
}

output "rds_endpoint" { value = aws_db_instance.postgres.endpoint }
output "redis_primary_endpoint" { value = aws_elasticache_replication_group.redis.primary_endpoint_address }
output "invoices_bucket_name" { value = aws_s3_bucket.invoices.id }
output "invoices_bucket_arn" { value = aws_s3_bucket.invoices.arn }
output "kms_key_arn" { value = aws_kms_key.medcore.arn }
output "app_secret_arn" { value = aws_secretsmanager_secret.app.arn }