#!/usr/bin/env python3
"""Seed a module's starting files as one commit on main (stdlib only).

  start.py N     append modules/NN-*/start/AGENTS.md to AGENTS.md and commit it with the trailer `Lab-Seed: N`

Run it as `task lab:start:N` from the main checkout, on main. Git history is the only stamp: the
verifier's `after-seed N` reads the trailer back. Nothing is written to git config.
"""
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as R  # noqa: E402

ROOT = os.path.dirname(HERE)
TARGET = "AGENTS.md"
# The commit never reads the learner's git config: identity is set here, signing and hooks are off.
COMMIT_FLAGS = ["-c", "user.name=Lab Platform", "-c", "user.email=platform@lab.invalid",
                "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def real_git(*args):
    """Run git; return (exit code, stdout, stderr)."""
    p = subprocess.run(["git", *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def parse(argv):
    """Pure argument check: the module number, or None for a bad call. Does no I/O."""
    args = argv[1:]
    if len(args) == 1 and re.fullmatch(r"[0-9]+", args[0]):
        return int(args[0])
    return None


def _out(git, root, *args):
    rc, out, err = git("-C", root, *args)
    return rc, out.strip(), err.strip()


def _main_root(root, git):
    def stdout_only(*a):
        rc, out, err = git(*a)
        if rc != 0:
            raise subprocess.CalledProcessError(rc, a, out, err)
        return out.strip()
    return R.main_root(root, git=stdout_only)


def _restore(git, root, had_head, head_bytes):
    path = os.path.join(root, TARGET)
    if had_head:
        with open(path, "wb") as f:
            f.write(head_bytes)
    else:
        git("-C", root, "rm", "-q", "--cached", "--ignore-unmatch", "--", TARGET)
        if os.path.exists(path):
            os.remove(path)


def main(argv, root=ROOT, git=real_git):
    n = parse(argv)
    if n is None:
        print(__doc__, file=sys.stderr)
        return 2
    mods = [d for d in sorted(glob.glob(os.path.join(root, "modules", "%02d-*" % n))) if os.path.isdir(d)]
    if len(mods) != 1:
        print("no module %d" % n if not mods else "several modules match %d" % n, file=sys.stderr)
        return 2
    src = os.path.join(mods[0], "start", TARGET)
    if not os.path.isfile(src):
        print("nothing to seed for module %d" % n)
        return 0
    main_dir = _main_root(root, git)
    fix = "cd %s && task lab:start:%d" % (main_dir, n)
    rc, branch, _ = _out(git, root, "symbolic-ref", "--short", "HEAD")
    if os.path.realpath(root) != main_dir:
        print("run lab:start from the main checkout, not a linked worktree: " + fix, file=sys.stderr)
        return 1
    if rc != 0 or branch != "main":
        print("lab:start seeds main, and main is not checked out (on %s): %s" % (branch or "no branch", fix),
              file=sys.stderr)
        return 1
    rc, sha, _ = _out(git, root, "log", "-n1", "--format=%h", "--grep=^Lab-Seed: %d$" % n, "refs/heads/main", "--")
    if rc == 0 and sha:
        print("module %d already started at %s" % (n, sha))
        return 0
    rc, st, err = _out(git, root, "status", "--porcelain", "--", TARGET)
    if rc != 0:
        print("git status failed: " + err, file=sys.stderr)
        return 1
    if st:
        print("%s has uncommitted changes; commit or discard the %s change first" % (TARGET, TARGET), file=sys.stderr)
        return 1
    with open(src, "rb") as f:
        seed = f.read()
    path = os.path.join(root, TARGET)
    old = b""
    if os.path.isfile(path):
        with open(path, "rb") as f:
            old = f.read()
    rc, _, _ = git("-C", root, "cat-file", "-e", "HEAD:" + TARGET)
    had_head = rc == 0
    head_bytes = old if had_head else b""  # clean tree: disk equals HEAD
    sep = b"" if not old else (b"" if old.endswith(b"\n") else b"\n") + b"\n"
    with open(path, "wb") as f:
        f.write(old + sep + seed)
    err = ""
    rc = 0
    if not had_head:
        rc, _, err = git("-C", root, "add", "--", TARGET)  # commit --only needs a path git already knows
    if rc == 0:
        rc, _, err = git("-C", root, *COMMIT_FLAGS, "commit", "--only", "-m", "docs: six months of lessons",
                         "-m", "Lab-Seed: %d" % n, "--", TARGET)
    if rc != 0:
        _restore(git, root, had_head, head_bytes)
        print(err.strip() or "git commit failed", file=sys.stderr)
        return 1
    _, sha, _ = _out(git, root, "rev-parse", "--short", "HEAD")
    print("seeded module %d at %s; trim %s next" % (n, sha, TARGET))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
