import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import review as R  # noqa: E402
import sandbox  # noqa: E402

REAL_GIT = subprocess.run(["which", "git"], capture_output=True, text=True).stdout.strip()
PROMPT_TAIL = ", comparing it with main. Return GO or NO-GO with the sha."


def script(path, body):
    with open(path, "w") as f:
        f.write("#!/bin/sh\n" + body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


class Reviewer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = os.path.realpath(tmp.name)
        self.main = os.path.join(self.base, "main")
        self.bin = os.path.join(self.base, "bin")
        self.rec = os.path.join(self.base, "claude.rec")
        self.gitlog = os.path.join(self.base, "git.log")
        os.makedirs(self.main)
        os.makedirs(self.bin)
        gcfg = os.path.join(self.base, "gitconfig")
        open(gcfg, "w").close()
        self.git_env = {"GIT_CONFIG_GLOBAL": gcfg, "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q", "-b", "main")
        with open(os.path.join(self.main, "f.txt"), "w") as f:
            f.write("hi\n")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-qm", "base")
        self.sha = self.git("rev-parse", "HEAD")
        self.tree = self.git("rev-parse", "HEAD^{tree}")
        self.blob = self.git("rev-parse", "HEAD:f.txt")
        # fake claude records its argv (NUL-separated) and its env
        script(os.path.join(self.bin, "claude"),
               'printf "%s\\0" "$@" > "$REC.argv"\nenv > "$REC.env"\n')
        # fake git logs every call, then runs the real one
        script(os.path.join(self.bin, "git"),
               'echo "$*" >> "$GITLOG"\nexec "$REAL_GIT" "$@"\n')
        self.brief = os.path.join(self.base, "brief.md")
        with open(self.brief, "w") as f:
            f.write("brief\n")
        self.agent_def()

    def git(self, *a):
        p = subprocess.run([REAL_GIT, "-C", self.main, *a], capture_output=True, text=True,
                           env=dict(os.environ, **self.git_env))
        if p.returncode:
            raise AssertionError(p.stderr)
        return p.stdout.strip()

    def agent_def(self):
        d = os.path.join(self.main, ".claude", "agents")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "reviewer.md"), "w") as f:
            f.write("---\nname: reviewer\n---\n")

    def env(self, **extra):
        e = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], REC=self.rec,
                 GITLOG=self.gitlog, REAL_GIT=REAL_GIT, **self.git_env)
        e.update(extra)
        return e

    @staticmethod
    def run_exec(file, argv, env):
        subprocess.run(argv, env=env, check=True)

    def call(self, brief, sha, env=None, nargs=None):
        argv = ["review.py", brief, sha] if nargs is None else ["review.py"] + nargs
        out = []
        env = env or self.env()
        with mock.patch.dict(os.environ, env), \
                mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(map(str, a)))):
            code = R.main(argv, main_dir=self.main, root="/state/agent-labs", environ=env, execvpe=self.run_exec)
        return code, "\n".join(out)

    def git_calls(self):
        if not os.path.exists(self.gitlog):
            return []
        with open(self.gitlog) as f:
            return f.read().splitlines()

    def claude_ran(self):
        return os.path.exists(self.rec + ".argv")


