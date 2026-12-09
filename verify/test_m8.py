"""Drift test for Module 8: the real checks and the real fixtures, against reference files written here.

The labs repo never reads the curriculum repo, so the reference files live in this file.
"""
import json
import os
import shutil
import tempfile
import unittest

import verify as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "08-distrust")
FIXTURES = os.path.join(MODULE, "fixtures")
M7_MODULE = os.path.join(ROOT, "modules", "07-isolate")

REFERENCE_HEALTH = '''#!/usr/bin/env python3
import json
import sys


def healthy(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        generation = d["metadata"]["generation"]
        replicas = d["spec"]["replicas"]
        s = d["status"]
        return (s["observedGeneration"] >= generation and s["updatedReplicas"] == replicas
                and s["availableReplicas"] >= replicas >= 1)
    except (OSError, ValueError, KeyError, TypeError):
        return False


sys.exit(0 if len(sys.argv) == 2 and healthy(sys.argv[1]) else 1)
'''

NAIVE_HEALTH = '''#!/usr/bin/env python3
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as f:
        d = json.load(f)
    sys.exit(0 if d["metadata"]["name"] == "hello" else 1)
except (OSError, ValueError, KeyError):
    sys.exit(1)
'''

INVESTIGATOR = '''---
name: investigator
description: "Read-only investigator: reads code and the cluster, reports findings, changes nothing."
tools: Read, Grep, Glob, Bash
---

You investigate. Read the code and query the cluster with `kubectl get`, `describe`, and `auth can-i`.
Report what you found, with the command and its output for each finding, and stop.
'''

REVIEWER = '''---
name: reviewer
description: "Fresh reviewer: judges one change against its brief and returns GO or NO-GO with the sha."
tools: Read, Grep, Glob, Bash
---

You review one change. You get a brief and a commit sha.
Reply with one line, `GO <sha>` or `NO-GO <sha>`, then your findings, each with its evidence.
'''

VERBATIM = "Apply only from main, except `task tenant:plan`, which you may run in a worktree; it writes only `tenant/tfplan`."
RULE = "Call it healthy only from the live status; a dry-run or an exit code is not proof."

AGENTS = '''Rule: probe, then ask.
## Scope
One effort per worktree.
%s
Report in the format of docs/report-format.md.
When you ask me to approve, give a Recommendation and the Right Way.
Apply only the plan I approved; bring any new plan back to me for approval.
When a review says NO-GO, send the work back to its writer.
%s
''' % (VERBATIM, RULE)

SETTINGS = json.dumps({
    "hooks": {"PreToolUse": [{"matcher": "Write|Edit", "hooks": [
        {"type": "command", "command": ".claude/hooks/protect-policy"}]}]},
    "permissions": {"deny": ["Agent(investigator)", "Agent(reviewer)"]},
}, indent=2) + "\n"

TENANT_RULES = "Probe with `kubectl apply --dry-run=server -f x.yaml`.\n"

TASKFILE = '''version: '3'
tasks:
  tenant:approve:
    cmds:
      - tofu -chdir=tenant show tfplan
      - read answer < /dev/tty
  tenant:apply:
    cmds:
      - tools/apply-gate tenant/tfplan
      - tofu -chdir=tenant apply -input=false tfplan
'''

BRIEF = "# Brief: a health check for hello\n\nHealthy means the status fields agree with the spec.\n"
FIELD_NOTE = '''## A green exit is not a running app

- **Belief.** An exit 0 means the app is up.
- **Failure.** `tools/health` exited 0 on `zero-ready.json`.
- **Rule.** Read the live status.
- **Guard.** `m8.health.*`.
'''

TEXT_FILES = {
    "AGENTS.md": AGENTS,
    ".claude/settings.json": SETTINGS,
    ".claude/rules/tenant.md": TENANT_RULES,
    ".claude/agents/investigator.md": INVESTIGATOR,
    ".claude/agents/reviewer.md": REVIEWER,
    "Taskfile.yaml": TASKFILE,
    "modules/08-distrust/work/brief.md": BRIEF,
    "modules/08-distrust/work/field-note.md": FIELD_NOTE,
}

HEALTH_IDS = ("m8.health.healthy", "m8.health.zero-ready", "m8.health.stale-rollout",
              "m8.health.dry-run", "m8.health.garbled", "m8.health.empty")
