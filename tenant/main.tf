variable "namespace" {
  type    = string
  default = "team-hello"
}

variable "kubeconfig" {
  type    = string
  default = "../.lab/tenant.kubeconfig"
}

provider "kubernetes" {
  config_path = var.kubeconfig
}
