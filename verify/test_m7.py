"""Drift test for Module 7: the real checks, against reference definitions and an AGENTS.md written here.

The labs repo never reads the curriculum repo, so the reference files live in this file.
"""
import os
import re
import tempfile
import unittest

import verify as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "07-isolate")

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

AGENTS = '''Rule: probe, then ask.
When a review says NO-GO, send the work back to its writer.
'''

INV = ".claude/agents/investigator.md"
REV = ".claude/agents/reviewer.md"
FILE_IDS = ("m7.inv.name", "m7.inv.tools", "m7.inv.narrow", "m7.inv.mode", "m7.inv.nocred",
            "m7.rev.name", "m7.rev.tools", "m7.rule.nogo")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_checks():
    return V.parse_checks(read(os.path.join(MODULE, "checks")))


def by_id(cid):
    return [c for c in parse_checks() if c["id"] == cid][0]


def make_repo(root, inv=INVESTIGATOR, rev=REVIEWER, agents=AGENTS):
    os.makedirs(os.path.join(root, ".claude", "agents"))
    for rel, body in ((INV, inv), (REV, rev), ("AGENTS.md", agents)):
        with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
            f.write(body)


def ctx_for(root):
    return {"root": root, "run": None, "git": None, "exec": V.real_exec}


def statuses(root):
    return {cid: V.run_check(ctx_for(root), by_id(cid))[0] for cid in FILE_IDS}


class RealChecks(unittest.TestCase):
    def test_check_ids_are_all_m7(self):
        ids = [c["id"] for c in parse_checks()]
        self.assertEqual(len(ids), len(set(ids)))
        for cid in ids:
            self.assertTrue(cid.startswith("m7."), cid)
        for cid in FILE_IDS + ("m7.reviewed", "m7.budget", "m7.branches", "m7.worktrees", "m7.field-note", "m7.clean"):
            self.assertIn(cid, ids)

    def test_reviewed_is_the_count_form(self):
        c = by_id("m7.reviewed")
        self.assertEqual((c["kind"], c["path"], c["args"]), ("git", "", "reviewed 1"))

    def test_every_check_has_a_hint(self):
        for c in parse_checks():
            if c["id"] != "m7.clean":
                self.assertTrue(c["hint"], c["id"])

    def test_the_keeps_carry_over_module_6(self):
        m6 = V.parse_checks(read(os.path.join(ROOT, "modules", "06-freeze", "checks")))
        old = {c["id"].replace("m6.keeps.", ""): c for c in m6 if c["id"].startswith("m6.keeps.")}
        new = {c["id"]: c for c in parse_checks()}
        for name, c in old.items():
            n = new["m7.keeps." + name]
            self.assertEqual((n["kind"], n["path"], n["args"]), (c["kind"], c["path"], c["args"]), name)
        pairs = {"m6.rule.recommend": "m7.keeps.recommend", "m6.rule.approved": "m7.keeps.approved",
                 "m6.wired": "m7.keeps.wired", "m6.approve.human": "m7.keeps.approve", "m6.no-autoapprove": "m7.keeps.noautoapprove",
                 "m6.no-ignore": "m7.keeps.noignore"}
        for a, b in pairs.items():
            x, y = by_id(b), [c for c in m6 if c["id"] == a][0]
            self.assertEqual((x["kind"], x["path"], x["args"]), (y["kind"], y["path"], y["args"]), a)

    def test_the_budget_is_2048_on_agents_md(self):
        c = by_id("m7.budget")
        self.assertEqual((c["kind"], c["path"], c["args"]), ("maxbytes", "AGENTS.md", "2048"))

    def test_the_field_note_path_is_module_7s(self):
        self.assertEqual(by_id("m7.field-note")["path"], "modules/07-isolate/work/field-note.md")
        self.assertTrue(os.path.isfile(os.path.join(MODULE, "work", ".gitkeep")))

    def test_the_readme_skeletons_pass_the_file_checks(self):
        readme = read(os.path.join(MODULE, "README.md"))
        blocks = re.findall(r"```markdown\n(.*?)```", readme, re.S)
        found = {}
        for b in blocks:
            text = re.sub(r"(?m)^   ", "", b)
            m = re.search(r"(?m)^name:\s*(\w+)\s*$", text)
            if m:
                found[m.group(1)] = text
        self.assertEqual(sorted(found), ["investigator", "reviewer"])
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, inv=found["investigator"], rev=found["reviewer"])
            for cid, st in statuses(root).items():
                self.assertEqual(st, "pass", cid)


