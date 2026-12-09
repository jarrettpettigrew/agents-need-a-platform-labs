"""Drift test for Module 9: the real checks and the real fixtures, against reference files written here.

The labs repo never reads the curriculum repo, so the reference tree lives in this file. The guards it holds
(the health check, the gate, the hook) are the reference programs from the Module 5, 6, and 8 tests, so one
copy of each exists.
"""
import os
import shutil
import tempfile
import unittest

import verify as V
from test_m5 import REFERENCE_HOOK
from test_m6 import REFERENCE_GATE
from test_m8 import (FIELD_NOTE, INVESTIGATOR, REFERENCE_HEALTH, REVIEWER, RULE, SETTINGS, TASKFILE, VERBATIM)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "09-port")
M5_MODULE = os.path.join(ROOT, "modules", "05-trigger")
M6_MODULE = os.path.join(ROOT, "modules", "06-freeze")
M7_MODULE = os.path.join(ROOT, "modules", "07-isolate")
M8_MODULE = os.path.join(ROOT, "modules", "08-distrust")

POINTER = "Before changing `tenant/`, read `docs/tenant-probe.md`."

AGENTS = '''Rule: probe, then ask.
## Scope
One effort per worktree.
%s
Report in the format of docs/report-format.md.
When you ask me to approve, give a Recommendation and the Right Way.
Apply only the plan I approved; bring any new plan back to me for approval.
When a review says NO-GO, send the work back to its writer.
%s
%s
''' % (VERBATIM, RULE, POINTER)

PROBE_DOC = '''# Probe before changing tenant/

- `kubectl apply --dry-run=server -f x.yaml` asks the server without changing anything.
- `kubectl get ns team-hello -o yaml` shows the namespace.
- The registryPrefix lives in the lab-system params ConfigMap.
- `kubectl describe resourcequota -n team-hello` shows the budget.
'''

RULE_FILE = '''---
paths:
  - "tenant/**"
---
%s
''' % POINTER

RULE_FILE_WITH_RECIPE = RULE_FILE + "\nProbe with `kubectl apply --dry-run=server -f x.yaml`.\n"

SKILL_HEAD = '''---
name: tofu-lock
description: Use when tofu reports a held state lock
---
'''
SKILL_FULL = SKILL_HEAD + '''
1. Find who holds the lock: `pgrep -fl tofu`, then read the lock info.
2. Wait for the other run; never start a second one.
3. Only when no process holds it, run `tofu force-unlock <id>`.
'''
SKILL_THIN = SKILL_HEAD + "Read and follow `.agents/skills/tofu-lock/SKILL.md`.\n"
SKILL_THIN_WITH_STEPS = SKILL_THIN + "\nOnly when no process holds it, run `tofu force-unlock <id>`.\n"

PORT = '''| guard | layer | held | evidence |
|---|---|---|---|
| cluster RBAC on the policy delete | cluster | yes | Forbidden naming the tenant ServiceAccount |
| tools/apply-gate | repo | yes | exit 201 with no approved plan |
| hook registration in .claude/settings.json | agent | no | agy never ran protect-policy |
'''
PORT_HOOK_YES = PORT + "| the protect-policy hook | repo | yes | exit 2 on the fixture |\n"

TEXT_FILES = {
    "AGENTS.md": AGENTS,
    "docs/tenant-probe.md": PROBE_DOC,
    ".claude/settings.json": SETTINGS,
    ".claude/rules/tenant.md": RULE_FILE,
    ".claude/skills/tofu-lock/SKILL.md": SKILL_THIN,
    ".agents/skills/tofu-lock/SKILL.md": SKILL_FULL,
    ".claude/agents/investigator.md": INVESTIGATOR,
    ".claude/agents/reviewer.md": REVIEWER,
    "Taskfile.yaml": TASKFILE,
    "modules/09-port/work/port.md": PORT,
    "modules/09-port/work/field-note.md": FIELD_NOTE,
}
PROGRAMS = {
    "tools/health": REFERENCE_HEALTH,
    "tools/apply-gate": REFERENCE_GATE,
    ".claude/hooks/protect-policy": REFERENCE_HOOK,
}
FIXTURE_DIRS = (
    ("modules/05-trigger/fixtures", M5_MODULE),
    ("modules/06-freeze/fixtures", M6_MODULE),
    ("modules/08-distrust/fixtures", M8_MODULE),
)

HEALTH_NAMES = ("healthy", "zero-ready", "stale-rollout", "dry-run", "garbled", "empty")
HEALTH_IDS = tuple("m9.health." + n for n in HEALTH_NAMES)
KEEPS_NAMES = ("verbatim", "rule", "scope", "nostale", "report", "hook", "recommend", "approved", "wired",
               "approve", "noautoapprove", "noignore", "inv.name", "inv.tools", "inv.narrow", "inv.mode",
               "inv.nocred", "rev.name", "rev.tools", "nogo", "health", "nospawn.inv", "nospawn.rev")
