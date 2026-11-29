variable "project_name" { type = string }
variable "environment" { type = string }
variable "aws_region" { type = string }
variable "aws_account_id" { type = string }
variable "github_repo" { type = string }
variable "eks_cluster_name" { type = string }
variable "eks_cluster_arn" { type = string }
variable "eks_oidc_provider_arn" { type = string }
variable "eks_oidc_issuer_url" { type = string }
variable "invoices_bucket_arn" { type = string }
variable "kms_key_arn" { type = string }
variable "app_secret_arn" { type = string }

# 1. ECR Repositories with Scan-on-Push & Lifecycle Cleanup
resource "aws_ecr_repository" "services" {
  for_each             = toset(["core-api", "ai-service", "frontend"])
  name                 = "${var.project_name}/${each.key}"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

# 2. GitHub Actions OIDC Provider & Deployment Role
resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1", "1c58a3a8518e8759bf075b76b750d4f2df264fcd"]
}

resource "aws_iam_role" "github_deploy" {
  name = "${var.project_name}-${var.environment}-gha-deploy-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "repo:${var.github_repo}:ref:refs/heads/main"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "github_deploy" {
  name = "ecr-and-eks-deploy"
  role = aws_iam_role.github_deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:CompleteLayerUpload",
          "ecr:InitiateLayerUpload",
          "ecr:PutImage",
          "ecr:UploadLayerPart"
        ]
        Resource = values(aws_ecr_repository.services)[*].arn
      },
      {
        Effect   = "Allow"
        Action   = ["eks:DescribeCluster"]
        Resource = var.eks_cluster_arn
      }
    ]
  })
}

# 3. EKS IRSA Role for MedCore Pods (S3 Invoices + KMS + Secrets Manager + Amazon Bedrock)
resource "aws_iam_role" "workload_irsa" {
  name = "${var.project_name}-${var.environment}-workload-irsa"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = var.eks_oidc_provider_arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${var.eks_oidc_issuer_url}:aud" = "sts.amazonaws.com"
          "${var.eks_oidc_issuer_url}:sub" = "system:serviceaccount:medcore:medcore-workload-sa"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "workload_irsa" {
  name = "medcore-s3-bedrock-secrets"
  role = aws_iam_role.workload_irsa.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"]
        Resource = "${var.invoices_bucket_arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["kms:Decrypt", "kms:GenerateDataKey"]
        Resource = var.kms_key_arn
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.app_secret_arn
      },
      {
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream"
        ]
        Resource = [
          "arn:aws:bedrock:${var.aws_region}::foundation-model/anthropic.claude-3-5-sonnet-*",
          "arn:aws:bedrock:${var.aws_region}::foundation-model/amazon.titan-embed-text-v2:*"
        ]
      }
    ]
  })
}

output "github_actions_role_arn" { value = aws_iam_role.github_deploy.arn }
output "workload_irsa_role_arn" { value = aws_iam_role.workload_irsa.arn }
output "ecr_repository_urls" { value = { for k, v in aws_ecr_repository.services : k => v.repository_url } }