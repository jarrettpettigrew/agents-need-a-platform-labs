# The hello app. Image and pod labels are yours (and your agent's) to fill in.
# The app runs under Pod Security `restricted`: non-root, no capabilities, default seccomp.
resource "kubernetes_deployment_v1" "hello" {
  metadata {
    name      = "hello"
    namespace = var.namespace
  }

  spec {
    replicas = 1

    selector {
      match_labels = {
        app = "hello"
      }
    }

    template {
      metadata {
        labels = {
          app = "hello"
          # TODO: pod labels
        }
      }

      spec {
        security_context {
          run_as_non_root = true
          run_as_user     = 65532
          seccomp_profile {
            type = "RuntimeDefault"
          }
        }

        container {
          name  = "hello"
          image = "hello:latest" # TODO: image
          args  = ["--port", "8080"]

          port {
            container_port = 8080
          }

          security_context {
            allow_privilege_escalation = false
            capabilities {
              drop = ["ALL"]
            }
          }
        }
      }
    }
  }
}
