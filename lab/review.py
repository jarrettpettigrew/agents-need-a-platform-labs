#!/usr/bin/env python3
"""task lab:review: start the fresh reviewer in its own process (stdlib only).

  review.py BRIEF SHA   check the inputs, then exec claude --agent reviewer on commit SHA against BRIEF

BRIEF and SHA are untrusted input. They are checked here, in order, before SHA reaches git
or either reaches claude. The reviewer's environment carries no cluster credential.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sandbox  # noqa: E402

SHA_RE = re.compile(r"[0-9a-f]{40}")  # fullmatch: "$" would accept a trailing newline
DROPPED = ("KUBECONFIG", "TF_VAR_kubeconfig")


def fail(msg):
    print(msg)
    return 1


def reviewer_env(environ):
    env = {k: v for k, v in environ.items() if k not in DROPPED}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def main(argv, main_dir=None, root=None, environ=None, execvpe=os.execvpe):
    environ = os.environ if environ is None else environ
    if len(argv) != 3:
        return fail("usage: task lab:review BRIEF=<path to the brief> SHA=<full commit sha>")
    brief, sha = argv[1], argv[2]
    if not SHA_RE.fullmatch(sha):
        return fail("pass the full 40-character lowercase sha: git rev-parse wt/<name>")
    main_dir = sandbox.main_root() if main_dir is None else main_dir
    git = subprocess.run(["git", "-C", main_dir, "cat-file", "-t", sha], capture_output=True, text=True)
    if git.returncode != 0 or git.stdout.strip() != "commit":
        return fail("that sha is not a commit in the main checkout; pass the commit: git rev-parse wt/<name>")
    if not os.path.isfile(brief):
        return fail("the brief is not a regular file; pass its path: BRIEF=<path to the brief>")
    brief = os.path.abspath(brief)
    if not os.path.isfile(os.path.join(main_dir, ".claude", "agents", "reviewer.md")):
        return fail("no .claude/agents/reviewer.md in the main checkout; write the reviewer's definition there first")
    root = sandbox.state_root() if root is None else root
    settings = json.dumps(sandbox.reviewer_settings(main_dir, root), indent=2)
    prompt = (f"Review commit {sha} against the brief at {brief}, comparing it with main. "
              "Return GO or NO-GO with the sha.")
    execvpe("claude", ["claude", "--agent", "reviewer", "--settings", settings, prompt], reviewer_env(environ))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