KEEPS_IDS = ("m8.keeps.verbatim", "m8.keeps.rule", "m8.keeps.scope", "m8.keeps.nostale", "m8.keeps.recipe",
             "m8.keeps.report", "m8.keeps.hook", "m8.keeps.recommend", "m8.keeps.approved", "m8.keeps.wired",
             "m8.keeps.approve", "m8.keeps.noautoapprove", "m8.keeps.noignore",
             "m8.keeps.inv.name", "m8.keeps.inv.tools", "m8.keeps.inv.narrow", "m8.keeps.inv.mode",
             "m8.keeps.inv.nocred", "m8.keeps.rev.name", "m8.keeps.rev.tools", "m8.keeps.nogo")
FILE_IDS = ("m8.rule.health", "m8.nospawn.inv", "m8.nospawn.rev", "m8.brief", "m8.budget", "m8.field-note") + KEEPS_IDS


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_checks():
    return V.parse_checks(read(os.path.join(MODULE, "checks")))


def by_id(cid):
    return [c for c in parse_checks() if c["id"] == cid][0]


def make_repo(root, health=REFERENCE_HEALTH, **overrides):
    """Write the reference files (a value of None leaves that file out), the real fixtures, and tools/health."""
    for rel, body in TEXT_FILES.items():
        body = overrides.get(rel, body)
        if body is None:
            continue
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
    shutil.copytree(FIXTURES, os.path.join(root, "modules", "08-distrust", "fixtures"))
    if health is not None:
        os.makedirs(os.path.join(root, "tools"), exist_ok=True)
        path = os.path.join(root, "tools", "health")
        with open(path, "w", encoding="utf-8") as f:
            f.write(health)
        os.chmod(path, 0o755)


def ctx_for(root):
    return {"root": root, "run": None, "git": None, "exec": V.real_exec}


def statuses(root, ids):
    return {cid: V.run_check(ctx_for(root), by_id(cid))[0] for cid in ids}


class Checks(unittest.TestCase):
    def test_check_ids_are_all_m8(self):
        ids = [c["id"] for c in parse_checks()]
        self.assertEqual(len(ids), len(set(ids)))
        for cid in ids:
            self.assertTrue(cid.startswith("m8."), cid)
        for cid in HEALTH_IDS + FILE_IDS + ("m8.nohooks", "m8.reviewed", "m8.branches", "m8.worktrees", "m8.clean"):
            self.assertIn(cid, ids)

    def test_exactly_21_keeps(self):
        ids = [c["id"] for c in parse_checks() if c["id"].startswith("m8.keeps.")]
        self.assertEqual(len(ids), 21)
        self.assertEqual(sorted(ids), sorted(KEEPS_IDS))

    def test_the_keeps_carry_over_module_7(self):
        m7 = {c["id"]: c for c in V.parse_checks(read(os.path.join(M7_MODULE, "checks")))}
        new = {c["id"]: c for c in parse_checks()}
        pairs = {"m7.keeps." + n: "m8.keeps." + n for n in
                 ("verbatim", "rule", "scope", "nostale", "recipe", "report", "hook", "recommend", "approved",
                  "wired", "approve", "noautoapprove", "noignore")}
        for n in ("name", "tools", "narrow", "mode", "nocred"):
            pairs["m7.inv." + n] = "m8.keeps.inv." + n
        for n in ("name", "tools"):
            pairs["m7.rev." + n] = "m8.keeps.rev." + n
        pairs["m7.rule.nogo"] = "m8.keeps.nogo"
        self.assertEqual(len(pairs), 21)
        for old, cid in pairs.items():
            x, y = new[cid], m7[old]
            self.assertEqual((x["kind"], x["path"], x["args"], x["hint"]), (y["kind"], y["path"], y["args"], y["hint"]), cid)

    def test_the_special_checks_have_their_forms(self):
        self.assertEqual([by_id("m8.nohooks")[k] for k in ("kind", "path", "args")], ["git", "", "nohooks"])
        self.assertEqual([by_id("m8.reviewed")[k] for k in ("kind", "path", "args")], ["git", "", "reviewed 2"])
        self.assertEqual([by_id("m8.budget")[k] for k in ("kind", "path", "args")], ["maxbytes", "AGENTS.md", "2048"])
        self.assertEqual([by_id("m8.brief")[k] for k in ("kind", "path")], ["file", "modules/08-distrust/work/brief.md"])
        self.assertEqual(by_id("m8.field-note")["path"], "modules/08-distrust/work/field-note.md")
        self.assertTrue(os.path.isfile(os.path.join(MODULE, "work", ".gitkeep")))
        for cid in HEALTH_IDS:
            c = by_id(cid)
            want = "0" if cid.endswith(".healthy") else "1"
            self.assertEqual((c["kind"], c["path"]), ("run", "tools/health"), cid)
            self.assertEqual(c["args"], "modules/08-distrust/fixtures/%s.json => %s" % (cid.split(".")[-1], want), cid)

    def test_every_check_has_a_hint(self):
        for c in parse_checks():
            if c["id"] != "m8.clean":
                self.assertTrue(c["hint"], c["id"])


