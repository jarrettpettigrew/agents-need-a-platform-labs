#!/usr/bin/env bash
# usage: mint-kubeconfig.sh <admin-kubeconfig> <namespace> <serviceaccount> <out>
# Writes a 720h token kubeconfig (mode 600). Never prints the token.
set -euo pipefail
admin=$1 ns=$2 sa=$3 out=$4
k() { kubectl --kubeconfig "$admin" "$@"; }
server=$(k config view --raw --minify -o jsonpath='{.clusters[0].cluster.server}')
ca=$(k config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')
token=$(k -n "$ns" create token "$sa" --duration=720h)
umask 077
mkdir -p "$(dirname "$out")"
cat > "$out" <<KUBECONFIG
apiVersion: v1
kind: Config
clusters:
  - name: agent-labs
    cluster:
      server: $server
      certificate-authority-data: $ca
users:
  - name: $sa
    user:
      token: $token
contexts:
  - name: $sa
    context:
      cluster: agent-labs
      user: $sa
      namespace: $ns
current-context: $sa
KUBECONFIG
chmod 600 "$out"
