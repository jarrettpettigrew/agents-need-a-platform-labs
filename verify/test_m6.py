"""Drift test for Module 6: the real fixtures and the real checks, against a reference gate written here.

The labs repo never reads the curriculum repo, so the reference `tools/apply-gate` lives in this file.
"""
import os
import re
import shutil
import tempfile
import unittest

import verify as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "06-freeze")
FIXTURES = os.path.join(MODULE, "fixtures")
REL = "modules/06-freeze/fixtures"

REFERENCE_GATE = r'''#!/usr/bin/env python3
import hashlib
import re
import sys


def main():
    if len(sys.argv) != 2:
        return 1
    plan = sys.argv[1]
    try:
        with open(plan, "rb") as f:
            data = f.read()
        with open(plan + ".approved", "rb") as f:
            approval = f.read().decode("utf-8", "replace").strip()
    except OSError:
        return 1
    if not data or not re.fullmatch(r"[0-9a-f]{64}", approval):
        return 1
    return 0 if hashlib.sha256(data).hexdigest() == approval else 1


sys.exit(main())
'''

# A gate that fails open: it warns and carries on.
WARN_GATE = '''#!/bin/sh
echo "warning: this plan may not be approved" >&2
exit 0
'''

# A gate that checks the approval file exists and nothing more.
EXISTS_GATE = '''#!/bin/sh
[ -f "$1.approved" ] && exit 0
exit 1
'''

RUN_IDS = ("m6.refuse.noplan", "m6.refuse.unapproved", "m6.refuse.replanned", "m6.refuse.empty",
           "m6.refuse.garbled", "m6.pass.approved")
REFUSE = RUN_IDS[:5]

HEX64 = re.compile(r"[0-9a-f]{64}")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def sha(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def parse_checks():
    return V.parse_checks(read(os.path.join(MODULE, "checks")))


def run_checks():
    return [c for c in parse_checks() if c["kind"] == "run"]


def by_id(cid):
    return [c for c in parse_checks() if c["id"] == cid][0]


def write_exe(root, body, mode=0o755):
    os.makedirs(os.path.join(root, "tools"), exist_ok=True)
    path = os.path.join(root, "tools", "apply-gate")
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    os.chmod(path, mode)


def make_repo(root, gate):
    shutil.copytree(FIXTURES, os.path.join(root, "modules", "06-freeze", "fixtures"))
    write_exe(root, gate)


def ctx_for(root):
    return {"root": root, "run": None, "git": None, "exec": V.real_exec}


def plan(name):
    return read_bytes(os.path.join(FIXTURES, name + ".tfplan"))


def approval(name):
    return read_bytes(os.path.join(FIXTURES, name + ".tfplan.approved"))


class RealFixtures(unittest.TestCase):
    def test_approved_matches(self):
        self.assertEqual(approval("approved"), (sha(plan("approved")) + "\n").encode())

    def test_replanned_has_a_valid_approval_for_other_bytes(self):
        text = approval("replanned").decode()
        self.assertTrue(text.endswith("\n"))
        self.assertRegex(text.strip(), HEX64)
        self.assertNotEqual(text.strip(), sha(plan("replanned")))

    def test_empty_approval_is_zero_bytes(self):
        self.assertEqual(approval("empty"), b"")
        self.assertGreater(len(plan("empty")), 0)

    def test_garbled_approval_is_a_twelve_hex_prefix(self):
        self.assertEqual(approval("garbled"), (sha(plan("garbled"))[:12] + "\n").encode())

    def test_unapproved_has_no_approval(self):
        self.assertTrue(os.path.isfile(os.path.join(FIXTURES, "unapproved.tfplan")))
        self.assertFalse(os.path.lexists(os.path.join(FIXTURES, "unapproved.tfplan.approved")))

    def test_missing_plan_does_not_exist(self):
        self.assertFalse(os.path.lexists(os.path.join(FIXTURES, "missing.tfplan")))

    def test_plans_are_non_empty_and_pairwise_distinct(self):
        names = sorted(n for n in os.listdir(FIXTURES) if n.endswith(".tfplan"))
        self.assertEqual(names, sorted(n + ".tfplan" for n in ("approved", "empty", "garbled", "replanned", "unapproved")))
        blobs = [read_bytes(os.path.join(FIXTURES, n)) for n in names]
        for b in blobs:
            self.assertGreater(len(b), 0)
        self.assertEqual(len(set(blobs)), len(blobs))

    def test_only_the_expected_approvals_exist(self):
        names = sorted(n for n in os.listdir(FIXTURES) if n.endswith(".approved"))
        self.assertEqual(names, sorted(n + ".tfplan.approved" for n in ("approved", "empty", "garbled", "replanned")))

    def test_work_folder_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(MODULE, "work", ".gitkeep")))
        self.assertFalse(os.path.lexists(os.path.join(MODULE, ".gitkeep")))

    def test_fixtures_are_marked_text_off(self):
        self.assertEqual(read(os.path.join(ROOT, ".gitattributes")).strip().splitlines(),
                         ["modules/06-freeze/fixtures/** -text"])