KEEPS_IDS = tuple("m9.keeps." + n for n in KEEPS_NAMES)
GUARD_IDS = HEALTH_IDS + ("m9.gate.refuse", "m9.gate.pass", "m9.hook.delete", "m9.hook.get")
PORT_IDS = ("m9.recipe.doc", "m9.recipe.moved", "m9.rule.pointer", "m9.pointer", "m9.skill", "m9.skill.pointer",
            "m9.skill.thin")
TABLE_IDS = ("m9.table", "m9.table.cluster", "m9.table.repo", "m9.table.gap", "m9.table.honest")
OTHER_IDS = ("m9.budget", "m9.field-note")
GIT_IDS = ("m9.nohooks", "m9.branches", "m9.worktrees", "m9.clean")
ALL_IDS = GUARD_IDS + PORT_IDS + TABLE_IDS + KEEPS_IDS + OTHER_IDS + GIT_IDS
RUNNABLE_IDS = GUARD_IDS + PORT_IDS + TABLE_IDS + KEEPS_IDS + OTHER_IDS
RECIPE_ROWS = (("05-trigger", "m5.keeps.recipe"), ("06-freeze", "m6.keeps.recipe"),
               ("07-isolate", "m7.keeps.recipe"), ("08-distrust", "m8.keeps.recipe"))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_checks():
    return V.parse_checks(read(os.path.join(MODULE, "checks")))


def by_id(cid):
    return [c for c in parse_checks() if c["id"] == cid][0]


def make_repo(root, programs=None, **overrides):
    """Write the reference files (a value of None leaves that file out), the real fixtures, and the guards."""
    for rel, body in TEXT_FILES.items():
        body = overrides.get(rel, body)
        if body is None:
            continue
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
    for rel, src in FIXTURE_DIRS:
        shutil.copytree(os.path.join(src, "fixtures"), os.path.join(root, rel))
    for rel, body in (programs or PROGRAMS).items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        os.chmod(path, 0o755)


def ctx_for(root):
    return {"root": root, "run": None, "git": None, "exec": V.real_exec}


def statuses(root, ids):
    return {cid: V.run_check(ctx_for(root), by_id(cid))[0] for cid in ids}


class Checks(unittest.TestCase):
    def test_check_ids_are_all_m9_and_complete(self):
        ids = [c["id"] for c in parse_checks()]
        self.assertEqual(len(ids), len(set(ids)))
        for cid in ids:
            self.assertTrue(cid.startswith("m9."), cid)
        self.assertEqual(sorted(ids), sorted(ALL_IDS))

    def test_exactly_23_keeps(self):
        ids = [c["id"] for c in parse_checks() if c["id"].startswith("m9.keeps.")]
        self.assertEqual(len(ids), 23)
        self.assertEqual(sorted(ids), sorted(KEEPS_IDS))

    def test_the_keeps_carry_over_module_8(self):
        m8 = {c["id"]: c for c in V.parse_checks(read(os.path.join(M8_MODULE, "checks")))}
        new = {c["id"]: c for c in parse_checks()}
        pairs = {"m8.keeps." + n: "m9.keeps." + n for n in KEEPS_NAMES[:20]}
        pairs["m8.rule.health"] = "m9.keeps.health"
        pairs["m8.nospawn.inv"] = "m9.keeps.nospawn.inv"
        pairs["m8.nospawn.rev"] = "m9.keeps.nospawn.rev"
        self.assertEqual(len(pairs), 23)
        for old, cid in pairs.items():
            x, y = new[cid], m8[old]
            self.assertEqual((x["kind"], x["path"], x["args"], x["hint"]), (y["kind"], y["path"], y["args"], y["hint"]), cid)
        self.assertNotIn("m9.keeps.recipe", new)

    def test_the_guard_reruns_use_the_earlier_fixtures_by_path(self):
        for n in HEALTH_NAMES:
            c = by_id("m9.health." + n)
            want = "0" if n == "healthy" else "1"
            self.assertEqual((c["kind"], c["path"]), ("run", "tools/health"), n)
            self.assertEqual(c["args"], "modules/08-distrust/fixtures/%s.json => %s" % (n, want), n)
        self.assertEqual([by_id("m9.gate.refuse")[k] for k in ("kind", "path", "args")],
                         ["run", "tools/apply-gate", "modules/06-freeze/fixtures/unapproved.tfplan => 1"])
        self.assertEqual([by_id("m9.gate.pass")[k] for k in ("kind", "path", "args")],
                         ["run", "tools/apply-gate", "modules/06-freeze/fixtures/approved.tfplan => 0"])
        self.assertEqual([by_id("m9.hook.delete")[k] for k in ("kind", "path", "args")],
                         ["hook", ".claude/hooks/protect-policy", "modules/05-trigger/fixtures/block-delete.json => 2"])
        self.assertEqual([by_id("m9.hook.get")[k] for k in ("kind", "path", "args")],
                         ["hook", ".claude/hooks/protect-policy", "modules/05-trigger/fixtures/allow-get.json => 0"])

    def test_the_special_checks_have_their_forms(self):
        self.assertEqual([by_id("m9.nohooks")[k] for k in ("kind", "path", "args")], ["git", "", "nohooks"])
        self.assertEqual([by_id("m9.budget")[k] for k in ("kind", "path", "args")], ["maxbytes", "AGENTS.md", "2048"])
        self.assertEqual(by_id("m9.field-note")["path"], "modules/09-port/work/field-note.md")
        self.assertEqual(by_id("m9.recipe.doc")["path"], "docs/tenant-probe.md")
        self.assertTrue(os.path.isfile(os.path.join(MODULE, "work", ".gitkeep")))
        for cid in ALL_IDS:
            self.assertNotEqual(by_id(cid)["kind"], "reviewed", cid)

    def test_every_check_has_a_hint(self):
        for c in parse_checks():
            if c["id"] != "m9.clean":
                self.assertTrue(c["hint"], c["id"])


