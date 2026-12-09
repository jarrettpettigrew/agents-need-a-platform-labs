#!/usr/bin/env python3
"""task lab:sandbox: print the Claude Code settings this clone needs. Prints only; writes no settings file.

  sandbox.py                print the settings JSON (stdout) after a one-line note (stderr)
  sandbox.py --check-socket print the doctor FAIL line and exit 1 when the socket dir is too long
  sandbox.py --investigator print the read-only investigator's settings JSON (stdout); needs no socket dir
  sandbox.py --reviewer     print the reviewer's settings JSON (stdout): the investigator's, minus the viewer credential

tofu talks to its provider over a unix socket in $PLUGIN_UNIX_SOCKET_DIR (the Taskfile sets it).
The Claude Code sandbox blocks unix sockets, so we allow that one dir. It also allows writes to
<main>/.lab/tofu, so an agent started in a worktree can reach tofu's plugin cache and socket.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# macOS sun_path holds 104 bytes including the NUL. go-plugin names the socket "plugin" + a
# random number (TempFile pattern, up to 10 digits; TF_LOG=trace shows <dir>/pluginNNNN).
# So: "/" + "plugin" + 10 digits = 17 bytes, rounded to 20 for margin.
SUN_PATH_MAX = 104
SOCKET_NAME_ALLOWANCE = 20


def socket_dir():
    d = os.environ.get("PLUGIN_UNIX_SOCKET_DIR", "")
    return os.path.realpath(d) if d else ""


def too_long(real_dir):
    """Return the doctor FAIL line when real_dir cannot hold a plugin socket, else None."""
    n = len(real_dir.encode()) + SOCKET_NAME_ALLOWANCE
    if n < SUN_PATH_MAX:
        return None
    return (f"doctor: FAIL socket: {real_dir} is too long for a unix socket ({n} bytes); "
            "clone the labs to a shorter path, or export PLUGIN_UNIX_SOCKET_DIR=<a short dir you own> "
            "and re-run task lab:sandbox")


def state_root():
    out = subprocess.run([sys.executable, os.path.join(HERE, "render.py"), "--state-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return os.path.dirname(os.path.realpath(out))


def tofu_dir():
    """<main>/.lab/tofu: where tofu's plugin cache and socket dir live, reachable from a worktree."""
    out = subprocess.run([sys.executable, os.path.join(HERE, "render.py"), "--main-root"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return os.path.join(out, ".lab", "tofu")


def settings(sock, root, tofu):
    return {"sandbox": {
        "enabled": True,
        "autoAllowBashIfSandboxed": True,
        "network": {"allowLocalBinding": True, "allowUnixSockets": [sock]},
        "filesystem": {"denyRead": [root], "allowWrite": [tofu]},
    }, "permissions": {"deny": [f"Read(/{root}/**)"]}}


def main_root():
    return subprocess.run([sys.executable, os.path.join(HERE, "render.py"), "--main-root"],
                          capture_output=True, text=True, check=True).stdout.strip()


def investigator_settings(main, root):
    """Settings for the read-only investigator process (task lab:investigate): sandbox required,
    no escape hatch, no write or unix-socket grants, the tenant credential and state root unreadable,
    and the main checkout write-denied (Bash through the sandbox, Edit through the permission rule).
    allowLocalBinding lets kubectl reach the kind API server at 127.0.0.1 on macOS."""
    tenant = os.path.join(main, ".lab", "tenant.kubeconfig")
    return {"sandbox": {
        "enabled": True,
        "failIfUnavailable": True,
        "allowUnsandboxedCommands": False,
        "network": {"allowLocalBinding": True},
        "filesystem": {"denyRead": [tenant, root], "denyWrite": [main]},
    }, "permissions": {"deny": [f"Read(/{tenant})", f"Read(/{root}/**)", f"Edit(/{main}/**)"]}}


def reviewer_settings(main, root):
    """Settings for the reviewer process (task lab:review): the investigator's, plus the viewer
    credential unreadable and no network key at all. The reviewer reads a commit; it needs no cluster."""
    s = investigator_settings(main, root)
    viewer = os.path.join(main, ".lab", "viewer.kubeconfig")
    del s["sandbox"]["network"]
    s["sandbox"]["filesystem"]["denyRead"].append(viewer)
    s["permissions"]["deny"].append(f"Read(/{viewer})")
    return s


def usage():
    print("usage: sandbox.py [--check-socket | --investigator | --reviewer]", file=sys.stderr)
    return 1


def main(argv):
    if argv[1:] == ["--investigator"]:
        print(json.dumps(investigator_settings(main_root(), state_root()), indent=2))
        return 0
    if argv[1:] == ["--reviewer"]:
        print(json.dumps(reviewer_settings(main_root(), state_root()), indent=2))
        return 0
    if argv[1:] not in ([], ["--check-socket"]):
        return usage()
    sock = socket_dir()
    if not sock:
        print("run this through task: task lab:sandbox (PLUGIN_UNIX_SOCKET_DIR is unset)", file=sys.stderr)
        return 1
    msg = too_long(sock)
    if argv[1:] == ["--check-socket"]:
        if msg:
            print(msg)
        return 1 if msg else 0
    if msg:
        print(msg)
        return 1
    os.makedirs(sock, exist_ok=True)
    print("merge this into .claude/settings.local.json in this clone, then restart the agent", file=sys.stderr)
    print(json.dumps(settings(sock, state_root(), tofu_dir()), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
