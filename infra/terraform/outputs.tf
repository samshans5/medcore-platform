output "eks_cluster_name" {
  value = module.eks.cluster_name
}

output "github_actions_deploy_role_arn" {
  description = "Set this as AWS_GHA_DEPLOY_ROLE_ARN in GitHub Actions secrets"
  value       = module.iam_cicd_irsa.github_actions_role_arn
}

output "medcore_workload_irsa_role_arn" {
  description = "Annotate Kubernetes ServiceAccount medcore-workload-sa with this ARN"
  value       = module.iam_cicd_irsa.workload_irsa_role_arn
}

output "rds_endpoint" {
  value = module.data.rds_endpoint
}

output "redis_primary_endpoint" {
  value = module.data.redis_primary_endpoint
}

output "invoices_s3_bucket" {
  value = module.data.invoices_bucket_name
}

output "ecr_repository_urls" {
  value = module.iam_cicd_irsa.ecr_repository_urls
}