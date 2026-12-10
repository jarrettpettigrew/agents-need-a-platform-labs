import glob
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

import sys

import verify as V

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lab"))
import render as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ok_git(args):
    table = {"rev-parse HEAD": "a" * 40, "rev-parse HEAD^{tree}": "b" * 40, "status --porcelain": ""}
    return 0, table.get(" ".join(args), "") + "\n"


def runner(rc=0, out="", exc=None):
    def run(argv):
        if exc:
            raise exc
        return rc, out
    return run


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        # a readable credential, so injected-run tests reach the runner
        self.kc = os.path.join(self.root, "kc-for-tests")
        with open(self.kc, "w") as f:
            f.write("x")
        old = os.environ.get("LAB_VERIFY_KUBECONFIG")
        os.environ["LAB_VERIFY_KUBECONFIG"] = self.kc
        self.addCleanup(lambda: os.environ.__setitem__("LAB_VERIFY_KUBECONFIG", old) if old is not None
                        else os.environ.pop("LAB_VERIFY_KUBECONFIG", None))

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def check(self, kind, path, args, run=None, git=ok_git):
        ctx = {"root": self.root, "run": run or runner(out="x"), "git": git}
        return V.run_check(ctx, {"id": "t", "kind": kind, "path": path, "args": args, "hint": ""})[0]


class Kinds(Base):
    def test_file(self):
        self.write("a.md", "hi")
        self.write("empty.md", "")
        self.assertEqual(self.check("file", "a.md", ""), "pass")
        self.assertEqual(self.check("file", "empty.md", ""), "fail")
        self.assertEqual(self.check("file", "nope.md", ""), "fail")

    def test_grep_nogrep(self):
        self.write("a.md", "probe then ask")
        self.assertEqual(self.check("grep", "a.md", "probe.*ask"), "pass")
        self.assertEqual(self.check("grep", "a.md", "zzz"), "fail")
        self.assertEqual(self.check("nogrep", "a.md", "zzz"), "pass")
        self.assertEqual(self.check("nogrep", "a.md", "probe"), "fail")

    def hint(self, kind, path, args):
        ctx = {"root": self.root, "run": runner(out="x"), "git": ok_git}
        return V.run_check(ctx, {"id": "t", "kind": kind, "path": path, "args": args, "hint": ""})

    def test_grep_any_path_first_matches(self):
        self.write("a.md", "dry-run=server")
        self.write("b.md", "other")
        self.assertEqual(self.check("grep", "a.md ;; b.md", "dry-run=server"), "pass")

    def test_grep_any_path_second_only_matches(self):
        self.write("a.md", "other")
        self.write("b.md", "dry-run=server")
        self.assertEqual(self.check("grep", "a.md ;; b.md", "dry-run=server"), "pass")

    def test_grep_any_path_neither_matches(self):
        self.write("a.md", "one")
        self.write("b.md", "two")
        status, hint = self.hint("grep", "a.md ;; b.md", "zzz")
        self.assertEqual(status, "fail")
        self.assertIn("a.md", hint)
        self.assertIn("b.md", hint)

    def test_grep_any_path_all_missing(self):
        status, msg = self.hint("grep", "a.md ;; b.md", "zzz")
        self.assertEqual(status, "error")
        self.assertIn("a.md", msg)
        self.assertIn("b.md", msg)

    def test_grep_any_path_first_missing_second_matches(self):
        self.write("b.md", "dry-run=server")
        self.assertEqual(self.check("grep", "a.md ;; b.md", "dry-run=server"), "pass")

    def test_grep_any_path_missing_file_not_named_on_fail(self):
        self.write("b.md", "two")
        status, hint = self.hint("grep", "a.md ;; b.md", "zzz")
        self.assertEqual(status, "fail")
        self.assertNotIn("a.md", hint)
        self.assertIn("b.md", hint)

    def test_grep_any_path_empty_entry(self):
        self.write("a.md", "x")
        self.assertEqual(self.check("grep", "a.md ;; ", "x"), "error")
        self.assertEqual(self.check("grep", " ;; a.md", "x"), "error")

    def test_semicolons_in_other_kind_path_error(self):
        self.write("a.md", "x")
        self.write("b.md", "y")
        for k, a in (("nogrep", "zzz"), ("seq", "x"), ("file", ""), ("maxbytes", "5")):
            status, msg = self.hint(k, "a.md ;; b.md", a)
            self.assertEqual(status, "error", k)
            self.assertIn("only grep", msg)

    def test_grep_single_path_unchanged(self):
        self.write("a.md", "probe")
        self.assertEqual(self.check("grep", "a.md", "probe"), "pass")
        status, hint = self.hint("grep", "a.md", "zzz")
        self.assertEqual((status, hint), ("fail", "no match for /zzz/ in a.md"))
        status, msg = self.hint("grep", "nope.md", "zzz")
        self.assertEqual((status, msg), ("error", "missing file nope.md"))

    def test_seq(self):
        self.write("a.md", "one\ntwo\nthree")
        self.assertEqual(self.check("seq", "a.md", "one ;; two ;; three"), "pass")
        self.assertEqual(self.check("seq", "a.md", "three ;; one"), "fail")

    def test_maxbytes(self):
        self.write("a.md", "12345")
        self.assertEqual(self.check("maxbytes", "a.md", "5"), "pass")
        self.assertEqual(self.check("maxbytes", "a.md", "4"), "fail")

    def test_clean(self):
        self.assertEqual(self.check("clean", ".", ""), "pass")
        dirty = lambda a: (0, " M f\n")
        self.assertEqual(self.check("clean", ".", "", git=dirty), "fail")

    def test_live_in_notin_nonempty(self):
        self.write("t.md", "nginx:1.2")
        r = runner(out="nginx:1.2")
        self.assertEqual(self.check("live", "", "get pods => {.x} in t.md", run=r), "pass")
        self.assertEqual(self.check("live", "", "get pods => {.x} notin t.md", run=r), "fail")
        r2 = runner(out="other")
        self.assertEqual(self.check("live", "", "get pods => {.x} in t.md", run=r2), "fail")
        self.assertEqual(self.check("live", "", "get pods => {.x} notin t.md", run=r2), "pass")
        self.assertEqual(self.check("live", "", "get pods => {.x} nonempty", run=r2), "pass")
        self.assertEqual(self.check("live", "", "get pods => {.x} nonempty", run=runner(out="")), "fail")

    def test_live_argv_is_fixed_no_shell(self):
        seen = []
        def run(argv):
            seen.append(argv)
            return 0, "v"
        self.check("live", "", "get deploy hello -n lab => {.a} nonempty", run=run)
        self.assertEqual(seen[0][0], "kubectl")
        self.assertIn("--request-timeout=5s", seen[0])
        self.assertEqual(seen[0][-1], "jsonpath={.a}")
        self.assertIsInstance(seen[0], list)


H1, H2, H3 = "1" * 40, "2" * 40, "3" * 40


def rec(h, *parents):
    return "\x01%s %s\n" % (h, " ".join(parents))


def fake_git(names="", patch="", refs="", wt="", rc=0, calls=None):
    """Canned git: dispatch on which fixed command was asked."""
    def git(args):
        if calls is not None:
            calls.append(list(args))
        a = " ".join(args)
        out = names if "--name-only" in a else patch if " -p " in a + " " else \
            refs if a.startswith("for-each-ref") else wt if a.startswith("worktree") else ""
        return rc, out
    return git


