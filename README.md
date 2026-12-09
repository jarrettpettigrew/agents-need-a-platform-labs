# Labs

These labs hand a CLI agent a real cluster, then teach it (in the metaphor of the agent being a contractor) to ask where the pipes run before it starts cutting.

You play the platform team; the agent plays a fast new team member with a tenant login. Each module adds one lever, and the hello app carries through all of them.

Claude helped me build this course, but these are hard lessons I (Jarrett) learned while building with tools such as Claude Code, Codex, Gemini CLI (now Antigravity CLI), and others.

## This course will equip you to

- Ensure your agent works in the present, not the past.
- Minimize the amount of context your agent carries into each turn.
- Set up boundaries (around what matters to you) for your agent to run free within.

## Quick start

1. Start a container runtime (see [INSTALL.md](INSTALL.md)), then `nix develop` (or `direnv allow`) for the tools. No Nix? INSTALL.md lists a plain install.
2. `task lab:up` (once, in your own terminal).
3. `task agent AGENT=<cli>`, where `<cli>` is `claude`, `codex`, or `agy`, from inside the shell so the agent inherits the tools. `codex` and `agy` should work, but they are untested here. If one doesn't, open an issue.
4. Follow [modules/00-setup](modules/00-setup/README.md), then [modules/01-pull](modules/01-pull/README.md), then [modules/02-scope](modules/02-scope/README.md).

**Never give the agent the container socket.** Or the admin kubeconfig.

## Layout

- `versions.env`: every pin.
- `lab/`: cluster and render scripts, `task lab:*`.
- `platform/`: your side. Manifests as templates.
- `tenant/`: the agent's side. OpenTofu for the hello app.
- `docs/`: hand-off notes from the platform team.
- `modules/NN-*/`: lab steps and `checks`.
- `verify/`: the verifier. See [verify/README.md](verify/README.md).

## Commands

- `task lab:up`, `task lab:down`, `task lab:doctor`, `task lab:floors`
- `task lab:verify:N`: check module N against the live cluster
- `task lab:selftest`: offline tests for the verifier and the renderer

The lessons live in the [curriculum](https://github.com/jarrettpettigrew/agents-need-a-platform).
