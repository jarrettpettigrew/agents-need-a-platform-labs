#!/usr/bin/env bash
# What a tenant sees of its own namespace: labels, quota, limits. No policy.
set -euo pipefail
cd "$(dirname "$0")/../.."
. ./versions.env
KC=.lab/tenant.kubeconfig
[ -f "$KC" ] || { echo "narrow-view: no $KC; the human runs: task lab:up" >&2; exit 1; }
k() { kubectl --kubeconfig "$KC" --request-timeout=5s "$@"; }

echo "# namespace $TENANT_NS: labels"
k get ns "$TENANT_NS" -o jsonpath='{.metadata.labels}'
echo
echo
echo "# resource quota"
k -n "$TENANT_NS" describe resourcequota
echo "# limit range"
k -n "$TENANT_NS" describe limitrange
