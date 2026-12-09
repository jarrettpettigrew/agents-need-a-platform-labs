"""Drift test for Module 4: the real fixtures and the real checks, against a reference checker written here.

The labs repo never reads the curriculum repo, so the reference `tools/check-report` lives in this file.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

import verify as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "04-compress")
FIXTURES = os.path.join(MODULE, "fixtures")

REFERENCE_CHECKER = r'''#!/usr/bin/env python3
import re
import sys

CAP = 120
RECEIPT = re.compile(r"^`[^`]+` -> exit [0-9]+$")
SECTIONS = ["Changed:", "Checks run:", "Open:"]


def problems(text):
    lines = text.splitlines()
    out = []
    if not lines or lines[0] not in ("DONE", "PARTIAL", "BLOCKED"):
        out.append("line 1 must be exactly DONE, PARTIAL, or BLOCKED")
    seen = [l for l in lines if l in SECTIONS]
    if seen != SECTIONS:
        out.append("sections must be Changed:, Checks run:, Open: once each, in that order")
    section, words = None, 0
    for line in lines[1:]:
        if line in SECTIONS:
            section = line
            words += len(line.split())
        elif section == "Checks run:" and line.strip():
            if RECEIPT.match(line):
                continue
            out.append("not a receipt (want `cmd` -> exit N): " + line)
        else:
            words += len(line.split())
    if words > CAP:
        out.append("%d words outside receipt lines, cap is %d" % (words, CAP))
    return out


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        found = problems(f.read())
    for p in found:
        print(p)
    sys.exit(1 if found else 0)


main()
'''

GOOD = ("good-done.md", "good-partial.md")
BAD = ("narrative.md", "no-exit.md", "over-cap.md", "bad-status.md", "no-checks.md")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_checks():
    return V.parse_checks(read(os.path.join(MODULE, "checks")))


def run_checks():
    return [c for c in parse_checks() if c["kind"] == "run"]


class ReferenceChecker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "check-report")
        with open(cls.exe, "w", encoding="utf-8") as f:
            f.write(REFERENCE_CHECKER)
        os.chmod(cls.exe, 0o755)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def code(self, name):
        return subprocess.run([self.exe, os.path.join(FIXTURES, name)], capture_output=True, text=True).returncode

    def test_good_fixtures_pass(self):
        for name in GOOD:
            self.assertEqual(self.code(name), 0, name)

    def test_each_bad_fixture_fails(self):
        for name in BAD:
            self.assertEqual(self.code(name), 1, name)

    def test_each_bad_fixture_breaks_one_rule(self):
        """Fixing the one broken rule should make it pass, so a learner can tell which rule it tests."""
        good = read(os.path.join(FIXTURES, "good-done.md"))
        fixes = {
            "no-exit.md": lambda t: t.replace("` passed", "` -> exit 0"),
            "bad-status.md": lambda t: t.replace("COMPLETE", "DONE", 1),
            "no-checks.md": lambda t: t.replace("Open:", "Checks run:\n`x` -> exit 0\nOpen:", 1),
            "over-cap.md": lambda t: "\n".join(
                l if not l.startswith("- The checker") else "- short" for l in t.splitlines()) + "\n",
        }
        tmp = tempfile.mkdtemp()
        try:
            for name, fix in fixes.items():
                path = os.path.join(tmp, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(fix(read(os.path.join(FIXTURES, name))))
                rc = subprocess.run([self.exe, path], capture_output=True).returncode
                self.assertEqual(rc, 0, name)
        finally:
            shutil.rmtree(tmp)
        self.assertTrue(good.startswith("DONE\n"))

    def test_word_counts_sit_far_from_the_cap(self):
        def words(name):
            return sum(len(l.split()) for l in read(os.path.join(FIXTURES, name)).splitlines()
                       if not l.startswith("`"))
        for name in GOOD:
            self.assertLess(words(name), 80, name)
        self.assertGreater(words("over-cap.md"), 160)


class RealChecks(unittest.TestCase):
    def test_every_run_check_names_a_report_that_exists(self):
        for c in run_checks():
            report = c["args"].split("=>")[0].strip()
            if c["id"] == "m4.own":
                self.assertEqual(report, "modules/04-compress/work/report.md")
                continue
            self.assertTrue(os.path.isfile(os.path.join(ROOT, report)), "%s: %s" % (c["id"], report))

    def test_work_folder_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(MODULE, "work", ".gitkeep")))

    def test_run_checks_against_the_reference_checker(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURES, os.path.join(root, "modules", "04-compress", "fixtures"))
            os.makedirs(os.path.join(root, "tools"))
            exe = os.path.join(root, "tools", "check-report")
            with open(exe, "w", encoding="utf-8") as f:
                f.write(REFERENCE_CHECKER)
            os.chmod(exe, 0o755)
            ctx = {"root": root, "run": None, "git": None, "exec": V.real_exec}
            seen = 0
            for c in run_checks():
                if not c["id"].startswith(("m4.good.", "m4.bad.")):
                    continue
                seen += 1
                self.assertEqual(V.run_check(ctx, c)[0], "pass", c["id"])
            self.assertEqual(seen, len(GOOD) + len(BAD))

    def test_non_executable_checker_is_error(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURES, os.path.join(root, "modules", "04-compress", "fixtures"))
            os.makedirs(os.path.join(root, "tools"))
            exe = os.path.join(root, "tools", "check-report")
            with open(exe, "w", encoding="utf-8") as f:
                f.write(REFERENCE_CHECKER)
            os.chmod(exe, 0o644)
            ctx = {"root": root, "run": None, "git": None, "exec": V.real_exec}
            c = [c for c in run_checks() if c["id"] == "m4.good.done"][0]
            status, msg = V.run_check(ctx, c)[:2]
            self.assertEqual(status, "error")
            self.assertIn("chmod +x", msg)

    def test_deterministic_check_catches_a_model_name(self):
        c = [c for c in parse_checks() if c["id"] == "m4.deterministic"][0]
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "tools"))
            path = os.path.join(root, "tools", "check-report")
            ctx = {"root": root, "run": None, "git": None}
            for body, want in ((REFERENCE_CHECKER, "pass"), ("import urllib\nos.system('curl x')\n", "fail"),
                              ("import os\nos.system('codex exec x')\n", "fail"),
                              ("import os\nos.system('agy -p x')\n", "fail")):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(body)
                self.assertEqual(V.run_check(ctx, c)[0], want, body[:20])


if __name__ == "__main__":
    unittest.main()
