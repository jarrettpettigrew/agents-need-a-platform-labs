# platform/

You are the platform team. This directory is your side of the lab.

- `templates/` holds the manifests as `string.Template` files.
- `task lab:up` renders them from a per-clone seed and applies them as cluster admin.
- The seed and the admin kubeconfig live in `${XDG_STATE_HOME:-~/.local/state}/agent-labs/`, outside this repo.
- Your agent gets only `.lab/tenant.kubeconfig`. It cannot list cluster policy.

Never hand the agent the admin kubeconfig or the container socket.

`task lab:up` prints one line only you can see: your team's cost-center. Lost it? Run `task lab:reveal` in your own terminal.
