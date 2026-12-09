#!/usr/bin/env bash
# task lab:doctor: meant to run from inside the agent. Prints "doctor: ok" or named failures.
# Checks the runtime binary only (no socket), the tool floors, the tenant and viewer kubeconfigs, and that no other credential sits in .lab/.
cd "$(dirname "$0")/.." || exit 1
. ./versions.env
. ./lab/runtime.sh

fails=0
fail() { echo "doctor: FAIL $1: $2"; fails=$((fails + 1)); }

. ./lab/floors.sh

runtime_note
if detect_runtime; then
  echo "doctor: runtime $RT"
elif [ "$RT" = docker ]; then
  fail runtime "docker not on PATH (macOS: colima start; Linux: start Docker Engine; see INSTALL.md)"
else
  fail runtime "$RT not on PATH (unset KIND_EXPERIMENTAL_PROVIDER to use docker; see INSTALL.md)"
fi

MAIN=$(python3 lab/render.py --main-root)
[ "$MAIN" = "$(pwd -P)" ] || echo "doctor: worktree of $MAIN"
KC="$MAIN/.lab/tenant.kubeconfig"
if [ ! -f "$KC" ]; then
  fail kubeconfig "$KC missing; the human runs: task lab:up"
elif ! command -v kubectl >/dev/null 2>&1; then
  :
elif ! kubectl --kubeconfig "$KC" --request-timeout=5s get ns "$TENANT_NS" >/dev/null 2>&1; then
  fail cluster "cannot get namespace $TENANT_NS at 127.0.0.1:$KIND_API_PORT within 5s (cluster down, or this agent's sandbox blocks the connection; see INSTALL.md)"
fi

# tofu's plugin socket must fit in a unix socket path; the rule lives in lab/sandbox.py
if [ -n "${PLUGIN_UNIX_SOCKET_DIR:-}" ]; then
  if ! out=$(python3 lab/sandbox.py --check-socket); then
    echo "$out"
    fails=$((fails + 1))
  fi
fi

# the viewer credential is read-only: it must not be able to create deployments
VKC="$MAIN/.lab/viewer.kubeconfig"
if [ ! -f "$VKC" ]; then
  fail viewer "$VKC missing; the human re-runs: task lab:up"
elif command -v kubectl >/dev/null 2>&1; then
  v=$(kubectl --kubeconfig "$VKC" --request-timeout=5s auth can-i create deployments -n "$TENANT_NS" 2>/dev/null || true)
  [ "$v" = no ] || fail viewer "the viewer kubeconfig can create deployments or cannot reach the cluster (got '$v'); the human re-runs: task lab:up"
fi

# the agent can read .lab/; only the tenant and viewer kubeconfigs belong there
for p in "$MAIN"/.lab/*.kubeconfig "$MAIN"/.lab/admin* "$MAIN"/.lab/.*.kubeconfig; do
  [ -e "$p" ] || continue
  [ "$p" = "$KC" ] && continue
  [ "$p" = "$VKC" ] && continue
  echo "doctor: FAIL credential: $p is readable from the repo; the human re-runs task lab:up (it keeps only the tenant and viewer kubeconfigs in .lab/)"
  fails=$((fails + 1))
done

if [ "$fails" -eq 0 ]; then
  echo "doctor: ok"
else
  echo "doctor: $fails failure(s)"
  exit 1
fi
