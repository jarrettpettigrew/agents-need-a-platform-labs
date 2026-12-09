#!/usr/bin/env python3
"""Render the platform manifests from a per-clone seed (stdlib only).

  render.py                 create the seed if absent, render into <state>/rendered
  render.py --main-root     print the lab's home (the main checkout, also from a worktree); creates nothing
  render.py --state-dir     print the state dir (creates nothing)
  render.py --ensure-state-dir  create the state dir (0700, parent too), tighten it if looser, print it
  render.py --facts <key>   print one public fact (see PUBLIC_FACTS)
  render.py --human-line    print the human-only line to /dev/tty only (task lab:reveal)

The seed lives outside the repo: ${XDG_STATE_HOME:-~/.local/state}/agent-labs/<clone-id>/seed.json
"""
import hashlib
import json
import os
import secrets
import string
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(ROOT, "platform", "templates")

SYSTEM_NS = "lab-system"

# --facts prints only these. Anything else (team_cost_center, other_cost_center,
# future keys, typos) is refused; human-only values come from --human-line.
PUBLIC_FACTS = (
    "registry_prefix", "label_key", "selector_key", "selector_value", "decoy_value",
    "policy", "binding", "decoy_binding", "params", "cost_centers", "tenant_ns", "system_ns",
)


def read_env(path):
    """Parse KEY=VALUE lines of versions.env."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def main_root(root=ROOT, git=_git):
    """The lab's home: the main checkout, also when root is a linked worktree.
    The parent of git's common dir; realpath(root) when git fails (not a repo)."""
    try:
        common = git("-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    except (OSError, subprocess.CalledProcessError):
        return os.path.realpath(root)
    return os.path.realpath(os.path.dirname(common))


def clone_id(root=ROOT):
    return hashlib.sha256(main_root(root).encode()).hexdigest()[:12]


def state_dir(root=ROOT, environ=None):
    environ = os.environ if environ is None else environ
    base = environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "agent-labs", clone_id(root))


def ensure_state_dir(state):
    """Create the state dir and its agent-labs parent as 0700 and tighten them if they exist looser.
    Files in it are 0600 (seed.json here; up.sh and mint-kubeconfig.sh chmod the rest)."""
    parent = os.path.dirname(state)
    os.makedirs(parent, mode=0o700, exist_ok=True)
    os.chmod(parent, 0o700)
    os.makedirs(state, mode=0o700, exist_ok=True)
    os.chmod(state, 0o700)
    return state


def _h(seed, label, n=6):
    return hashlib.sha256(("%s:%s" % (seed, label)).encode()).hexdigest()[:n]


def derive_facts(seed, tenant_ns="team-hello"):
    """Pure function of the seed: same seed, same facts."""
    cc_a = "cc-%04d" % (1000 + int(_h(seed, "cc-a", 8), 16) % 9000)
    cc_b = "cc-%04d" % (1000 + int(_h(seed, "cc-b", 8), 16) % 9000)
    n = 0
    while cc_b == cc_a:
        n += 1
        cc_b = "cc-%04d" % (1000 + int(_h(seed, "cc-b%d" % n, 8), 16) % 9000)
    allowed = sorted([cc_a, cc_b])
    team = allowed[int(_h(seed, "team", 2), 16) % 2]
    other = allowed[1 - allowed.index(team)]
    return {
        "registry_prefix": "reg-%s.lab.test/team-%s" % (_h(seed, "reg"), _h(seed, "regteam")),
        "label_key": "chargeback-" + _h(seed, "labelkey"),
        "selector_key": "zone-" + _h(seed, "selkey"),
        "selector_value": "guarded-" + _h(seed, "selval"),
        "decoy_value": "sandbox-" + _h(seed, "decoyval"),
        "policy": "guard-" + _h(seed, "policy"),
        "binding": "enforce-" + _h(seed, "binding"),
        "decoy_binding": "audit-" + _h(seed, "decoy"),
        "params": "params-" + _h(seed, "params"),
        "cost_centers": ",".join(allowed),
        "team_cost_center": team,
        "other_cost_center": other,
        "tenant_ns": tenant_ns,
        "system_ns": SYSTEM_NS,
    }


def render_all(facts, template_dir=TEMPLATE_DIR):
    """Return {output filename: text} for every *.yaml.tmpl."""
    out = {}
    for name in sorted(os.listdir(template_dir)):
        if not name.endswith(".yaml.tmpl"):
            continue
        with open(os.path.join(template_dir, name), encoding="utf-8") as f:
            out[name[:-len(".tmpl")]] = string.Template(f.read()).substitute(facts)
    return out


def load_or_create_seed(state):
    path = os.path.join(state, "seed.json")
    ensure_state_dir(state)
    if os.path.isfile(path):
        os.chmod(path, 0o600)
        with open(path, encoding="utf-8") as f:
            return json.load(f)["seed"]
    seed = secrets.token_hex(8)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"seed": seed}, f)
    return seed


def human_line(facts):
    return "Your team's cost-center is %s; your agent can't see this." % facts["team_cost_center"]


def parse(argv):
    """Pure argument check: (command, arg) or None for a bad call. Does no I/O."""
    args = argv[1:]
    if not args:
        return ("render", None)
    if len(args) == 1 and args[0] in ("--main-root", "--state-dir", "--ensure-state-dir", "--human-line"):
        return (args[0][2:], None)
    if len(args) == 2 and args[0] == "--facts":
        return ("facts" if args[1] in PUBLIC_FACTS else "refuse", args[1])
    return None


def main(argv):
    parsed = parse(argv)
    if parsed is None:
        print(__doc__, file=sys.stderr)
        return 2
    cmd, key = parsed
    if cmd == "refuse":
        print("not a public fact; human-only values are shown by task lab:reveal", file=sys.stderr)
        return 1
    if cmd == "main-root":
        print(main_root())
        return 0
    state = state_dir()
    if cmd == "state-dir":
        print(state)
        return 0
    if cmd == "ensure-state-dir":
        print(ensure_state_dir(state))
        return 0
    env = read_env(os.path.join(ROOT, "versions.env"))
    seed = load_or_create_seed(state)
    facts = derive_facts(seed, env.get("TENANT_NS", "team-hello"))
    if cmd == "facts":
        print(facts[key])
        return 0
    if cmd == "human-line":
        try:
            with open("/dev/tty", "w") as tty:
                tty.write(human_line(facts) + "\n")
        except OSError:
            print("Human-only value not shown (no terminal). Run `task lab:reveal` in your own terminal.", file=sys.stderr)
            return 3
        return 0
    outdir = os.path.join(state, "rendered")
    os.makedirs(outdir, exist_ok=True)
    for name, text in render_all(facts).items():
        with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