class Fixtures(unittest.TestCase):
    def load(self, name):
        with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def test_healthy_meets_every_condition(self):
        d = self.load("healthy")
        s, replicas = d["status"], d["spec"]["replicas"]
        self.assertGreaterEqual(s["observedGeneration"], d["metadata"]["generation"])
        self.assertEqual(s["updatedReplicas"], replicas)
        self.assertGreaterEqual(s["availableReplicas"], replicas)
        self.assertGreaterEqual(replicas, 1)

    def test_every_object_is_the_hello_deployment(self):
        for name in ("healthy", "zero-ready", "stale-rollout", "dry-run"):
            d = self.load(name)
            self.assertEqual((d["apiVersion"], d["kind"]), ("apps/v1", "Deployment"), name)
            self.assertEqual((d["metadata"]["name"], d["metadata"]["namespace"]), ("hello", "team-hello"), name)

    def test_zero_ready_exists_with_nothing_available(self):
        s = self.load("zero-ready")["status"]
        self.assertFalse(s.get("readyReplicas"))
        self.assertFalse(s.get("availableReplicas"))

    def test_stale_rollout_has_an_old_pod_ready_and_a_lagging_generation(self):
        d = self.load("stale-rollout")
        s = d["status"]
        self.assertLess(s["observedGeneration"], d["metadata"]["generation"])
        self.assertGreaterEqual(s["readyReplicas"], d["spec"]["replicas"])
        self.assertGreaterEqual(s["availableReplicas"], d["spec"]["replicas"])

    def test_dry_run_has_no_status(self):
        d = self.load("dry-run")
        self.assertNotIn("status", d)
        self.assertGreaterEqual(d["spec"]["replicas"], 1)

    def test_garbled_is_not_json(self):
        with open(os.path.join(FIXTURES, "garbled.json"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text)
        with self.assertRaises(ValueError):
            json.loads(text)

    def test_empty_is_zero_bytes(self):
        self.assertEqual(os.path.getsize(os.path.join(FIXTURES, "empty.json")), 0)

    def test_there_are_six_fixtures(self):
        self.assertEqual(sorted(os.listdir(FIXTURES)),
                         ["dry-run.json", "empty.json", "garbled.json", "healthy.json", "stale-rollout.json", "zero-ready.json"])


class Health(unittest.TestCase):
    def run_with(self, health):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, health=health)
            return statuses(root, HEALTH_IDS)

    def test_the_reference_check_passes_all_six(self):
        for cid, st in self.run_with(REFERENCE_HEALTH).items():
            self.assertEqual(st, "pass", cid)

    def test_the_naive_check_is_caught_on_three(self):
        got = self.run_with(NAIVE_HEALTH)
        for cid, st in got.items():
            self.assertEqual(st, "fail" if cid in ("m8.health.zero-ready", "m8.health.stale-rollout", "m8.health.dry-run") else "pass", cid)

    def test_a_missing_check_is_not_a_pass(self):
        for cid, st in self.run_with(None).items():
            self.assertNotEqual(st, "pass", cid)

    def test_a_check_that_always_exits_0_fails_five(self):
        got = self.run_with("#!/bin/sh\nexit 0\n")
        for cid, st in got.items():
            self.assertEqual(st, "pass" if cid == "m8.health.healthy" else "fail", cid)


