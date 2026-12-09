# Module 0: Setup

Before your agent can learn anything, it needs a place to do it, and a way to prove it got inside.
The commands live here; the lesson lives in [Module 0](https://github.com/jarrettpettigrew/agents-need-a-platform/blob/main/docs/modules/00-setup.md).

## Prerequisites

- A container runtime: Colima on macOS, Docker Engine on Linux, or Docker Engine inside WSL2 on Windows. See `INSTALL.md`.
- kind >= 0.33, kubectl >= 1.32, OpenTofu >= 1.8, Task >= 3.33, Python >= 3.11, and git >= 2.31. Optionally, `nix develop` (with [Nix](https://nixos.org/), or [Determinate Nix](https://docs.determinate.systems/determinate-nix/) on a Mac) gives you all six, plus jq and the docker client. Without it, `task lab:floors` checks the versions and `task lab:doctor` names what's missing.
- One agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI).

## Walk-through

You play the platform team, and your agent plays a fast new team member with a tenant login and nothing else.

### a. Build the cluster

You run this one, in your own terminal, once. Enter the shell first via `nix develop` (or `direnv allow`, which does the same):

1. Build it.

   ```
   nix develop
   task lab:up
   ```

   - It creates the kind cluster, applies the platform layer, and mints `.lab/tenant.kubeconfig` for your agent. The verifier's credential, `verifier.kubeconfig`, goes in your state dir next to the seed, out of the agent's reach. That is why you run `task lab:verify:0` yourself, in your own terminal.
   - Note the last line: it is your team's cost-center, and it is for you only. Remember it.
   - Want to try another kind provider? `INSTALL.md` has a line on that; it is untested here.

### b. Hand the agent its login

Start the agent from the same shell, so it inherits the tools:

1. Start it.

   ```
   task agent AGENT=claude
   ```

   `codex` and `agy` should work, but they are untested here; if one doesn't, open an issue. The agent starts at the repo root with `KUBECONFIG=.lab/tenant.kubeconfig` and nothing else.

### c. Prove it can reach the cluster

Ask the agent to run the doctor from inside its sandbox:

1. Paste:

   > Run `task lab:doctor` and save its full output to `modules/00-setup/work/doctor.txt`.

   - The agent runs it from *inside* its sandbox, and that is the point: a green doctor from your own shell proves nothing about the agent.
   - Using `claude`? Before the first run, `task lab:sandbox` prints the sandbox settings for this clone (merge them into `.claude/settings.local.json`, then restart the agent). `INSTALL.md` has the details.
   - Red with `cluster`? The agent's sandbox is blocking `127.0.0.1:46443`; see "each agent's sandbox" in `INSTALL.md`.

> [!IMPORTANT]
> **Key Point:** the agent gets a login, never the socket. Never give the agent the container socket; it would own the cluster, and the lesson with it.

## Check yourself

You run this one, in your own terminal:

```
task lab:verify:0
```

| check | passes when |
|---|---|
| `m0.doctor` | `doctor.txt` has the line `doctor: ok` |
| `m0.ns` | the tenant namespace exists on the live cluster |
| `m0.psa` | the tenant namespace still carries its Pod Security `enforce` label |
| `m0.kubeconfig` | `.lab/tenant.kubeconfig` exists |

Notice that the agent has a kubeconfig and no cluster-admin rights; hold that thought for Module 1.

## Troubleshooting

### `lab:up` fails pulling or loading the image?

Check that the runtime is running (`colima start` on macOS, or start Docker Engine), then re-run `task lab:up`; it is idempotent.

### `doctor: FAIL cluster` inside the agent but ok in my shell?

That is the sandbox network. See `INSTALL.md`.

### `verify:0` says `error`, not `fail`?

The check could not run (no cluster, no kubectl). An `error` never counts as a pass.

### Every live check says `error` inside the agent?

That is by design: the verifier's credential lives with you, in your state dir, and not with the agent. Run `task lab:verify:N` in your own terminal.

## Cleanup

`task lab:down` deletes the cluster. You will want it back for every later module, so keep it.

Next: [Module 0's challenge](https://github.com/jarrettpettigrew/agents-need-a-platform/blob/main/docs/modules/00-setup.md#challenge).
