#!/usr/bin/env bash
# Tool floors from versions.env. doctor.sh sources this; run directly (task lab:floors) it prints
# the failures and exits non-zero. The flake's floors check runs it too.
if [ -z "${KIND_MIN:-}" ]; then
  cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
  . ./versions.env
fi

if ! declare -F fail >/dev/null; then
  fails=0
  fail() { echo "floors: FAIL $1: $2"; fails=$((fails + 1)); }
fi

# ge A B: A >= B for dotted numeric versions
ge() {
  local IFS=. i a b
  a=($1) b=($2)
  for i in 0 1 2; do
    if [ "${a[i]:-0}" -gt "${b[i]:-0}" ]; then return 0; fi
    if [ "${a[i]:-0}" -lt "${b[i]:-0}" ]; then return 1; fi
  done
  return 0
}
ver() { grep -Eo '[0-9]+\.[0-9]+(\.[0-9]+)?' | head -1; }
floor() { # name min "version command"
  local v
  if ! command -v "$1" >/dev/null 2>&1; then fail "$1" "not on PATH (need >= $2)"; return; fi
  v=$(eval "$3" 2>/dev/null | ver)
  if [ -z "$v" ]; then fail "$1" "cannot read version (need >= $2)"; return; fi
  ge "$v" "$2" || fail "$1" "$v is older than $2"
}

floor kind "$KIND_MIN" "kind version"
floor kubectl "$KUBECTL_MIN" "kubectl version --client"
floor tofu "$TOFU_MIN" "tofu version"
floor task "$TASK_MIN" "task --version"
floor git "$GIT_MIN" "git --version"
floor python3 "$PYTHON_MIN" "python3 --version"

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  if [ "$fails" -eq 0 ]; then echo "floors: ok"; else exit 1; fi
fi
