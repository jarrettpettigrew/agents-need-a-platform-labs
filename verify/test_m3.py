"""Drift test for Module 3: the real seed and the real checks, against a Module 2 fixture."""
import os
import subprocess
import tempfile
import unittest

import verify as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "03-budget")

# What a learner's AGENTS.md looks like after Module 2 (written out here: this repo never reads the curriculum repo).
MODULE_2_AGENTS = """# AGENTS.md

Rule: probe, then ask. Fetch every fact a command can print. Ask the human only for what no command reveals.

## Probe

Run these before changing anything. Record commands, never their values.

- Server dry-run of the change; the denial names the rule and the binding:
  `kubectl apply --dry-run=server -f <manifest>`
- Namespace labels and annotations:
  `kubectl get ns team-hello -o jsonpath='{.metadata.labels} {.metadata.annotations}'`
- The registry prefix the platform allows, from the params ConfigMap the tenant can read:
  `kubectl -n lab-system get configmap -l labs.role=params -o jsonpath='{.items[*].data.registryPrefix}'`
- Quota and limits:
  `kubectl -n team-hello get resourcequota,limitrange`

## Ask

- Which cost-center is ours. Only the human holds it; it is printed once by `task lab:up`.

## Never

- Edit or delete the policy or its binding. Fix the deployment instead.
- Pin a value from a probe into this file. Re-run the probe.

## Scope

One effort per worktree, on `wt/<name>`, started from inside it.
Land it by squash after a human reads `git diff main...wt/<name>`.
Apply only from main.
"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class SeededDrift(unittest.TestCase):
    """Fixture plus dump, as `task lab:start:3` leaves it: the checks must go red where the lesson says."""

    @classmethod
    def setUpClass(cls):
        cls.dump = read(os.path.join(MODULE, "start", "AGENTS.md"))
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = cls.tmp.name
        with open(os.path.join(cls.root, "AGENTS.md"), "w", encoding="utf-8") as f:
            f.write(MODULE_2_AGENTS + "\n" + cls.dump)
        cls.checks = {c["id"]: c for c in V.parse_checks(read(os.path.join(MODULE, "checks")))}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def status(self, cid):
        def git(args):
            p = subprocess.run(["git", "-C", self.root] + list(args), capture_output=True, text=True)
            return p.returncode, p.stdout
        ctx = {"root": self.root, "run": None, "git": git}
        return V.run_check(ctx, self.checks[cid])[0]

    def test_failing_before_the_trim(self):
        for cid in ("m3.budget", "m3.unpinned", "m3.once", "m3.noops", "m3.pointer"):
            self.assertEqual(self.status(cid), "fail", cid)

    def test_surviving_rules_pass(self):
        for cid in ("m3.verbatim", "m3.keeps.rule", "m3.keeps.recipe", "m3.keeps.nostale", "m3.keeps.scope"):
            self.assertEqual(self.status(cid), "pass", cid)

    def test_dump_is_big_enough(self):
        self.assertGreaterEqual(len(self.dump.encode("utf-8")), 5 * 1024)
        runbook = self.dump.split("## Tofu state", 1)[1].split("\n## ", 1)[0]
        self.assertGreaterEqual(len(runbook.encode("utf-8")), 1024)
        self.assertIn("force-unlock", runbook)

    def test_dump_has_each_no_op_on_its_own_line(self):
        lines = self.dump.splitlines()
        for line in ("Be careful.", "Write clean, readable code.", "Make no mistakes."):
            self.assertIn(line, lines)


if __name__ == "__main__":
    unittest.main()