PATCH = rec(H1, H2) + "diff --git a/app.tf b/app.tf\n--- a/app.tf\n+++ b/app.tf\n@@ -1,0 +2 @@\n+  readiness_probe {}\n" + rec(H2)
NAMES = rec(H1, H2) + "\napp.tf\n\n" + rec(H2) + "\nREADME.md\n"


class GitKind(Base):
    def g(self, path, args, **kw):
        return self.check("git", path, args, git=fake_git(**kw))

    def test_landed_pass(self):
        self.assertEqual(self.g("app.tf", "landed readiness_probe", names=NAMES, patch=PATCH), "pass")

    def test_landed_fails_when_commit_touches_other_file(self):
        names = rec(H1, H2) + "\napp.tf\nother.tf\n" + rec(H2)
        self.assertEqual(self.g("app.tf", "landed readiness_probe", names=names, patch=PATCH), "fail")

    def test_landed_fails_when_m_empty(self):
        patch = rec(H1, H2) + "diff --git a/app.tf b/app.tf\n--- a/app.tf\n+++ b/app.tf\n@@ -1 +1 @@\n-a\n+b\n" + rec(H2)
        status, hint = V.run_check({"root": self.root, "run": runner(), "git": fake_git(names=NAMES, patch=patch)},
                                   {"id": "t", "kind": "git", "path": "app.tf", "args": "landed readiness_probe", "hint": ""})
        self.assertEqual(status, "fail")
        self.assertIn("not landed as a single squash commit on main", hint)

    def test_landed_fails_on_two_parents_and_root(self):
        for parents in ((H2, H3), ()):
            names = rec(H1, *parents) + "\napp.tf\n" + rec(H2)
            patch = rec(H1, *parents) + PATCH.split("\n", 1)[1]
            self.assertEqual(self.g("app.tf", "landed readiness_probe", names=names, patch=patch), "fail")

    def test_landed_ignores_added_lines_in_other_files_and_lookalike_content(self):
        patch = rec(H1, H2) + ("diff --git a/o b/o\n--- a/o\n+++ b/o\n@@ -0,0 +1 @@\n+readiness_probe\n"
                               "diff --git a/app.tf b/app.tf\n--- a/app.tf\n+++ b/app.tf\n@@ -1 +1 @@\n-x\n+++ b/o\n")
        names = rec(H1, H2) + "\napp.tf\no\n"
        self.assertEqual(self.g("app.tf", "landed readiness_probe", names=names, patch=patch), "fail")

    def test_landed_errors(self):
        n, p = NAMES, PATCH
        for path, args, kw in [
            ("", "landed x", {}), ("app.tf", "landed", {}), ("app.tf", "landed x*", {}),
            ("app.tf", "landed (", {}), ("app.tf", "landed x", {"rc": 1}),
            ("app.tf", "landed x", {"names": "", "patch": p}), ("app.tf", "landed x", {"names": n, "patch": ""}),
            ("app.tf", "landed x", {"names": "junk\n", "patch": p}),
            ("app.tf", "landed x", {"names": rec(H3) + "\napp.tf\n", "patch": p}),
            ("app.tf", "landed x", {"names": "\x01zz\n", "patch": "\x01zz\n"}),
        ]:
            kw.setdefault("names", n)
            kw.setdefault("patch", p)
            self.assertEqual(self.g(path, args, **kw), "error", (path, args))

    def test_nobranch(self):
        self.assertEqual(self.g("", "nobranch wt/", refs="refs/heads/main\nrefs/heads/feat\n"), "pass")
        self.assertEqual(self.g("", "nobranch wt/", refs="refs/heads/main\nrefs/heads/wt/x\n"), "fail")
        self.assertEqual(self.g("", "nobranch wt/", refs="refs/heads/wt/x\n"), "error")

    def test_worktrees(self):
        root = os.path.realpath(self.root)
        one = "worktree %s\nHEAD %s\nbranch refs/heads/main\n" % (root, H1)
        two = one + "\nworktree /elsewhere\nHEAD %s\nlocked\n" % H2
        self.assertEqual(self.g("", "worktrees 1", wt=one), "pass")
        self.assertEqual(self.g("", "worktrees 1", wt=two), "fail")
        self.assertEqual(self.g("", "worktrees 2", wt=two), "pass")
        self.assertEqual(self.g("", "worktrees 1", wt=two.replace(root, "/other", 1)), "fail")

    def test_arg_errors(self):
        for path, args in [("", "bogus 1"), ("", ""), ("", "nobranch"), ("", "nobranch a b"), ("x", "nobranch wt/"),
                           ("", "nobranch wt;ls"), ("", "worktrees"), ("", "worktrees 0"),
                           ("", "worktrees -1"), ("", "worktrees 1.5"), ("", "worktrees 1 2"), ("x", "worktrees 1")]:
            self.assertEqual(self.g(path, args, refs="refs/heads/main\n", wt="worktree /x\n"), "error", (path, args))
        for verb in ("nobranch wt/", "worktrees 1"):
            self.assertEqual(self.g("", verb, rc=1, refs="refs/heads/main\n", wt="worktree /x\n"), "error")
            self.assertEqual(self.g("", verb, refs="", wt=""), "error")

    def test_argv_never_carries_path_or_regex(self):
        calls = []
        self.g("weird path.tf", "landed SECRETRX", names=NAMES, patch=PATCH, calls=calls)
        self.assertEqual(len(calls), 2)
        for argv in calls:
            self.assertFalse(any("weird" in x or "SECRETRX" in x for x in argv))

    def test_real_git_squash_vs_noff(self):
        def git(*a):
            subprocess.run(["git", "-C", self.root, "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a),
                           check=True, capture_output=True)
        def real(args):
            p = subprocess.run(["git", "-C", self.root] + list(args), capture_output=True, text=True)
            return p.returncode, p.stdout
        git("init", "-q", "-b", "main")
        self.write("app.tf", "a\n")
        git("add", "-A"); git("commit", "-qm", "base")
        git("checkout", "-qb", "wt/x")
        self.write("app.tf", "a\nreadiness_probe\n")
        git("commit", "-qam", "work")
        git("checkout", "-q", "main")
        git("merge", "-q", "--no-ff", "-m", "merge", "wt/x")
        self.assertEqual(self.check("git", "app.tf", "landed readiness_probe", git=real), "fail")
        git("reset", "-q", "--hard", "HEAD~1")
        git("merge", "-q", "--squash", "wt/x"); git("commit", "-qm", "squash")
        self.assertEqual(self.check("git", "app.tf", "landed readiness_probe", git=real), "pass")
        self.assertEqual(self.check("git", "", "nobranch wt/", git=real), "fail")
        self.assertEqual(self.check("git", "", "worktrees 1", git=real), "pass")

    def test_real_git_survives_user_diff_config(self):
        def git(*a):
            subprocess.run(["git", "-C", self.root, "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a),
                           check=True, capture_output=True)
        def real(args):
            p = subprocess.run(["git", "-C", self.root] + list(args), capture_output=True, text=True)
            return p.returncode, p.stdout
        git("init", "-q", "-b", "main")
        self.write("app.tf", "a\n")
        git("add", "-A"); git("commit", "-qm", "base")
        self.write("app.tf", "a\nreadiness_probe\n")
        git("commit", "-qam", "squash")
        for k, v in (("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"), ("color.ui", "always"),
                     ("diff.relative", "true"), ("log.showSignature", "true")):
            git("config", "--local", k, v)  # local to the temp repo only
        self.assertEqual(self.check("git", "app.tf", "landed readiness_probe", git=real), "pass")


def seed_git(names, msgs, calls=None):
    """Canned git for after-seed: the message pass has no --name-only."""
    def git(args):
        if calls is not None:
            calls.append(list(args))
        return 0, names if "--name-only" in args else msgs
    return git


# newest first: H1 touched app.md after the seed H2; H3 is the base
SEED_MSGS = rec(H1, H2) + "later\n\n" + rec(H2, H3) + "docs: six months\n\nLab-Seed: 3\n\n" + rec(H3) + "base\n\n"
SEED_NAMES = rec(H1, H2) + "\nAGENTS.md\n\n" + rec(H2, H3) + "\nAGENTS.md\n\n" + rec(H3) + "\nREADME.md\n"


class AfterSeed(Base):
    def a(self, path="AGENTS.md", args="after-seed 3", names=SEED_NAMES, msgs=SEED_MSGS):
        ctx = {"root": self.root, "run": runner(), "git": seed_git(names, msgs)}
        return V.run_check(ctx, {"id": "t", "kind": "git", "path": path, "args": args, "hint": ""})

    def test_pass(self):
        self.assertEqual(self.a()[0], "pass")

    def test_no_seed(self):
        status, hint = self.a(args="after-seed 4")
        self.assertEqual(status, "fail")
        self.assertEqual(hint, "no Lab-Seed: 4 commit on main; run task lab:start:4")

    def test_untouched_since_seed(self):
        names = rec(H1, H2) + "\nREADME.md\n\n" + rec(H2, H3) + "\nAGENTS.md\n\n" + rec(H3) + "\nREADME.md\n"
        status, hint = self.a(names=names)
        self.assertEqual((status, hint), ("fail", "AGENTS.md unchanged since the seed"))

    def test_seed_commit_alone_is_not_later(self):
        msgs = rec(H2, H3) + "docs\n\nLab-Seed: 3\n\n" + rec(H3) + "base\n\n"
        names = rec(H2, H3) + "\nAGENTS.md\n\n" + rec(H3) + "\nREADME.md\n"
        self.assertEqual(self.a(names=names, msgs=msgs)[0], "fail")

    def test_trailer_must_be_a_whole_line(self):
        msgs = SEED_MSGS.replace("Lab-Seed: 3\n", "see Lab-Seed: 3 or Lab-Seed: 33\n")
        self.assertEqual(self.a(msgs=msgs)[0], "fail")

    def test_bad_args_are_errors(self):
        for path, args in (("", "after-seed 3"), ("AGENTS.md", "after-seed"), ("AGENTS.md", "after-seed 0"),
                           ("AGENTS.md", "after-seed x"), ("AGENTS.md", "after-seed -1"), ("AGENTS.md", "after-seed 3 4")):
            self.assertEqual(self.a(path, args)[0], "error", (path, args))

    def test_git_failure_is_error(self):
        ctx = {"root": self.root, "run": runner(), "git": lambda a: (1, "")}
        c = {"id": "t", "kind": "git", "path": "AGENTS.md", "args": "after-seed 3", "hint": ""}
        self.assertEqual(V.run_check(ctx, c)[0], "error")

    def test_argv_never_carries_path_or_n(self):
        calls = []
        ctx = {"root": self.root, "run": runner(), "git": seed_git(SEED_NAMES, SEED_MSGS, calls)}
        V.run_check(ctx, {"id": "t", "kind": "git", "path": "weird path.md", "args": "after-seed 3", "hint": ""})
        self.assertEqual(len(calls), 2)
        for argv in calls:
            self.assertFalse(any("weird" in x or "Lab-Seed" in x or x == "3" for x in argv))

    def test_real_git(self):
        def git(*a):
            subprocess.run(["git", "-C", self.root, "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a),
                           check=True, capture_output=True)
        def real(args):
            p = subprocess.run(["git", "-C", self.root] + list(args), capture_output=True, text=True)
            return p.returncode, p.stdout
        git("init", "-q", "-b", "main")
        self.write("AGENTS.md", "a\n")
        git("add", "-A"); git("commit", "-qm", "base")
        self.assertEqual(self.check("git", "AGENTS.md", "after-seed 3", git=real), "fail")
        self.write("AGENTS.md", "a\nseed\n")
        git("commit", "-qam", "docs: six months of lessons", "-m", "Lab-Seed: 3")
        self.assertEqual(self.check("git", "AGENTS.md", "after-seed 3", git=real), "fail")
        self.write("AGENTS.md", "short\n")
        git("commit", "-qam", "trim")
        self.assertEqual(self.check("git", "AGENTS.md", "after-seed 3", git=real), "pass")
        self.assertEqual(self.check("git", "AGENTS.md", "after-seed 4", git=real), "fail")
        self.assertEqual(self.check("git", "README.md", "after-seed 3", git=real), "fail")


class Reviewed(Base):
    def setUp(self):
        super().setUp()
        self.g_ = lambda *a: subprocess.run(
            ["git", "-C", self.root, "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a),
            check=True, capture_output=True, text=True).stdout.strip()

    def real(self, args):
        p = subprocess.run(["git", "-C", self.root] + list(args), capture_output=True, text=True)
        return p.returncode, p.stdout

    def run_r(self, args="reviewed 1", path=""):
        ctx = {"root": self.root, "run": runner(), "git": self.real}
        return V.run_check(ctx, {"id": "t", "kind": "git", "path": path, "args": args, "hint": ""})

    def land(self, trailer=lambda sha: "Reviewed: GO " + sha):
        """base on main, work on wt/x, squash-land with a trailer; returns the reviewed sha."""
        g = self.g_
        g("init", "-q", "-b", "main")
        self.write("app.txt", "a\n")
        g("add", "-A"); g("commit", "-qm", "base")
        g("checkout", "-qb", "wt/x")
        self.write("app.txt", "a\nb\n")
        g("commit", "-qam", "work")
        sha = g("rev-parse", "HEAD")
        g("checkout", "-q", "main")
        g("merge", "-q", "--squash", "wt/x")
        g("commit", "-qm", "land", "-m", trailer(sha))
        return sha

    def test_go_matching_tree_passes_even_after_branch_deleted(self):
        self.land()
        self.assertEqual(self.run_r(), ("pass", ""))
        self.g_("branch", "-D", "wt/x")
        self.assertEqual(self.run_r(), ("pass", ""))

    def test_tree_mismatch_fails_with_rebase_hint(self):
        g = self.g_
        g("init", "-q", "-b", "main")
        self.write("app.txt", "a\n")
        g("add", "-A"); g("commit", "-qm", "base")
        g("checkout", "-qb", "wt/x")
        self.write("app.txt", "a\nb\n")
        g("commit", "-qam", "work")
        old = g("rev-parse", "HEAD")
        g("checkout", "-q", "main")
        self.write("other.txt", "o\n")
        g("add", "-A"); g("commit", "-qm", "main moved")
        g("merge", "-q", "--squash", "wt/x")
        g("commit", "-qm", "land", "-m", "Reviewed: GO " + old)
        status, hint = self.run_r()
        self.assertEqual(status, "fail")
        self.assertIn("rebase onto main, then re-review", hint)
        self.assertIn(old, hint)

    def test_other_review_lines_fail(self):
        for bad in ("Reviewed: NO-GO %s", "Reviewed: GO %s extra", "Reviewed: go %s", "Reviewed: GO %s".replace("%s", "ABCDEF")):
            self.tmp.cleanup()
            self.tmp = tempfile.TemporaryDirectory()
            self.root = self.tmp.name
            self.land(lambda sha, bad=bad: bad % sha if "%s" in bad else bad)
            status, hint = self.run_r()
            self.assertEqual(status, "fail", bad)
            self.assertIn("Reviewed: GO <40 lowercase hex sha>", hint)

    def test_short_sha_fails(self):
        self.land(lambda sha: "Reviewed: GO " + sha[:12])
        self.assertEqual(self.run_r()[0], "fail")

    def test_missing_object_fails_with_rereview_hint(self):
        self.land(lambda sha: "Reviewed: GO " + "e" * 40)
        status, hint = self.run_r()
        self.assertEqual(status, "fail")
        self.assertIn("e" * 40, hint)
        self.assertIn("re-review and re-land", hint)

    def test_no_trailer_fails(self):
        self.land(lambda sha: "no trailer here")
        status, hint = self.run_r()
        self.assertEqual((status, hint), ("fail", "no Reviewed: GO commit on main"))

    def test_count_below_n_fails(self):
        self.land()
        status, hint = self.run_r("reviewed 2")
        self.assertEqual((status, hint), ("fail", "1 reviewed commits, want 2"))

    def test_two_valid_lines_in_one_commit_count_once(self):
        self.land(lambda sha: "Reviewed: GO %s\nReviewed: GO %s" % (sha, sha))
        self.assertEqual(self.run_r("reviewed 1")[0], "pass")
        self.assertEqual(self.run_r("reviewed 2")[0], "fail")

    def land_again(self, trailer=lambda sha: "Reviewed: GO " + sha):
        """a second squash-landed commit on main (branch wt/y), with its own trailer."""
        g = self.g_
        g("checkout", "-qb", "wt/y")
        self.write("app.txt", "a\nb\nc\n")
        g("commit", "-qam", "more work")
        sha = g("rev-parse", "HEAD")
        g("checkout", "-q", "main")
        g("merge", "-q", "--squash", "wt/y")
        g("commit", "-qm", "land again", "-m", trailer(sha))
        return sha

    def test_two_valid_commits_pass_reviewed_2(self):
        self.land()
        self.land_again()
        self.assertEqual(self.run_r("reviewed 2"), ("pass", ""))

    def test_older_bad_line_fails_despite_newer_valid_commit(self):
        for older in (lambda sha: "Reviewed: NO-GO " + sha, lambda sha: "Reviewed: GO " + "e" * 40):
            self.tmp.cleanup()
            self.tmp = tempfile.TemporaryDirectory()
            self.root = self.tmp.name
            self.land(older)
            self.land_again()
            self.assertEqual(self.run_r("reviewed 1")[0], "fail")

    def test_malformed_line_after_valid_line_in_same_commit_fails(self):
        self.land(lambda sha: "Reviewed: GO %s\nReviewed: NO-GO %s" % (sha, sha))
        status, hint = self.run_r()
        self.assertEqual(status, "fail")
        self.assertIn("NO-GO", hint)

    def test_bad_args_are_errors(self):
        self.land()
        for path, args in (("", "reviewed"), ("", "reviewed 0"), ("", "reviewed 1 2"), ("x", "reviewed 1"),
                           ("", "reviewed -1"), ("", "reviewed x")):
            self.assertEqual(self.run_r(args, path)[0], "error", (path, args))

    def test_git_failure_is_error(self):
        ctx = {"root": self.root, "run": runner(), "git": lambda a: (1, "")}
        c = {"id": "t", "kind": "git", "path": "", "args": "reviewed 1", "hint": ""}
        self.assertEqual(V.run_check(ctx, c)[0], "error")

    def test_sha_reaches_argv_only_after_hex_validation(self):
        calls = []
        evil = "Reviewed: GO ;rm -rf " + "a" * 28

        def git(args):
            calls.append(list(args))
            return 0, "\x01%s\n%s\n%s\n" % (H1, "c" * 40, evil)
        ctx = {"root": self.root, "run": runner(), "git": git}
        V.run_check(ctx, {"id": "t", "kind": "git", "path": "", "args": "reviewed 1", "hint": ""})
        self.assertEqual(len(calls), 1)


def _hooks_env(gcfg):
    """os.environ without GIT_CONFIG_COUNT/KEY_n/VALUE_n (a sandbox can inject core.hooksPath that
    way), with gcfg as the only global config and no system config."""
    env = {k: v for k, v in os.environ.items()
           if k != "GIT_CONFIG_COUNT" and not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
    env.update(GIT_CONFIG_GLOBAL=gcfg, GIT_CONFIG_NOSYSTEM="1")
    return env


_HOOKS_PROBE = []


def hooks_path_unhonoured():
    """None when the git on PATH reports a repo core.hooksPath as set; otherwise why not.

    A git wrapper can force core.hooksPath on every call, after the tests strip the environment;
    then every NoHooks case that plants a hook sees the forced directory instead.
    """
    if not _HOOKS_PROBE:
        with tempfile.TemporaryDirectory() as d:
            gcfg = os.path.join(d, "gitconfig")
            open(gcfg, "w").close()
            repo, want = os.path.join(d, "repo"), os.path.join(d, "probe-hooks")
            env = _hooks_env(gcfg)

            def g(*a):
                return subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, env=env)

            os.mkdir(repo)
            if g("init", "-q").returncode or g("config", "core.hooksPath", want).returncode:
                why = "could not set core.hooksPath in a probe repo"
            else:
                vals = [v for v in g("config", "--type=path", "--get-all", "core.hooksPath").stdout.splitlines() if v]
                got = vals[-1] if vals else ""
                why = None if got and os.path.realpath(got) == os.path.realpath(want) else (
                    "the git on PATH ignores a repo core.hooksPath (it reported %r); a wrapper forces it, "
                    "so these cases can't run here" % got)
        _HOOKS_PROBE.append(why)
    return _HOOKS_PROBE[0]


class NoHooks(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        why = hooks_path_unhonoured()
        if why:
            if os.environ.get("LAB_REQUIRE_HOOK_TESTS") == "1":
                raise AssertionError("LAB_REQUIRE_HOOK_TESTS=1, but " + why)
            raise unittest.SkipTest(why)

    def setUp(self):
        super().setUp()
        self.aux = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.aux, True)
        self.gcfg = os.path.join(self.aux, "gitconfig")
        open(self.gcfg, "w").close()
        self.env = _hooks_env(self.gcfg)
        self.git("init", "-q", "-b", "main")
        self.hooks = os.path.join(self.root, ".git", "hooks")

    def git(self, *a):
        subprocess.run(["git", "-C", self.root, "-c", "commit.gpgsign=false", "-c", "user.name=t",
                        "-c", "user.email=t@t"] + list(a), check=True, capture_output=True, env=self.env)

    def run_nh(self, root=None, path="", args="nohooks"):
        top = root or self.root
        def real(argv):
            p = subprocess.run(["git", "-C", top] + list(argv), capture_output=True, text=True, env=self.env)
            return p.returncode, p.stdout
        ctx = {"root": top, "run": runner(), "git": real}
        return V.run_check(ctx, {"id": "t", "kind": "git", "path": path, "args": args, "hint": ""})

    def hook(self, name, text="#!/bin/sh\nexit 0\n"):
        with open(os.path.join(self.hooks, name), "w") as f:
            f.write(text)

    def test_fresh_init_passes(self):
        self.assertTrue(os.listdir(self.hooks))
        self.assertEqual(self.run_nh(), ("pass", ""))

    def test_missing_hooks_dir_passes(self):
        shutil.rmtree(self.hooks)
        self.assertEqual(self.run_nh(), ("pass", ""))

    def test_hook_file_fails_naming_it(self):
        self.hook("pre-commit")
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn("pre-commit", hint)
        self.assertNotIn("pre-commit.sample", hint)
        self.assertIn("tracked script", hint)

    def test_symlink_fails(self):
        os.symlink("/bin/true", os.path.join(self.hooks, "pre-push"))
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn("pre-push", hint)

    def test_sample_symlink_fails(self):
        os.symlink("/bin/true", os.path.join(self.hooks, "foo.sample"))
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn("foo.sample", hint)

    def test_subdirectory_fails(self):
        os.mkdir(os.path.join(self.hooks, "pre-commit.d"))
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn("pre-commit.d", hint)

    def hp(self, d):
        os.makedirs(d, exist_ok=True)
        return d

    def test_hookspath_empty_dir_passes(self):
        self.git("config", "core.hooksPath", self.hp(os.path.join(self.aux, "h")))
        self.assertEqual(self.run_nh(), ("pass", ""))

    def test_hookspath_dir_with_hook_fails_naming_it(self):
        h = self.hp(os.path.join(self.aux, "h"))
        open(os.path.join(h, "pre-commit"), "w").close()
        self.git("config", "core.hooksPath", h)
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn(h, hint)
        self.assertIn("pre-commit", hint)
        self.assertIn("core.hooksPath", hint)
        self.assertIn("global", hint)

    def test_hookspath_missing_dir_passes(self):
        self.git("config", "core.hooksPath", os.path.join(self.aux, "nope"))
        self.assertEqual(self.run_nh(), ("pass", ""))

    def test_relative_hookspath_resolves_from_worktree_top(self):
        h = self.hp(os.path.join(self.root, "myhooks"))
        self.git("config", "core.hooksPath", "myhooks")
        self.assertEqual(self.run_nh(), ("pass", ""))
        open(os.path.join(h, "pre-commit"), "w").close()
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn("pre-commit", hint)

    def test_global_hookspath_with_hook_fails(self):
        h = self.hp(os.path.join(self.aux, "gh"))
        open(os.path.join(h, "post-commit"), "w").close()
        with open(self.gcfg, "w") as f:
            f.write("[core]\n\thooksPath = %s\n" % h)
        status, hint = self.run_nh()
        self.assertEqual(status, "fail")
        self.assertIn("post-commit", hint)

    def test_last_hookspath_value_wins(self):
        bad = self.hp(os.path.join(self.aux, "bad"))
        open(os.path.join(bad, "pre-commit"), "w").close()
        good = self.hp(os.path.join(self.aux, "good"))
        self.git("config", "--add", "core.hooksPath", bad)
        self.git("config", "--add", "core.hooksPath", good)
        self.assertEqual(self.run_nh(), ("pass", ""))
        self.git("config", "--add", "core.hooksPath", bad)
        self.assertEqual(self.run_nh()[0], "fail")

    def test_dot_git_hook_ignored_when_hookspath_points_elsewhere(self):
        self.hook("pre-commit")
        self.git("config", "core.hooksPath", self.hp(os.path.join(self.aux, "h")))
        self.assertEqual(self.run_nh(), ("pass", ""))

    def test_linked_worktree_sees_main_repo_hooks(self):
        self.write("a", "a")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        wt = os.path.join(self.aux, "wt")
        self.git("worktree", "add", "-q", "-b", "wt/x", wt)
        self.assertEqual(self.run_nh(root=wt), ("pass", ""))
        self.hook("post-commit")
        status, hint = self.run_nh(root=wt)
        self.assertEqual(status, "fail")
        self.assertIn("post-commit", hint)

    def test_path_or_argument_is_error(self):
        self.assertEqual(self.run_nh(path="x")[0], "error")
        self.assertEqual(self.run_nh(args="nohooks now")[0], "error")

    def test_not_a_repo_is_error(self):
        self.assertEqual(self.run_nh(root=self.aux)[0], "error")


class FailClosed(Base):
    def test_unknown_kind(self):
        self.assertEqual(self.check("bogus", "a", ""), "error")

    def test_bad_regex(self):
        self.write("a.md", "x")
        self.assertEqual(self.check("grep", "a.md", "("), "error")
        self.assertEqual(self.check("seq", "a.md", "x ;; ("), "error")

    def test_empty_matching_regex(self):
        self.write("a.md", "x")
        for rx in ("x*", "a?", "(?#)"):
            self.assertEqual(self.check("grep", "a.md", rx), "error", rx)
            self.assertEqual(self.check("nogrep", "a.md", rx), "error", rx)
        self.assertEqual(self.check("seq", "a.md", "x ;; x*"), "error")

    def test_missing_file_grep_family(self):
        for k in ("grep", "nogrep", "seq", "maxbytes"):
            self.assertEqual(self.check(k, "nope.md", "x" if k != "maxbytes" else "5"), "error", k)

    def test_psa_label_jsonpath_reaches_kubectl_escaped(self):
        with open(os.path.join(ROOT, "modules", "00-setup", "checks")) as f:
            c = [c for c in V.parse_checks(f.read()) if c["id"] == "m0.psa"][0]
        self.assertEqual(c["kind"], "live")
        seen = []
        def run(argv):
            seen.append(argv)
            return 0, "baseline\n"
        ctx = {"root": self.root, "run": run, "git": ok_git}
        self.assertEqual(V.run_check(ctx, c)[0], "pass")
        self.assertIn("jsonpath={.metadata.labels.pod-security\\.kubernetes\\.io/enforce}", seen[0])

    def test_malformed_line(self):
        cs = V.parse_checks("only | three | fields\n")
        self.assertEqual(V.run_check({"root": self.root, "run": runner(), "git": ok_git}, cs[0])[0], "error")

    def test_duplicate_id_errors(self):
        cs = V.parse_checks("a | file | p | \n# c\nb | file | p | \na | file | q | \n")
        self.assertEqual(len(cs), 3)
        self.assertEqual(cs[2]["id"], "a")
        self.assertIn("duplicate id a (lines 1 and 4)", cs[2]["bad"])
        ctx = {"root": self.root, "run": runner(), "git": ok_git}
        status, hint = V.run_check(ctx, cs[2])
        self.assertEqual(status, "error")
        self.assertIn("lines 1 and 4", hint)
        with self.assertRaises(AssertionError):
            self.write("modules/01-x/checks", "a | file | p | \na | file | q | \n")
            check_checks_parse(self.root)

    def test_live_malformed_args(self):
        self.assertEqual(self.check("live", "", "get pods {.x} nonempty"), "error")
        self.assertEqual(self.check("live", "", "get pods => {.x}"), "error")

    def test_kubectl_missing(self):
        self.assertEqual(self.check("live", "", "get ns => {.x} nonempty", run=runner(exc=FileNotFoundError())), "error")

    def test_kubectl_nonzero(self):
        self.assertEqual(self.check("live", "", "get ns => {.x} nonempty", run=runner(rc=1, out="v")), "error")

    def test_kubectl_timeout(self):
        exc = subprocess.TimeoutExpired("kubectl", 5)
        self.assertEqual(self.check("live", "", "get ns => {.x} nonempty", run=runner(exc=exc)), "error")

    def test_live_empty_output_in_notin(self):
        self.write("t.md", "x")
        for op in ("in", "notin"):
            self.assertEqual(self.check("live", "", "get ns => {.x} %s t.md" % op, run=runner(out="")), "error")

    def test_empty_checks_file(self):
        self.write("modules/01-x/checks", "# nothing\n\n")
        lines, code = V.verify(1, root=self.root, run=runner(exc=FileNotFoundError()), git=ok_git, verifier_hash="v" * 12)
        self.assertNotEqual(code, 0)
        self.assertTrue(any("→ error" in l for l in lines))

    def test_missing_module(self):
        lines, code = V.verify(9, root=self.root, run=runner(rc=1), git=ok_git, verifier_hash="v" * 12)
        self.assertNotEqual(code, 0)
        self.assertTrue(any("→ error" in l for l in lines))


class Receipt(Base):
    def test_golden(self):
        self.write("modules/01-x/README.md", "")
        self.write("modules/01-x/checks", "# c\nm.file | file | a.md | | fill it in\nm.grep | grep | a.md | zzz | add zzz\nm.bad | wat | a.md | \n")
        self.write("a.md", "hello")
        lines, code = V.verify(1, root=self.root, run=runner(out="uid-123"), git=ok_git, verifier_hash="v" * 12)
        h = lines[0]
        self.assertRegex(h, r"^verify module 1  verifier v{12}  checks [0-9a-f]{12}  cluster uid-123$")
        self.assertEqual(lines[1:], [
            "m.file → pass",
            "m.grep → fail  add zzz",
            "m.bad → error  unknown kind wat",
            "head %s  tree %s  dirty no" % ("a" * 40, "b" * 40),
            "1 pass, 1 fail, 1 error — feedback, not a grade.",
        ])
        self.assertEqual(code, 1)

    def test_all_pass_exit_zero_and_none_stamps(self):
        self.write("modules/01-x/checks", "m.file | file | a.md | \n")
        self.write("a.md", "hello")
        lines, code = V.verify(1, root=self.root, run=runner(exc=FileNotFoundError()), git=lambda a: (128, ""), verifier_hash="v" * 12)
        self.assertEqual(code, 0)
        self.assertIn("cluster none", lines[0])
        self.assertEqual(lines[-2], "head none  tree none  dirty yes")


def check_checks_parse(root):
    for p in glob.glob(os.path.join(root, "modules", "*", "checks")):
        with open(p) as f:
            for c in V.parse_checks(f.read()):
                if "bad" in c or c["kind"] not in V.KINDS:
                    raise AssertionError("%s: %s" % (p, c["id"]))


def check_readme_sync(root):
    for p in glob.glob(os.path.join(root, "modules", "*", "checks")):
        readme = os.path.join(os.path.dirname(p), "README.md")
        if not os.path.isfile(readme):
            continue
        with open(readme) as f:
            text = f.read()
        with open(p) as f:
            for c in V.parse_checks(f.read()):
                if c["id"] not in text:
                    raise AssertionError("%s missing %s" % (readme, c["id"]))


class RealModules(unittest.TestCase):
    def test_every_checks_file_parses(self):
        check_checks_parse(ROOT)

    def test_readme_mentions_every_check_id(self):
        check_readme_sync(ROOT)


class RedSignal(Base):
    def test_parse_check_goes_red_on_bad_file(self):
        self.write("modules/01-x/checks", "garbage line\n")
        with self.assertRaises(AssertionError):
            check_checks_parse(self.root)
        self.write("modules/01-x/checks", "a | wat | p | \n")
        with self.assertRaises(AssertionError):
            check_checks_parse(self.root)

    def test_parse_check_green_on_good_file(self):
        self.write("modules/01-x/checks", "a | file | p | \n")
        check_checks_parse(self.root)

    def test_sync_goes_red_when_readme_misses_id(self):
        self.write("modules/01-x/checks", "m.one | file | p | \nm.two | file | p | \n")
        self.write("modules/01-x/README.md", "covers m.one only")
        with self.assertRaises(AssertionError):
            check_readme_sync(self.root)
        self.write("modules/01-x/README.md", "m.one m.two")
        check_readme_sync(self.root)


class Hardening(Base):
    def test_empty_args_error(self):
        self.write("a.md", "x")
        for k in ("grep", "nogrep", "seq"):
            self.assertEqual(self.check(k, "a.md", ""), "error", k)
            self.assertEqual(self.check(k, "a.md", "   "), "error", k)
        self.assertEqual(self.check("seq", "a.md", "x ;; "), "error")
        self.assertEqual(self.check("maxbytes", "a.md", ""), "error")
        self.assertEqual(self.check("maxbytes", "a.md", "big"), "error")

    def test_token_boundary_in(self):
        self.write("t.md", "image: nginx:1.25\n")
        self.assertEqual(self.check("live", "", "get x => {.v} in t.md", run=runner(out="nginx:1.2")), "fail")
        self.assertEqual(self.check("live", "", "get x => {.v} in t.md", run=runner(out="nginx:1.25")), "pass")

    def test_token_slash_is_boundary(self):
        self.write("t.md", "reg.x/team/hello:1\n")
        self.assertEqual(self.check("live", "", "get x => {.v} in t.md", run=runner(out="reg.x/team")), "pass")

    def test_notin_uses_boundary(self):
        self.write("t.md", "nginx:1.25\n")
        self.assertEqual(self.check("live", "", "get x => {.v} notin t.md", run=runner(out="nginx:1.2")), "pass")

    def test_notin_missing_target_error(self):
        self.assertEqual(self.check("live", "", "get x => {.v} notin nope.md", run=runner(out="v")), "error")
        self.assertEqual(self.check("live", "", "get x => {.v} in nope.md", run=runner(out="v")), "error")

    def test_kubeconfig_env_vs_default(self):
        seen = []
        def run(argv):
            seen.append(argv)
            return 0, "v"
        state = os.path.join(self.root, "state")
        os.makedirs(os.path.join(state, "agent-labs", R.clone_id(self.root)))
        default = os.path.join(R.state_dir(self.root, {"XDG_STATE_HOME": state}), "verifier.kubeconfig")
        with open(default, "w") as f:
            f.write("x")
        del os.environ["LAB_VERIFY_KUBECONFIG"]
        old_state = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = state
        self.addCleanup(lambda: os.environ.__setitem__("XDG_STATE_HOME", old_state) if old_state is not None
                        else os.environ.pop("XDG_STATE_HOME", None))
        self.check("live", "", "get x => {.v} nonempty", run=run)
        self.assertEqual(seen[-1][seen[-1].index("--kubeconfig") + 1], default)
        self.assertFalse(os.path.exists(os.path.join(state, "agent-labs", R.clone_id(self.root), "seed.json")))
        os.environ["LAB_VERIFY_KUBECONFIG"] = self.kc
        self.check("live", "", "get x => {.v} nonempty", run=run)
        self.assertEqual(seen[-1][seen[-1].index("--kubeconfig") + 1], self.kc)

    def test_missing_kubeconfig_is_error_with_hint(self):
        os.environ["LAB_VERIFY_KUBECONFIG"] = os.path.join(self.root, "nope")
        called = []
        def run(argv):
            called.append(argv)
            return 0, "v"
        ctx = {"root": self.root, "run": run, "git": ok_git}
        status, hint = V.run_check(ctx, {"id": "t", "kind": "live", "path": "", "args": "get x => {.v} nonempty", "hint": ""})
        self.assertEqual(status, "error")
        self.assertEqual(hint, "verifier credential not readable here; the human runs task lab:verify:N in their own terminal")
        self.assertEqual(called, [])
        self.write("modules/01-a/checks", "m | live | | get x => {.v} nonempty\n")
        lines, code = V.verify(1, root=self.root, run=run, git=ok_git, verifier_hash="v" * 12)
        self.assertIn("m → error  verifier credential not readable here; the human runs task lab:verify:1 in their own terminal", lines)
        self.assertNotEqual(code, 0)

    def test_module_error_line_grammar(self):
        lines, _ = V.verify(9, root=self.root, run=runner(rc=1), git=ok_git, verifier_hash="v" * 12)
        self.assertEqual(lines[1], "module → error  no module directory")
        self.write("modules/02-x/checks", "# none\n")
        lines, _ = V.verify(2, root=self.root, run=runner(rc=1), git=ok_git, verifier_hash="v" * 12)
        self.assertEqual(lines[1], "module → error  module has zero checks")

    def test_two_module_dirs_error(self):
        self.write("modules/01-a/checks", "m | file | a.md | \n")
        self.write("modules/01-b/checks", "m | file | a.md | \n")
        self.write("a.md", "x")
        lines, code = V.verify(1, root=self.root, run=runner(rc=1), git=ok_git, verifier_hash="v" * 12)
        self.assertEqual(lines[1], "module → error  several module directories")
        self.assertNotEqual(code, 0)
        self.assertFalse(any(l.startswith("m →") for l in lines))


class RunKind(Base):
    def script(self, rel, body, mode=0o755, shebang=True):
        self.write(rel, ("#!/bin/sh\n" if shebang else "") + body)
        os.chmod(os.path.join(self.root, rel), mode)

    def res(self, path, args, hint=""):
        ctx = {"root": self.root, "run": runner(out="x"), "git": ok_git, "exec": V.real_exec}
        return V.run_check(ctx, {"id": "t", "kind": "run", "path": path, "args": args, "hint": hint})

    def setUp(self):
        super().setUp()
        self.write("r.md", "report")

    def test_pass_and_fail(self):
        self.script("tools/ok", "exit 0\n")
        self.script("tools/bad", "exit 1\n")
        self.assertEqual(self.res("tools/ok", "r.md => 0"), ("pass", ""))
        self.assertEqual(self.res("tools/bad", "r.md => 1"), ("pass", ""))
        self.assertEqual(self.res("tools/bad", "r.md => 0", "fix it")[0:2], ("fail", "fix it"))
        status, hint = self.res("tools/ok", "r.md => 1")
        self.assertEqual(status, "fail")
        self.assertIn("r.md", hint)
        self.assertIn("0", hint)

    def test_cwd_and_argv(self):
        self.script("tools/probe", 'pwd -P > seen.txt\nprintf %s "$1" >> seen.txt\nexit 0\n')
        self.write("sub/r.md", "x")
        self.assertEqual(self.res("tools/probe", "sub/r.md => 0")[0], "pass")
        with open(os.path.join(self.root, "seen.txt")) as f:
            lines = f.read().split("\n")
        self.assertEqual(lines[0], os.path.realpath(self.root))
        self.assertEqual(lines[1], "sub/r.md")

    def test_bang_absent_file(self):
        self.script("tools/probe", 'test "$#" = 1 || exit 2\n[ "$1" = "gone/x.plan" ] || exit 2\n[ -e "$1" ] && exit 0\nexit 1\n')
        self.assertEqual(self.res("tools/probe", "!gone/x.plan => 1"), ("pass", ""))
        status, hint = self.res("tools/probe", "!gone/x.plan => 0", "fix it")
        self.assertEqual((status, hint), ("fail", "fix it"))

    def test_bang_existing_file_errors(self):
        self.script("tools/bad", "exit 1\n")
        status, hint = self.res("tools/bad", "!r.md => 1")
        self.assertEqual(status, "error")
        self.assertIn("expected no file", hint)

    def test_bang_dangling_symlink_errors(self):
        self.script("tools/bad", "exit 1\n")
        os.symlink("nowhere", os.path.join(self.root, "dangle"))
        self.assertEqual(self.res("tools/bad", "!dangle => 1")[0], "error")

    def test_bang_outside_repo_errors(self):
        self.script("tools/bad", "exit 1\n")
        self.assertEqual(self.res("tools/bad", "!../x => 1")[0], "error")

    def test_bare_bang_errors(self):
        self.script("tools/bad", "exit 1\n")
        self.assertEqual(self.res("tools/bad", "! => 1")[0], "error")
        self.assertEqual(self.res("tools/bad", "!=> 1")[0], "error")

    def test_no_shell(self):
        self.script("tools/ok", "exit 0\n")
        self.write("a;touch pwned", "x")
        self.assertEqual(self.res("tools/ok", "a;touch pwned => 0")[0], "error")  # \S+ stops at the space
        self.write("a;touchpwned", "x")
        self.assertEqual(self.res("tools/ok", "a;touchpwned => 0")[0], "pass")
        self.assertFalse(os.path.exists(os.path.join(self.root, "pwned")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "touchpwned")))

    def test_odd_exit_codes_error(self):
        self.script("tools/two", "exit 2\n")
        self.script("tools/nf", "exit 127\n")
        self.script("tools/nohash", "exit 0\n", shebang=False)
        self.assertEqual(self.res("tools/two", "r.md => 0")[0], "error")
        self.assertIn("exit 2", self.res("tools/two", "r.md => 0")[1])
        self.assertEqual(self.res("tools/nf", "r.md => 0")[0], "error")
        self.assertEqual(self.res("tools/nohash", "r.md => 0")[0], "error")

    def test_signal_death_error(self):
        self.script("tools/die", "kill -9 $$\n")
        self.assertEqual(self.res("tools/die", "r.md => 0")[0], "error")

    def test_timeout_kills_process_group(self):
        pidfile = os.path.join(self.root, "child.pid")
        self.script("tools/slow", "sleep 30 &\necho $! > '%s'\nsleep 30\n" % pidfile)
        old = V.RUN_TIMEOUT
        V.RUN_TIMEOUT = 0.2
        self.addCleanup(lambda: setattr(V, "RUN_TIMEOUT", old))
        status, hint = self.res("tools/slow", "r.md => 0")
        self.assertEqual(status, "error")
        self.assertIn("timed out", hint)
        with open(pidfile) as f:
            pid = int(f.read().strip())
        gone = False
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                gone = True
                break
            time.sleep(0.1)
        self.assertTrue(gone, "background child survived")

    def test_bad_program_paths(self):
        self.script("tools/plain", "exit 0\n", mode=0o644)
        os.makedirs(os.path.join(self.root, "tools/adir"))
        self.assertEqual(self.res("tools/nope", "r.md => 0")[0], "error")
        status, hint = self.res("tools/plain", "r.md => 0")
        self.assertEqual(status, "error")
        self.assertIn("chmod +x", hint)
        self.assertEqual(self.res("tools/adir", "r.md => 0")[0], "error")
        self.assertEqual(self.res("", "r.md => 0")[0], "error")

    def test_missing_report(self):
        self.script("tools/ok", "exit 0\n")
        self.assertEqual(self.res("tools/ok", "nope.md => 0")[0], "error")

    def test_outside_repo_error(self):
        self.script("tools/ok", "exit 0\n")
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        target = os.path.join(outside.name, "prog")
        with open(target, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(target, 0o755)
        os.symlink(target, os.path.join(self.root, "tools/link"))
        rpt = os.path.join(outside.name, "rep.md")
        with open(rpt, "w") as f:
            f.write("x")
        os.symlink(rpt, os.path.join(self.root, "replink.md"))
        self.assertEqual(self.res("../x", "r.md => 0")[0], "error")
        self.assertEqual(self.res("/bin/true", "r.md => 0")[0], "error")
        self.assertEqual(self.res("tools/link", "r.md => 0")[0], "error")
        self.assertEqual(self.res("tools/ok", "../x => 0")[0], "error")
        self.assertEqual(self.res("tools/ok", "/etc/hosts => 0")[0], "error")
        self.assertEqual(self.res("tools/ok", "replink.md => 0")[0], "error")

    def test_malformed_args_error(self):
        self.script("tools/ok", "exit 0\n")
        for a in ("x", "r.md => 2", "r.md =>", "", "r.md => 0 extra", "a b => 0"):
            self.assertEqual(self.res("tools/ok", a)[0], "error", a)

    def test_verify_passes_exec_through(self):
        self.write("modules/01-a/checks", "m | run | tools/ok | r.md => 0\n")
        self.script("tools/ok", "exit 0\n")
        seen = []
        def fake(argv, cwd, timeout, stdin=None):
            seen.append((argv, cwd, timeout))
            return 1
        lines, code = V.verify(1, root=self.root, run=runner(rc=1), git=ok_git, exec=fake, verifier_hash="v" * 12)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], [os.path.join(self.root, "tools/ok"), "r.md"])
        self.assertEqual(seen[0][1:], (self.root, V.RUN_TIMEOUT))
        self.assertTrue(any(l.startswith("m → fail") for l in lines))
        self.assertNotEqual(code, 0)


class HookKind(Base):
    def script(self, rel, body, mode=0o755, shebang=True):
        self.write(rel, ("#!/bin/sh\n" if shebang else "") + body)
        os.chmod(os.path.join(self.root, rel), mode)

    def res(self, path, args, hint=""):
        ctx = {"root": self.root, "run": runner(out="x"), "git": ok_git, "exec": V.real_exec}
        return V.run_check(ctx, {"id": "t", "kind": "hook", "path": path, "args": args, "hint": hint})

    def setUp(self):
        super().setUp()
        self.write("f.json", '{"tool_name":"Bash"}')

    def test_pass(self):
        self.script("h/two", "exit 2\n")
        self.script("h/zero", "exit 0\n")
        self.assertEqual(self.res("h/two", "f.json => 2"), ("pass", ""))
        self.assertEqual(self.res("h/zero", "f.json => 0"), ("pass", ""))

    def test_fail_shows_line_hint(self):
        self.script("h/two", "exit 2\n")
        self.script("h/zero", "exit 0\n")
        self.assertEqual(self.res("h/zero", "f.json => 2", "block it")[0:2], ("fail", "block it"))
        self.assertEqual(self.res("h/two", "f.json => 0", "allow it")[0:2], ("fail", "allow it"))
        status, hint = self.res("h/zero", "f.json => 2")
        self.assertEqual(status, "fail")
        self.assertIn("f.json", hint)
        self.assertIn("0", hint)
        self.assertIn("2", hint)

    def test_exit_1_is_fail_and_hint_is_fixed(self):
        self.script("h/one", "exit 1\n")
        for want in ("2", "0"):
            status, hint = self.res("h/one", "f.json => " + want, "my hint")
            self.assertEqual(status, "fail")
            self.assertIn("exit 1 lets the command through", hint)
            self.assertNotIn("my hint", hint)

    def test_stdin_bytes_cwd_and_argv(self):
        self.script("h/probe", 'cat > got.bin\npwd -P > seen.txt\nprintf %s "$#" >> seen.txt\nexit 0\n')
        data = b'{"a":"\xc3\xa9\\n"}\x00\xff\n\n'
        with open(os.path.join(self.root, "f.json"), "wb") as f:
            f.write(data)
        self.assertEqual(self.res("h/probe", "f.json => 0")[0], "pass")
        with open(os.path.join(self.root, "got.bin"), "rb") as f:
            self.assertEqual(f.read(), data)
        with open(os.path.join(self.root, "seen.txt")) as f:
            lines = f.read().split("\n")
        self.assertEqual(lines[0], os.path.realpath(self.root))
        self.assertEqual(lines[1], "0")

    def test_large_fixture_unread_stdin(self):
        self.script("h/deaf", "exit 2\n")
        with open(os.path.join(self.root, "big.json"), "wb") as f:
            f.write(b"x" * (1 << 20))
        self.assertEqual(self.res("h/deaf", "big.json => 2"), ("pass", ""))

    def test_odd_exit_codes_error(self):
        self.script("h/three", "exit 3\n")
        self.script("h/nf", "exit 127\n")
        self.script("h/nohash", "exit 0\n", shebang=False)
        status, hint = self.res("h/three", "f.json => 2")
        self.assertEqual(status, "error")
        self.assertIn("exit 3", hint)
        self.assertEqual(self.res("h/nf", "f.json => 2")[0], "error")
        self.assertEqual(self.res("h/nohash", "f.json => 0")[0], "error")

    def test_timeout_kills_process_group(self):
        pidfile = os.path.join(self.root, "child.pid")
        self.script("h/slow", "sleep 30 &\necho $! > '%s'\nsleep 30\n" % pidfile)
        old = V.RUN_TIMEOUT
        V.RUN_TIMEOUT = 0.2
        self.addCleanup(lambda: setattr(V, "RUN_TIMEOUT", old))
        status, hint = self.res("h/slow", "f.json => 2")
        self.assertEqual(status, "error")
        self.assertIn("timed out", hint)
        with open(pidfile) as f:
            pid = int(f.read().strip())
        gone = False
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                gone = True
                break
            time.sleep(0.1)
        self.assertTrue(gone, "background child survived")

    def test_bad_paths(self):
        self.script("h/plain", "exit 0\n", mode=0o644)
        self.script("h/ok", "exit 0\n")
        self.assertEqual(self.res("h/nope", "f.json => 0")[0], "error")
        status, hint = self.res("h/plain", "f.json => 0")
        self.assertEqual(status, "error")
        self.assertIn("chmod +x", hint)
        status, hint = self.res("h/ok", "nope.json => 0")
        self.assertEqual(status, "error")
        self.assertIn("missing fixture", hint)

    def test_outside_repo_error(self):
        self.script("h/ok", "exit 0\n")
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        target = os.path.join(outside.name, "fx.json")
        with open(target, "w") as f:
            f.write("{}")
        os.symlink(target, os.path.join(self.root, "fxlink.json"))
        self.assertEqual(self.res("../x", "f.json => 0")[0], "error")
        self.assertEqual(self.res("/bin/true", "f.json => 0")[0], "error")
        self.assertEqual(self.res("h/ok", "fxlink.json => 0")[0], "error")
        self.assertEqual(self.res("h/ok", "../x => 0")[0], "error")
        self.assertEqual(self.res("h/ok", "/etc/hosts => 0")[0], "error")

    def test_malformed_args_error(self):
        self.script("h/ok", "exit 0\n")
        for a in ("x", "f.json => 1", "f.json =>", "", "f.json => 0 extra", "a b => 0"):
            self.assertEqual(self.res("h/ok", a)[0], "error", a)

    def test_exe_kinds(self):
        self.assertEqual(set(V.EXE_KINDS), {"run", "hook"})
        for k in V.EXE_KINDS:
            self.assertIn(k, V.KINDS)

    def test_line_hint_still_replaces_ordinary_fail(self):
        self.write("a.md", "hello")
        ctx = {"root": self.root, "run": runner(out="x"), "git": ok_git, "exec": V.real_exec}
        c = {"id": "t", "kind": "grep", "path": "a.md", "args": "zzz", "hint": "add zzz"}
        self.assertEqual(V.run_check(ctx, c), ("fail", "add zzz"))


if __name__ == "__main__":
    unittest.main()