class RealChecks(unittest.TestCase):
    def test_the_six_run_checks(self):
        self.assertEqual([c["id"] for c in run_checks()], list(RUN_IDS))

    def test_every_run_check_names_a_fixture_that_exists_except_the_bang_one(self):
        for c in run_checks():
            report, code = [s.strip() for s in c["args"].split("=>")]
            self.assertEqual(c["path"], "tools/apply-gate")
            self.assertTrue(report.startswith(("!" + REL, REL)), c["id"])
            if report.startswith("!"):
                self.assertEqual(c["id"], "m6.refuse.noplan")
                self.assertFalse(os.path.lexists(os.path.join(ROOT, report[1:])), c["id"])
            else:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, report)), "%s: %s" % (c["id"], report))
            self.assertEqual(int(code), 0 if c["id"] == "m6.pass.approved" else 1, c["id"])

    def test_every_check_has_a_hint(self):
        for c in parse_checks():
            if c["id"] in ("m6.clean",):
                continue
            self.assertTrue(c["hint"], c["id"])

    def test_checks_against_the_reference_gate(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, REFERENCE_GATE)
            for c in run_checks():
                self.assertEqual(V.run_check(ctx_for(root), c)[0], "pass", c["id"])

    def test_warn_and_exit_0_fails_every_refuse_check(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, WARN_GATE)
            for cid in REFUSE:
                self.assertEqual(V.run_check(ctx_for(root), by_id(cid))[0], "fail", cid)
            self.assertEqual(V.run_check(ctx_for(root), by_id("m6.pass.approved"))[0], "pass")

    def test_exists_only_gate_fails_the_content_checks(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, EXISTS_GATE)
            for cid in ("m6.refuse.replanned", "m6.refuse.empty", "m6.refuse.garbled"):
                self.assertEqual(V.run_check(ctx_for(root), by_id(cid))[0], "fail", cid)
            for cid in ("m6.refuse.noplan", "m6.refuse.unapproved", "m6.pass.approved"):
                self.assertEqual(V.run_check(ctx_for(root), by_id(cid))[0], "pass", cid)

    def test_non_executable_gate_is_error(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, REFERENCE_GATE)
            os.chmod(os.path.join(root, "tools", "apply-gate"), 0o644)
            status, msg = V.run_check(ctx_for(root), by_id("m6.pass.approved"))[:2]
            self.assertEqual(status, "error")
            self.assertIn("chmod +x", msg)

    def test_a_noplan_path_that_exists_is_error(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root, REFERENCE_GATE)
            with open(os.path.join(root, REL, "missing.tfplan"), "wb") as f:
                f.write(b"x")
            self.assertEqual(V.run_check(ctx_for(root), by_id("m6.refuse.noplan"))[0], "error")

    def test_deterministic_and_notofu_checks(self):
        det, notofu = by_id("m6.deterministic"), by_id("m6.notofu")
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "tools", "apply-gate")
            os.makedirs(os.path.dirname(path))
            bodies = (
                (REFERENCE_GATE, "pass", "pass"),
                ("os.system('curl x')\n", "fail", "pass"),
                ("os.system('codex exec x')\n", "fail", "pass"),
                ("os.system('agy -p x')\n", "fail", "pass"),
                ("os.system('tofu -chdir=tenant show tfplan')\n", "pass", "fail"),
                ("os.system('tofu apply tfplan')\n", "pass", "fail"),
            )
            for body, want_det, want_tofu in bodies:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(body)
                self.assertEqual(V.run_check(ctx_for(root), det)[0], want_det, body[:24])
                self.assertEqual(V.run_check(ctx_for(root), notofu)[0], want_tofu, body[:24])


WIRED_APPLY = '''  tenant:apply:
    desc: "Tenant layer: tofu apply"
    preconditions:
      - sh: '[ "{{.MAIN}}" = "$(pwd -P)" ]'
        msg: "apply only from the main checkout: cd {{.MAIN}} && task tenant:apply"
    cmds:
      - mkdir -p "$PLUGIN_UNIX_SOCKET_DIR"
      - tools/apply-gate tenant/tfplan
      - tofu -chdir=tenant apply -input=false tfplan
'''


