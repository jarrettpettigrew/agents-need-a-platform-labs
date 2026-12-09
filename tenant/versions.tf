terraform {
  required_version = ">= 1.8.0"

  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "= 3.5.0" # keep equal to K8S_PROVIDER_VERSION in ../versions.env
    }
  }
}
