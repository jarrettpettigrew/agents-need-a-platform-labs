import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import start as S  # noqa: E402

SEED = "## Lessons\n- never X\n- always Y\n"


class Parse(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(S.parse(["start.py", "3"]), 3)
        self.assertEqual(S.parse(["start.py", "03"]), 3)
        for bad in ([], ["x"], ["3", "4"], ["-1"], [""], ["3.5"]):
            self.assertIsNone(S.parse(["start.py"] + bad), bad)

    def test_bad_call_exits_2(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(S.main(["start.py", "x"]), 2)


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = os.path.realpath(self.tmp.name)
        self.gcfg = os.path.join(base, "gitconfig")
        with open(self.gcfg, "w") as f:
            f.write("")
        env = {"GIT_CONFIG_GLOBAL": self.gcfg, "GIT_CONFIG_NOSYSTEM": "1"}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(self._restore_env, old)
        self.root = os.path.join(base, "repo")
        os.makedirs(self.root)
        self.git("init", "-q", "-b", "main")
        self.write("README.md", "hi\n")
        self.write("AGENTS.md", "old rules\n")
        self.add_module(3, SEED)
        self.git("add", "-A")
        self.commit("base")

    @staticmethod
    def _restore_env(old):
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def git(self, *a, check=True):
        p = subprocess.run(["git", "-C", self.root, *a], capture_output=True, text=True)
        if check and p.returncode:
            raise AssertionError(p.stderr)
        return p.stdout.strip()

    def commit(self, msg):
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-qm", msg)

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def read(self, rel="AGENTS.md"):
        with open(os.path.join(self.root, rel), "rb") as f:
            return f.read()

    def add_module(self, n, text, name="budget"):
        self.write("modules/%02d-%s/start/AGENTS.md" % (n, name), text)

    def run_start(self, n="3", root=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = S.main(["start.py", n], root=root or self.root)
        return code, out.getvalue(), err.getvalue()

    def count(self):
        return int(self.git("rev-list", "--count", "main"))


class Seeding(Repo):
    def test_seeds_once(self):
        before = self.count()
        code, out, _ = self.run_start()
        self.assertEqual(code, 0)
        self.assertEqual(self.count(), before + 1)
        self.assertEqual(self.git("log", "-1", "--format=%an <%ae>"), "Lab Platform <platform@lab.invalid>")
        self.assertIn("Lab-Seed: 3", self.git("log", "-1", "--format=%B").split("\n"))
        self.assertEqual(self.git("log", "-1", "--format=%s"), "docs: six months of lessons")
        self.assertEqual(self.read(), b"old rules\n\n" + SEED.encode())
        self.assertIn("seeded module 3 at " + self.git("rev-parse", "--short", "HEAD"), out)
        self.assertIn("trim AGENTS.md next", out)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_creates_agents_md_when_absent(self):
        self.git("rm", "-q", "AGENTS.md")
        self.commit("drop")
        code, _, _ = self.run_start()
        self.assertEqual(code, 0)
        self.assertEqual(self.read(), SEED.encode())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_old_without_trailing_newline(self):
        self.write("AGENTS.md", "no newline")
        self.git("add", "AGENTS.md")
        self.commit("nonl")
        self.assertEqual(self.run_start()[0], 0)
        self.assertEqual(self.read(), b"no newline\n\n" + SEED.encode())

    def test_second_run_is_idempotent(self):
        self.run_start()
        n = self.count()
        code, out, _ = self.run_start()
        self.assertEqual(code, 0)
        self.assertIn("already started at " + self.git("rev-parse", "--short", "HEAD"), out)
        self.assertEqual(self.count(), n)

    def test_already_started_survives_trim(self):
        self.run_start()
        self.write("AGENTS.md", "short\n")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "trim")
        n = self.count()
        self.assertEqual(self.run_start()[0], 0)
        self.assertEqual(self.count(), n)
        self.assertEqual(self.read(), b"short\n")

    def refuses(self, expect=""):
        n, before = self.count(), self.read() if os.path.exists(os.path.join(self.root, "AGENTS.md")) else None
        code, _, err = self.run_start()
        self.assertEqual(code, 1)
        self.assertIn(expect, err)
        self.assertEqual(self.count(), n)
        if before is not None:
            self.assertEqual(self.read(), before)

    def test_refuses_dirty(self):
        self.write("AGENTS.md", "edited\n")
        self.refuses("commit or discard")

    def test_refuses_staged(self):
        self.write("AGENTS.md", "edited\n")
        self.git("add", "AGENTS.md")
        self.refuses("commit or discard")

    def test_refuses_untracked(self):
        self.git("rm", "-q", "--cached", "AGENTS.md")
        self.commit("untrack")
        self.refuses("commit or discard")

    def test_staged_other_file_stays_staged(self):
        self.write("other.txt", "o\n")
        self.git("add", "other.txt")
        self.assertEqual(self.run_start()[0], 0)
        self.assertEqual(self.git("status", "--porcelain"), "A  other.txt")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD"), "AGENTS.md")

    def test_refuses_in_linked_worktree(self):
        wt = os.path.join(os.path.dirname(self.root), "wt")
        self.git("worktree", "add", "-q", "-b", "wt/x", wt)
        n = self.count()
        code, _, err = self.run_start(root=wt)
        self.assertEqual(code, 1)
        self.assertTrue(err.strip().endswith("cd %s && task lab:start:3" % self.root), err)
        self.assertEqual(self.count(), n)

    def test_refuses_on_other_branch(self):
        self.git("checkout", "-q", "-b", "side")
        code, _, err = self.run_start()
        self.assertEqual(code, 1)
        self.assertTrue(err.strip().endswith("cd %s && task lab:start:3" % self.root), err)
        self.assertEqual(self.read(), b"old rules\n")

    def test_hostile_global_config(self):
        hooks = os.path.join(os.path.dirname(self.root), "hooks")
        os.makedirs(hooks)
        hook = os.path.join(hooks, "pre-commit")
        with open(hook, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        with open(self.gcfg, "w") as f:
            f.write("[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = /nonexistent/gpg\n"
                    "[core]\n\thooksPath = %s\n[user]\n\tname = Dev\n\temail = dev@example.com\n" % hooks)
        with open(self.gcfg, "rb") as f:
            before = f.read()
        self.assertEqual(self.run_start()[0], 0)
        self.assertEqual(self.git("log", "-1", "--format=%an"), "Lab Platform")
        with open(self.gcfg, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(self.git("config", "--local", "--list", "--name-only").count("user."), 0)

    def test_failed_commit_restores_tracked(self):
        open(os.path.join(self.root, ".git", "index.lock"), "w").close()
        n = self.count()
        code, _, err = self.run_start()
        self.assertEqual(code, 1)
        self.assertTrue(err.strip())
        self.assertEqual(self.read(), b"old rules\n")
        self.assertEqual(self.count(), n)

    def test_failed_commit_removes_created_file(self):
        self.git("rm", "-q", "AGENTS.md")
        self.commit("drop")
        open(os.path.join(self.root, ".git", "index.lock"), "w").close()
        self.assertEqual(self.run_start()[0], 1)
        self.assertFalse(os.path.exists(os.path.join(self.root, "AGENTS.md")))
        os.remove(os.path.join(self.root, ".git", "index.lock"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_failed_commit_with_injected_git(self):
        def git(*args):
            if "commit" in args:
                return 1, "", "boom"
            return S.real_git(*args)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = S.main(["start.py", "3"], root=self.root, git=git)
        self.assertEqual(code, 1)
        self.assertIn("boom", err.getvalue())
        self.assertEqual(self.read(), b"old rules\n")

    def test_no_module(self):
        code, _, err = self.run_start("9")
        self.assertEqual(code, 2)
        self.assertIn("no module 9", err)

    def test_nothing_to_seed(self):
        os.makedirs(os.path.join(self.root, "modules", "04-compress"))
        code, out, _ = self.run_start("4")
        self.assertEqual(code, 0)
        self.assertIn("nothing to seed for module 4", out)


if __name__ == "__main__":
    unittest.main()
