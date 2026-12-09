#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
. ./versions.env
. ./lab/runtime.sh
kind delete cluster --name "$KIND_CLUSTER"
