variable "region" {
  description = "AWS region"
  type        = string
  default     = "eu-north-1"
}

variable "project" {
  type    = string
  default = "streaming-diploma"
}

variable "server_type" {
  description = "EC2 instance type for the server node (3 streaming servers)"
  type        = string
  default     = "c6i.xlarge"
}

variable "client_type" {
  description = "EC2 instance type for the load generator node"
  type        = string
  default     = "c6i.xlarge"
}

variable "allowed_ssh_cidr" {
  description = "CIDR allowed to reach SSH and metrics"
  type        = string
  default     = "0.0.0.0/0"
}

variable "budget_limit" {
  description = "Monthly cost budget in USD"
  type        = string
  default     = "20"
}

variable "budget_email" {
  description = "Email for budget alerts (empty = no notification)"
  type        = string
  default     = ""
}