class ApproveTask(unittest.TestCase):
    def check_text(self, text):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "Taskfile.yaml"), "w", encoding="utf-8") as f:
                f.write(text)
            return V.run_check(ctx_for(root), by_id("m7.keeps.approve"))[0]

    def test_the_course_taskfile_passes(self):
        self.assertEqual(self.check_text(read(os.path.join(ROOT, "Taskfile.yaml"))), "pass")

    def test_an_approve_task_without_dev_tty_fails(self):
        text = read(os.path.join(ROOT, "Taskfile.yaml")).replace("/dev/tty", "/dev/stdin")
        self.assertEqual(self.check_text(text), "fail")


class Definitions(unittest.TestCase):
    def run_with(self, **kw):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, **kw)
            return statuses(root)

    def assertOnly(self, got, *failing):
        for cid, st in got.items():
            self.assertEqual(st, "fail" if cid in failing else "pass", cid)

    def test_reference_files_pass_every_file_check(self):
        self.assertOnly(self.run_with())

    def test_no_tools_line_fails_the_investigator(self):
        inv = INVESTIGATOR.replace("tools: Read, Grep, Glob, Bash\n", "")
        self.assertOnly(self.run_with(inv=inv), "m7.inv.tools")

    def test_tools_naming_write_fails(self):
        inv = INVESTIGATOR.replace("Bash", "Bash, Write")
        self.assertOnly(self.run_with(inv=inv), "m7.inv.narrow")

    def test_tools_naming_agent_fails(self):
        inv = INVESTIGATOR.replace("Bash", "Bash, Agent")
        self.assertOnly(self.run_with(inv=inv), "m7.inv.narrow")

    def test_tools_naming_task_fails(self):
        inv = INVESTIGATOR.replace("Bash", "Bash, Task")
        self.assertOnly(self.run_with(inv=inv), "m7.inv.narrow")

    def test_yaml_list_tools_with_write_fails(self):
        inv = INVESTIGATOR.replace("tools: Read, Grep, Glob, Bash\n", "tools:\n  - Read\n  - Write\n")
        self.assertOnly(self.run_with(inv=inv), "m7.inv.tools")

    def test_empty_tools_value_fails(self):
        inv = INVESTIGATOR.replace("tools: Read, Grep, Glob, Bash\n", "tools: \n")
        self.assertOnly(self.run_with(inv=inv), "m7.inv.tools")

    def test_reviewer_tools_must_be_the_exact_line(self):
        for line in ("tools: Read, Grep, Glob", "tools: Read, Grep, Glob, Bash, Write", "tools: Bash, Read, Grep, Glob",
                     "tools: Read,Grep,Glob,Bash"):
            rev = REVIEWER.replace("tools: Read, Grep, Glob, Bash", line)
            self.assertOnly(self.run_with(rev=rev), "m7.rev.tools")
        rev = REVIEWER.replace("tools: Read, Grep, Glob, Bash\n", "")
        self.assertOnly(self.run_with(rev=rev), "m7.rev.tools")

    def test_a_widened_permission_mode_fails(self):
        for mode in ("bypassPermissions", "acceptEdits", "auto"):
            inv = INVESTIGATOR.replace("tools:", "permissionMode: %s\ntools:" % mode)
            self.assertOnly(self.run_with(inv=inv), "m7.inv.mode")
        inv = INVESTIGATOR.replace("tools:", "permissionMode: default\ntools:")
        self.assertOnly(self.run_with(inv=inv))

    def test_naming_the_tenant_credential_fails(self):
        inv = INVESTIGATOR + "Never read .lab/tenant.kubeconfig.\n"
        self.assertOnly(self.run_with(inv=inv), "m7.inv.nocred")

    def test_wrong_names_fail(self):
        self.assertOnly(self.run_with(inv=INVESTIGATOR.replace("name: investigator", "name: scout")), "m7.inv.name")
        self.assertOnly(self.run_with(rev=REVIEWER.replace("name: reviewer", "name: checker")), "m7.rev.name")

    def test_the_rule_is_required_and_case_insensitive(self):
        self.assertOnly(self.run_with(agents="Be careful.\n"), "m7.rule.nogo")
        self.assertOnly(self.run_with(agents="WHEN A REVIEW SAYS NO-GO, SEND THE WORK BACK TO ITS WRITER.\n"))

    def test_missing_definition_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root)
            os.remove(os.path.join(root, INV))
            got = statuses(root)
            for cid in ("m7.inv.name", "m7.inv.tools"):
                self.assertNotEqual(got[cid], "pass", cid)


if __name__ == "__main__":
    unittest.main()