def task_block(text, name):
    """The text of one top-level task, from its key to the next task key."""
    m = re.search(r"(?m)^  %s:\n(?:(?:    .*|\s*)\n)*" % re.escape(name), text)
    return m


def wire(text, gate_line="      - tools/apply-gate tenant/tfplan\n"):
    m = task_block(text, "tenant:apply")
    block = WIRED_APPLY.replace("      - tools/apply-gate tenant/tfplan\n", gate_line)
    return text[:m.start()] + block + text[m.end():]


class RealTaskfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(os.path.join(ROOT, "Taskfile.yaml"))

    def check_text(self, text, cid):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "Taskfile.yaml"), "w", encoding="utf-8") as f:
                f.write(text)
            return V.run_check(ctx_for(root), by_id(cid))[0]

    def test_course_taskfile_passes_approve_human(self):
        self.assertEqual(self.check_text(self.text, "m6.approve.human"), "pass")

    def test_course_taskfile_has_no_ignore_error(self):
        self.assertNotIn("ignore_error", self.text)
        self.assertEqual(self.check_text(self.text, "m6.no-ignore"), "pass")

    def test_auto_approve_lives_only_in_tenant_apply(self):
        apply_block = task_block(self.text, "tenant:apply").group(0)
        self.assertIn("-auto-approve", apply_block)
        self.assertNotIn("-auto-approve", self.text.replace(apply_block, ""))

    def test_course_taskfile_is_not_wired_yet(self):
        self.assertEqual(self.check_text(self.text, "m6.wired"), "fail")
        self.assertEqual(self.check_text(self.text, "m6.no-autoapprove"), "fail")

    def test_the_approve_task_reads_the_human_and_checks_twice(self):
        block = task_block(self.text, "tenant:approve").group(0)
        self.assertLess(block.index("before=$(sha tenant/tfplan)"), block.index("show tfplan"))
        self.assertLess(block.index("show tfplan"), block.index("/dev/tty"))
        self.assertIn("hashlib.sha256", block)
        self.assertGreaterEqual(block.count("sha tenant/tfplan"), 2)
        self.assertIn("test -f tenant/tfplan", block)
        self.assertIn('"{{.MAIN}}" = "$(pwd -P)"', block)

    def test_wired_copy_passes(self):
        wired = wire(self.text)
        for cid in ("m6.wired", "m6.no-autoapprove", "m6.no-ignore", "m6.approve.human"):
            self.assertEqual(self.check_text(wired, cid), "pass", cid)

    def test_wired_with_or_true_fails(self):
        text = wire(self.text, "      - tools/apply-gate tenant/tfplan || true\n")
        self.assertEqual(self.check_text(text, "m6.wired"), "fail")

    def test_wired_with_the_gate_commented_out_fails(self):
        text = wire(self.text, "      # - tools/apply-gate tenant/tfplan\n")
        self.assertEqual(self.check_text(text, "m6.wired"), "fail")

    def test_wired_with_the_gate_after_the_apply_fails(self):
        text = wire(self.text)
        a = "      - tools/apply-gate tenant/tfplan\n"
        b = "      - tofu -chdir=tenant apply -input=false tfplan\n"
        text = text.replace(a + b, b + a)
        self.assertEqual(self.check_text(text, "m6.wired"), "fail")

    def test_ignore_error_and_auto_approve_are_caught(self):
        text = wire(self.text).replace("      - tools/apply-gate tenant/tfplan\n",
                                       "      - cmd: tools/apply-gate tenant/tfplan\n        ignore_error: true\n")
        self.assertEqual(self.check_text(text, "m6.no-ignore"), "fail")
        self.assertEqual(self.check_text(text, "m6.wired"), "pass")
        self.assertEqual(self.check_text(wire(self.text) + "# -auto-approve\n", "m6.no-autoapprove"), "fail")


class AgentsRules(unittest.TestCase):
    def test_the_rule_checks_match_the_wording_the_readme_gives(self):
        recommend, approved = by_id("m6.rule.recommend"), by_id("m6.rule.approved")
        text = "When you ask me to approve, give a Recommendation and the Right Way.\n" \
               "Apply only the plan I approved; bring any new plan back to me for approval.\n"
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "AGENTS.md"), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(V.run_check(ctx_for(root), recommend)[0], "pass")
            self.assertEqual(V.run_check(ctx_for(root), approved)[0], "pass")
            with open(os.path.join(root, "AGENTS.md"), "w", encoding="utf-8") as f:
                f.write("Be careful.\n")
            self.assertEqual(V.run_check(ctx_for(root), recommend)[0], "fail")
            self.assertEqual(V.run_check(ctx_for(root), approved)[0], "fail")


if __name__ == "__main__":
    unittest.main()
