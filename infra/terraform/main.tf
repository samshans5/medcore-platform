data "aws_caller_identity" "current" {}

module "network" {
  source       = "./modules/network"
  project_name = var.project_name
  environment  = var.environment
  aws_region   = var.aws_region
  vpc_cidr     = var.vpc_cidr
}

module "eks" {
  source             = "./modules/eks"
  project_name       = var.project_name
  environment        = var.environment
  eks_version        = var.eks_version
  vpc_id             = module.network.vpc_id
  private_subnet_ids = module.network.private_subnet_ids
}

module "data" {
  source                  = "./modules/data"
  project_name            = var.project_name
  environment             = var.environment
  vpc_id                  = module.network.vpc_id
  isolated_subnet_ids     = module.network.isolated_subnet_ids
  eks_node_security_group = module.eks.node_security_group_id
  db_instance_class       = var.db_instance_class
  redis_node_type         = var.redis_node_type
}

module "iam_cicd_irsa" {
  source                = "./modules/iam_cicd_irsa"
  project_name          = var.project_name
  environment           = var.environment
  aws_region            = var.aws_region
  aws_account_id        = data.aws_caller_identity.current.account_id
  github_repo           = var.github_repo
  eks_cluster_name      = module.eks.cluster_name
  eks_cluster_arn       = module.eks.cluster_arn
  eks_oidc_provider_arn = module.eks.oidc_provider_arn
  eks_oidc_issuer_url   = module.eks.oidc_issuer_url
  invoices_bucket_arn   = module.data.invoices_bucket_arn
  kms_key_arn           = module.data.kms_key_arn
  app_secret_arn        = module.data.app_secret_arn
}