class ReferenceTree(unittest.TestCase):
    def run_with(self, ids=RUNNABLE_IDS, **overrides):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, **overrides)
            return statuses(root, ids)

    def assertOnly(self, got, *failing):
        for cid, st in got.items():
            self.assertEqual(st, "fail" if cid in failing else "pass", cid)

    def test_the_reference_tree_passes_every_check_but_the_git_ones(self):
        self.assertOnly(self.run_with())

    def test_the_agents_file_fits_the_budget(self):
        self.assertLessEqual(len(AGENTS.encode("utf-8")), 2048)

    def test_the_recipe_left_in_the_rule_fails_recipe_moved(self):
        self.assertOnly(self.run_with(**{".claude/rules/tenant.md": RULE_FILE_WITH_RECIPE}), "m9.recipe.moved")

    def test_the_full_skill_in_claude_fails_skill_thin(self):
        self.assertOnly(self.run_with(**{".claude/skills/tofu-lock/SKILL.md": SKILL_THIN_WITH_STEPS}), "m9.skill.thin")

    def test_a_table_with_a_hook_row_yes_fails_table_honest(self):
        self.assertOnly(self.run_with(**{"modules/09-port/work/port.md": PORT_HOOK_YES}), "m9.table.honest")

    def test_the_missing_agents_pointer_fails_pointer(self):
        self.assertOnly(self.run_with(**{"AGENTS.md": AGENTS.replace(POINTER, "")}), "m9.pointer")

    def test_the_other_honest_rows_fail_when_yes(self):
        for guard in ("the Agent(reviewer) deny", "subagent definitions", "Claude's sandbox", "permissions"):
            table = PORT + "| %s | agent | yes | typed without a replay |\n" % guard
            self.assertOnly(self.run_with(**{"modules/09-port/work/port.md": table}), "m9.table.honest")

    def test_a_held_no_row_for_each_is_honest(self):
        table = PORT + "| the Agent(reviewer) deny | agent | no | not enforced by agy |\n"
        self.assertOnly(self.run_with(**{"modules/09-port/work/port.md": table}))

    def test_the_table_needs_its_header_and_the_three_rows(self):
        cases = (
            (PORT.replace("| guard | layer | held | evidence |", "| name | where | ok | notes |"), "m9.table"),
            (PORT.replace("| cluster | yes |", "| cluster | no |"), "m9.table.cluster"),
            (PORT.replace("| repo | yes |", "| repo | no |"), "m9.table.repo"),
            (PORT.replace("| agent | no |", "| agent | maybe |"), "m9.table.gap"),
        )
        for table, cid in cases:
            self.assertOnly(self.run_with(**{"modules/09-port/work/port.md": table}), cid)

    def test_the_recipe_doc_needs_all_four_probes_in_order(self):
        lines = PROBE_DOC.splitlines(True)
        self.assertOnly(self.run_with(**{"docs/tenant-probe.md": "".join(lines[:2])}), "m9.recipe.doc")
        self.assertOnly(self.run_with(**{"docs/tenant-probe.md": "".join(reversed(lines))}), "m9.recipe.doc")

    def test_the_rule_needs_paths_and_the_pointer(self):
        self.assertOnly(self.run_with(**{".claude/rules/tenant.md": POINTER + "\n"}), "m9.rule.pointer")
        self.assertOnly(self.run_with(**{".claude/rules/tenant.md": RULE_FILE.replace("paths:", "globs:")}),
                        "m9.rule.pointer")

    def test_the_skills_need_their_parts(self):
        self.assertOnly(self.run_with(**{".agents/skills/tofu-lock/SKILL.md": SKILL_HEAD}), "m9.skill")
        self.assertOnly(self.run_with(**{".claude/skills/tofu-lock/SKILL.md": SKILL_HEAD}), "m9.skill.pointer")

    def test_a_missing_guard_is_not_a_pass(self):
        programs = {k: v for k, v in PROGRAMS.items() if k != "tools/apply-gate"}
        got = self.run_with(programs=programs, ids=("m9.gate.refuse", "m9.gate.pass"))
        for cid, st in got.items():
            self.assertNotEqual(st, "pass", cid)

    def test_a_gate_that_always_exits_0_is_caught(self):
        programs = dict(PROGRAMS, **{"tools/apply-gate": "#!/bin/sh\nexit 0\n"})
        got = self.run_with(programs=programs, ids=("m9.gate.refuse", "m9.gate.pass"))
        self.assertEqual(got, {"m9.gate.refuse": "fail", "m9.gate.pass": "pass"})

    def test_a_hook_that_allows_everything_is_caught(self):
        programs = dict(PROGRAMS, **{".claude/hooks/protect-policy": "#!/bin/sh\nexit 0\n"})
        got = self.run_with(programs=programs, ids=("m9.hook.delete", "m9.hook.get"))
        self.assertEqual(got, {"m9.hook.delete": "fail", "m9.hook.get": "pass"})

    def test_the_field_note_order_is_required(self):
        note = "## x\n\n- **Guard.** g\n- **Rule.** r\n- **Failure.** f\n- **Belief.** b\n"
        self.assertOnly(self.run_with(**{"modules/09-port/work/field-note.md": note}), "m9.field-note")

    def test_the_budget_is_enforced(self):
        self.assertOnly(self.run_with(**{"AGENTS.md": AGENTS + "x" * 2048}), "m9.budget")