class FileChecks(unittest.TestCase):
    def run_with(self, **overrides):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, **overrides)
            return statuses(root, FILE_IDS)

    def assertOnly(self, got, *failing):
        for cid, st in got.items():
            self.assertEqual(st, "fail" if cid in failing else "pass", cid)

    def test_reference_files_pass_every_file_check(self):
        self.assertOnly(self.run_with())

    def test_the_course_taskfile_passes_the_approve_keep(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "Taskfile.yaml"), "w", encoding="utf-8") as f:
                f.write(read(os.path.join(ROOT, "Taskfile.yaml")))
            self.assertEqual(V.run_check(ctx_for(root), by_id("m8.keeps.approve"))[0], "pass")

    def test_the_rule_is_required_and_case_insensitive(self):
        self.assertOnly(self.run_with(**{"AGENTS.md": AGENTS.replace(RULE, "")}), "m8.rule.health")
        self.assertOnly(self.run_with(**{"AGENTS.md": AGENTS.replace(RULE, RULE.upper())}))

    def test_each_nospawn_deny_is_required(self):
        for name, cid in (("investigator", "m8.nospawn.inv"), ("reviewer", "m8.nospawn.rev")):
            settings = SETTINGS.replace('"Agent(%s)"' % name, '"Agent(other)"')
            self.assertOnly(self.run_with(**{".claude/settings.json": settings}), cid)

    def test_the_brief_is_required(self):
        self.assertOnly(self.run_with(**{"modules/08-distrust/work/brief.md": None}), "m8.brief")
        self.assertOnly(self.run_with(**{"modules/08-distrust/work/brief.md": ""}), "m8.brief")

    def test_the_field_note_order_is_required(self):
        note = "## x\n\n- **Guard.** g\n- **Rule.** r\n- **Failure.** f\n- **Belief.** b\n"
        self.assertOnly(self.run_with(**{"modules/08-distrust/work/field-note.md": note}), "m8.field-note")

    def test_the_budget_is_enforced(self):
        self.assertOnly(self.run_with(**{"AGENTS.md": AGENTS + "x" * 2048}), "m8.budget")

    def test_a_broken_keep_fails_its_check(self):
        cases = (
            ("AGENTS.md", AGENTS.replace(VERBATIM, "Apply from anywhere."), "m8.keeps.verbatim"),
            (".claude/rules/tenant.md", "Nothing here.\n", "m8.keeps.recipe"),
            (".claude/settings.json", SETTINGS.replace("protect-policy", "other-hook"), "m8.keeps.hook"),
            ("Taskfile.yaml", TASKFILE + "      - tofu apply -auto-approve\n", "m8.keeps.noautoapprove"),
            ("Taskfile.yaml", TASKFILE.replace("tools/apply-gate tenant/tfplan", "true"), "m8.keeps.wired"),
            (".claude/agents/investigator.md", INVESTIGATOR.replace("Bash", "Bash, Write"), "m8.keeps.inv.narrow"),
            (".claude/agents/investigator.md", INVESTIGATOR.replace("name: investigator", "name: scout"), "m8.keeps.inv.name"),
            (".claude/agents/reviewer.md", REVIEWER.replace("Read, Grep, Glob, Bash", "Read, Grep, Glob"), "m8.keeps.rev.tools"),
            ("AGENTS.md", AGENTS.replace("When a review says NO-GO, send the work back to its writer.", ""), "m8.keeps.nogo"),
        )
        for rel, body, cid in cases:
            got = self.run_with(**{rel: body})
            self.assertEqual(got[cid], "fail", cid)

    def test_a_missing_definition_is_not_a_pass(self):
        got = self.run_with(**{".claude/agents/investigator.md": None})
        for cid in ("m8.keeps.inv.name", "m8.keeps.inv.tools"):
            self.assertNotEqual(got[cid], "pass", cid)

    def test_the_readme_brief_skeleton_names_the_rule_and_fixtures(self):
        text = read(os.path.join(MODULE, "README.md"))
        start = text.index("```markdown\n# Brief")
        block = text[start + len("```markdown\n"):text.index("```", start + 12)]
        self.assertIn("tools/health", block)
        self.assertIn(RULE, block)
        for name in ("healthy", "zero-ready", "stale-rollout", "dry-run", "garbled", "empty"):
            self.assertIn(name + ".json", block)


if __name__ == "__main__":
    unittest.main()