class Preconditions(Reviewer):
    def test_wrong_arg_count(self):
        for nargs in ([], ["a"], ["a", "b", "c"]):
            code, out = self.call(None, None, nargs=nargs)
            self.assertEqual(code, 1)
            self.assertIn("usage: task lab:review BRIEF=", out)
        self.assertEqual(self.git_calls(), [])
        self.assertFalse(self.claude_ran())

    def test_bad_shas_exit_1_and_never_reach_git(self):
        for bad in ("a" * 39, "a" * 41, self.sha.upper(), "HEAD", "-x", self.sha + "\n", self.sha[:7], "", " " + self.sha):
            code, out = self.call(self.brief, bad)
            self.assertEqual(code, 1, repr(bad))
            self.assertIn("git rev-parse wt/<name>", out)
            self.assertIn("full 40-character", out)
        self.assertEqual(self.git_calls(), [])
        self.assertFalse(self.claude_ran())

    def test_cli_bad_sha_message(self):
        r = subprocess.run([sys.executable, R.__file__, "x", "HEAD"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "pass the full 40-character lowercase sha: git rev-parse wt/<name>\n")

    def test_unknown_sha_fails(self):
        code, out = self.call(self.brief, "0" * 40)
        self.assertEqual(code, 1)
        self.assertIn("not a commit", out)
        self.assertFalse(self.claude_ran())

    def test_tree_and_blob_fail(self):
        for oid in (self.tree, self.blob):
            code, out = self.call(self.brief, oid)
            self.assertEqual(code, 1)
            self.assertIn("not a commit", out)
        self.assertFalse(self.claude_ran())
        self.assertEqual(self.git_calls()[0], f"-C {self.main} cat-file -t {self.tree}")

    def test_brief_must_be_a_regular_file(self):
        for bad in (os.path.join(self.base, "nope.md"), self.base):
            code, out = self.call(bad, self.sha)
            self.assertEqual(code, 1)
            self.assertIn("brief is not a regular file", out)
        self.assertFalse(self.claude_ran())

    def test_reviewer_definition_required(self):
        os.remove(os.path.join(self.main, ".claude", "agents", "reviewer.md"))
        code, out = self.call(self.brief, self.sha)
        self.assertEqual(code, 1)
        self.assertIn("no .claude/agents/reviewer.md in the main checkout", out)
        self.assertFalse(self.claude_ran())


class Launch(Reviewer):
    def launch(self, brief=None, env=None):
        code, out = self.call(brief or self.brief, self.sha, env=env)
        self.assertEqual(code, 0, out)
        with open(self.rec + ".argv") as f:
            argv = f.read().split("\0")[:-1]
        with open(self.rec + ".env") as f:
            envs = dict(l.split("=", 1) for l in f.read().splitlines() if "=" in l)
        return argv, envs

    def test_argv(self):
        argv, _ = self.launch()
        self.assertEqual(argv[:3], ["--agent", "reviewer", "--settings"])
        self.assertEqual(json.loads(argv[3]), sandbox.reviewer_settings(self.main, "/state/agent-labs"))
        self.assertEqual(argv[4], f"Review commit {self.sha} against the brief at {self.brief}" + PROMPT_TAIL)
        self.assertEqual(len(argv), 5)

    def test_env_drops_credentials(self):
        _, envs = self.launch(env=self.env(KUBECONFIG="/x/tenant", TF_VAR_kubeconfig="/x/tenant", KEEP="1"))
        self.assertNotIn("KUBECONFIG", envs)
        self.assertNotIn("TF_VAR_kubeconfig", envs)
        self.assertEqual(envs["GIT_OPTIONAL_LOCKS"], "0")
        self.assertEqual(envs["KEEP"], "1")

    def test_reviewer_env_leaves_caller_alone(self):
        e = {"KUBECONFIG": "k", "A": "1"}
        out = R.reviewer_env(e)
        self.assertEqual(out, {"A": "1", "GIT_OPTIONAL_LOCKS": "0"})
        self.assertEqual(e, {"KUBECONFIG": "k", "A": "1"})

    def test_relative_brief_with_spaces_is_made_absolute(self):
        d = os.path.join(self.base, "my briefs")
        os.makedirs(d)
        path = os.path.join(d, "the brief.md")
        with open(path, "w") as f:
            f.write("x\n")
        old = os.getcwd()
        os.chdir(d)
        try:
            argv, _ = self.launch(brief="the brief.md")
        finally:
            os.chdir(old)
        self.assertEqual(argv[4], f"Review commit {self.sha} against the brief at {path}" + PROMPT_TAIL)

    def test_git_sees_only_the_fixed_argv(self):
        self.launch()
        self.assertEqual(self.git_calls(), [f"-C {self.main} cat-file -t {self.sha}"])


if __name__ == "__main__":
    unittest.main()
