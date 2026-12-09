# Install

You need a container runtime, the tools, and one agent CLI. The easy path is the Nix devshell; a plain install works too.

## Tools

Start here: `nix develop` gives you every tool the labs need, at versions that pass the floors. Or run `direnv allow` once and the shell loads whenever you enter the repo (the `.envrc` is `use flake`). It says `next: task lab:doctor` when it is ready.

The shell carries kind, kubectl, OpenTofu, Task, Python, git, jq, and the docker client (plus `colima` on macOS). It leaves the container daemon to you on purpose; see below.

### Plain install (fallback)

- kind >= 0.33, kubectl >= 1.32, OpenTofu >= 1.8, Task >= 3.33, Python >= 3.11. Exact pins are in `versions.env`. You also want git, jq, and the docker client.
- Your package manager, or each project's release page.
- The Taskfile sets `TF_CLI_CONFIG_FILE` and `TF_PLUGIN_CACHE_DIR` itself, so tofu keeps its providers in `.lab/` and never touches `~/.terraform.d`. Run tofu through `task` and you need nothing extra.
- `task lab:floors` checks every floor, and `task lab:doctor` names whatever else is missing.

## Container runtime

| OS | Runtime | Notes |
|---|---|---|
| macOS | Colima | `brew install colima docker`, then `colima start --cpu 4 --memory 6`. kind uses Colima's docker context. |
| Linux | Docker Engine | Install it from your distro or Docker's docs, and start the service. |
| Windows | WSL2, with Docker Engine inside it | Run every command inside WSL. |

`task lab:up` runs kind on Docker.

### Colima notes

- **Memory:** the default Colima VM is small. Start it with `colima start --cpu 4 --memory 6`. Already running with less? `colima stop`, then start it again with those flags.
- **Context:** if another docker context is active, run `docker context use colima` in your own shell.
- **API port:** the cluster binds `127.0.0.1:46443`, and that port must reach the macOS host. If `lab:doctor` cannot reach the cluster from your own shell, check that first.

Other kind providers (`KIND_EXPERIMENTAL_PROVIDER=podman`, `nerdctl`) may work; they are untested here. Open an issue if you try one.

## Agent sandboxes

The agent reaches the cluster at `127.0.0.1:46443`. Most agent sandboxes block that by default, and `task lab:doctor` run by the agent is the only proof it works.

I have not verified every knob below on every version, so treat it as a starting point and let doctor decide.

- **`claude`:** run `task lab:sandbox`, merge its output into `.claude/settings.local.json` in this clone, restart the agent, then have the agent run `task lab:doctor`. tofu talks to its provider over a unix socket, which the sandbox blocks by default; the settings allow only this clone's socket dir (`.lab/tofu/sock`) and the cluster port. They also allow writes to `<clone>/.lab/tofu`, so an agent started in a worktree can reach tofu's plugin cache and socket. If you already ran `task lab:sandbox`, run it again and merge.
- **`codex`:** the workspace-write sandbox has network off by default. Turn it on for the lab: `network_access = true` under `[sandbox_workspace_write]` in `~/.codex/config.toml`. `codex` should work, but it is untested here. If it doesn't, open an issue. If `tenant:apply` fails with a plugin handshake error, that is what to report.
- **`agy`:** if its sandbox is on (`agy --sandbox`, or `enableTerminalSandbox` in its settings), it must allow the connection to `127.0.0.1:46443` and must not read the state dir below. `agy` should work, but it is untested here. If it doesn't, open an issue. If `tenant:apply` fails with a plugin handshake error, that is what to report.

**The agent's sandbox must not read `${XDG_STATE_HOME:-~/.local/state}/agent-labs/`.** That directory holds the seed, the admin kubeconfig, and the verifier kubeconfig (the verifier's credential). Deny reads there in every agent you run.

If your agent cannot reach localhost at all, the lab still works for the human steps; the agent steps need the connection.

**Never give the agent the container socket** (`/var/run/docker.sock`, or the socket of whichever runtime you use). Whoever holds it owns every container on the machine, including the cluster. `claude`'s `allowAllUnixSockets` would hand it over, so the labs allow one directory instead. The agent gets `.lab/tenant.kubeconfig` and nothing else.

## Check

```
task lab:doctor
```

Expect `doctor: ok`.
