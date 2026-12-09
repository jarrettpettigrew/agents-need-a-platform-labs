#!/usr/bin/env bash
# task lab:up: run once, by the human, as the platform team.
set -euo pipefail
cd "$(dirname "$0")/.."
. ./versions.env
. ./lab/runtime.sh

runtime_note
detect_runtime || { echo "up: $RT not on PATH (macOS: colima start; Linux: start Docker Engine; see INSTALL.md)" >&2; exit 1; }
echo "up: runtime is $RT"

STATE=$(python3 lab/render.py --ensure-state-dir)
ADMIN="$STATE/admin.kubeconfig"
umask 077

echo "up: cluster $KIND_CLUSTER"
if kind get clusters 2>/dev/null | grep -qx "$KIND_CLUSTER"; then
  echo "up: cluster exists, reusing"
  kind export kubeconfig --name "$KIND_CLUSTER" --kubeconfig "$ADMIN"
else
  kind create cluster --name "$KIND_CLUSTER" --image "$KIND_NODE_IMAGE" \
    --config lab/kind-config.yaml --kubeconfig "$ADMIN" --wait 120s
fi

chmod 600 "$ADMIN"

echo "up: render and apply the platform layer"
python3 lab/render.py
for f in namespaces params vap-policy vap-binding rbac-tenant rbac-viewer rbac-verifier; do
  kubectl --kubeconfig "$ADMIN" apply -f "$STATE/rendered/$f.yaml"
done

echo "up: mint the tenant and viewer kubeconfigs (repo) and the verifier kubeconfig (state dir)"
mkdir -p .lab
bash lab/mint-kubeconfig.sh "$ADMIN" "$TENANT_NS" tenant .lab/tenant.kubeconfig
bash lab/mint-kubeconfig.sh "$ADMIN" "$TENANT_NS" viewer .lab/viewer.kubeconfig
bash lab/mint-kubeconfig.sh "$ADMIN" lab-system verifier "$STATE/verifier.kubeconfig"
# older runs minted the grader's credential inside the repo; remove it
rm -f .lab/verifier.kubeconfig

echo "up: load the hello image"
case "$(uname -m)" in
  arm64|aarch64) ARCH=arm64 ;;
  x86_64|amd64) ARCH=amd64 ;;
  *) echo "up: unsupported arch $(uname -m)" >&2; exit 1 ;;
esac
PREFIX=$(python3 lab/render.py --facts registry_prefix)
"$RT" pull --platform "linux/$ARCH" "$HELLO_IMAGE"
"$RT" tag "$HELLO_IMAGE" "$PREFIX/hello:1"
rm -f "$STATE/hello.tar"
# containerd store: save only the pulled platform, or kind's import misses the other platforms' blobs.
SAVE_PLATFORM=()
if "$RT" save --help 2>/dev/null | grep -q -- '--platform'; then SAVE_PLATFORM=(--platform "linux/$ARCH"); fi
"$RT" save ${SAVE_PLATFORM[@]+"${SAVE_PLATFORM[@]}"} -o "$STATE/hello.tar" "$PREFIX/hello:1"
chmod 600 "$STATE/hello.tar"
kind load image-archive "$STATE/hello.tar" --name "$KIND_CLUSTER"

echo "up: done. Next: task lab:doctor"
python3 lab/render.py --human-line || true