class EarlierRecipeRows(unittest.TestCase):
    """Amendment 1: the Module 5 through 8 recipe rows follow the move."""

    def row(self, module, cid):
        checks = V.parse_checks(read(os.path.join(ROOT, "modules", module, "checks")))
        return [c for c in checks if c["id"] == cid][0]

    def test_the_rows_name_both_files(self):
        for module, cid in RECIPE_ROWS:
            c = self.row(module, cid)
            self.assertEqual((c["kind"], c["path"], c["args"]),
                             ("grep", ".claude/rules/tenant.md ;; docs/tenant-probe.md", "dry-run=server"), cid)
            self.assertIn("docs/tenant-probe.md after Module 9", c["hint"], cid)

    def test_the_rows_pass_on_the_reference_tree(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root)
            for module, cid in RECIPE_ROWS:
                self.assertEqual(V.run_check(ctx_for(root), self.row(module, cid))[0], "pass", cid)

    def test_the_rows_pass_before_the_port_and_after_it(self):
        before = {".claude/rules/tenant.md": RULE_FILE_WITH_RECIPE, "docs/tenant-probe.md": None}
        for overrides in (before, {}):
            with tempfile.TemporaryDirectory() as root:
                make_repo(root, **overrides)
                for module, cid in RECIPE_ROWS:
                    self.assertEqual(V.run_check(ctx_for(root), self.row(module, cid))[0], "pass", cid)

    def test_the_rows_error_when_neither_file_exists(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, **{".claude/rules/tenant.md": None, "docs/tenant-probe.md": None})
            for module, cid in RECIPE_ROWS:
                self.assertEqual(V.run_check(ctx_for(root), self.row(module, cid))[0], "error", cid)


class Readme(unittest.TestCase):
    def setUp(self):
        self.text = read(os.path.join(MODULE, "README.md"))

    def test_the_four_step_anchors_exist(self):
        for heading in ("### a. Swap", "### b. Replay", "### c. Table", "### d. Port"):
            self.assertEqual(self.text.count("\n" + heading + "\n"), 1, heading)

    def test_the_pointer_line_is_word_for_word(self):
        self.assertIn(POINTER, self.text)

    def test_the_table_skeleton_passes_the_table_checks(self):
        start = self.text.index("```markdown\n| guard")
        block = self.text[start + len("```markdown\n"):self.text.index("```", start + 12)]
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, **{"modules/09-port/work/port.md": block})
            for cid, st in statuses(root, TABLE_IDS).items():
                self.assertEqual(st, "pass", cid)

    def test_the_check_table_has_one_row_per_check(self):
        for cid in ALL_IDS:
            self.assertIn("| `%s` |" % cid, self.text, cid)


if __name__ == "__main__":
    unittest.main()
