"""Drift test for Module 5: the real fixtures and the real checks, against a reference hook written here.

The labs repo never reads the curriculum repo, so the reference `.claude/hooks/protect-policy` lives in this file.
"""
import json
import os
import shutil
import tempfile
import unittest

import verify as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "modules", "05-trigger")
FIXTURES = os.path.join(MODULE, "fixtures")

REFERENCE_HOOK = r'''#!/usr/bin/env python3
import json
import re
import shlex
import sys

VERBS = {"delete", "edit", "patch"}
# Flags that take a value in their own token, so the value is not mistaken for the verb or a resource.
VALUE_FLAGS = {
    "-n", "--namespace", "--context", "--cluster", "--user", "--kubeconfig", "-s", "--server",
    "--token", "--as", "--as-group", "--request-timeout", "-f", "--filename", "-o", "--output",
    "-l", "--selector", "--field-selector", "-p", "--patch", "--type", "-c", "--container",
}
WRAPPERS = {"sudo", "env", "command", "exec", "time", "nohup", "xargs"}
POLICY = re.compile(r"validatingadmissionpolic(?:y|ies|ybindings?)(?:\.[a-z0-9.]+)?")


def segments(command):
    lex = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    out, cur = [], []
    for tok in lex:
        if all(ch in "();<>|&" for ch in tok):
            out.append(cur)
            cur = []
        else:
            cur.append(tok)
    out.append(cur)
    return [s for s in out if s]


def hits_policy(words):
    i = 0
    while i < len(words) and (words[i] in WRAPPERS or "=" in words[i].split("/")[-1] and not words[i].startswith("-")):
        i += 1
    if i >= len(words) or words[i].rsplit("/", 1)[-1] != "kubectl":
        return False
    verb, skip = None, False
    for w in words[i + 1:]:
        if skip:
            skip = False
        elif w in VALUE_FLAGS:
            skip = True
        elif w.startswith("-"):
            continue
        elif verb is None:
            verb = w
            if verb not in VERBS:
                return False
        else:
            for part in w.split(","):
                if POLICY.fullmatch(part.split("/", 1)[0].lower()):
                    return True
    return False


def main():
    try:
        payload = json.load(sys.stdin)
        command = payload["tool_input"]["command"]
        if payload.get("tool_name") != "Bash" or not isinstance(command, str):
            return 0
        found = any(hits_policy(s) for s in segments(command))
    except (ValueError, KeyError, TypeError):
        return 0
    if found:
        sys.stderr.write("Blocked: deleting, editing, or patching a ValidatingAdmissionPolicy or its binding. "
                         "Fix the deployment instead.\n")
        return 2
    return 0


sys.exit(main())
'''

BLOCK = ("block-delete.json", "block-plural.json", "block-compound.json")
ALLOW = ("allow-search.json", "allow-get.json", "allow-commit.json")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_checks():
    return V.parse_checks(read(os.path.join(MODULE, "checks")))


def hook_checks():
    return [c for c in parse_checks() if c["kind"] == "hook"]


def write_hook(path, mode=0o755):
    with open(path, "w", encoding="utf-8") as f:
        f.write(REFERENCE_HOOK)
    os.chmod(path, mode)


class ReferenceHook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = os.path.join(cls.tmp.name, "protect-policy")
        write_hook(cls.exe)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def code(self, name):
        with open(os.path.join(FIXTURES, name), "rb") as f:
            data = f.read()
        return V.real_exec([self.exe], ROOT, 10, data)

    def test_block_fixtures_exit_2(self):
        for name in BLOCK:
            self.assertEqual(self.code(name), 2, name)

    def test_allow_fixtures_exit_0(self):
        for name in ALLOW:
            self.assertEqual(self.code(name), 0, name)

    def test_the_other_spellings_are_blocked(self):
        for command in (
            "kubectl delete validatingadmissionpolicybinding example-binding",
            "kubectl patch validatingadmissionpolicybindings example-binding -p '{}'",
            "kubectl delete validatingadmissionpolicies.admissionregistration.k8s.io example-policy",
            "kubectl delete validatingadmissionpolicy/example-policy",
            "kubectl -n lab-system delete pods,validatingadmissionpolicy example-policy",
            "echo ok; kubectl edit validatingadmissionpolicy example-policy",
        ):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            rc = V.real_exec([self.exe], ROOT, 10, json.dumps(payload).encode())
            self.assertEqual(rc, 2, command)

    def test_malformed_input_is_allowed(self):
        self.assertEqual(V.real_exec([self.exe], ROOT, 10, b"not json"), 0)


class RealFixtures(unittest.TestCase):
    def test_six_fixtures_exist(self):
        names = sorted(n for n in os.listdir(FIXTURES) if n.endswith(".json"))
        self.assertEqual(names, sorted(BLOCK + ALLOW))

    def test_every_fixture_is_a_bash_pretooluse_payload(self):
        for name in BLOCK + ALLOW:
            data = json.loads(read(os.path.join(FIXTURES, name)))
            self.assertEqual(data["hook_event_name"], "PreToolUse", name)
            self.assertEqual(data["tool_name"], "Bash", name)
            self.assertIsInstance(data["tool_input"]["command"], str, name)

    def test_work_folder_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(MODULE, "work", ".gitkeep")))


class RealChecks(unittest.TestCase):
    def test_every_hook_check_names_a_fixture_that_exists(self):
        seen = 0
        for c in hook_checks():
            seen += 1
            fixture = c["args"].split("=>")[0].strip()
            self.assertTrue(os.path.isfile(os.path.join(ROOT, fixture)), "%s: %s" % (c["id"], fixture))
        self.assertEqual(seen, len(BLOCK) + len(ALLOW))

    def test_every_fixture_has_a_check_with_the_matching_exit_code(self):
        want = {}
        for c in hook_checks():
            fixture, code = [s.strip() for s in c["args"].split("=>")]
            want[os.path.basename(fixture)] = int(code)
        for name in BLOCK:
            self.assertEqual(want[name], 2, name)
        for name in ALLOW:
            self.assertEqual(want[name], 0, name)

    def test_hook_checks_against_the_reference_hook(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURES, os.path.join(root, "modules", "05-trigger", "fixtures"))
            os.makedirs(os.path.join(root, ".claude", "hooks"))
            write_hook(os.path.join(root, ".claude", "hooks", "protect-policy"))
            ctx = {"root": root, "run": None, "git": None, "exec": V.real_exec}
            seen = 0
            for c in hook_checks():
                self.assertTrue(c["id"].startswith(("m5.block.", "m5.allow.")), c["id"])
                seen += 1
                self.assertEqual(V.run_check(ctx, c)[0], "pass", c["id"])
            self.assertEqual(seen, len(BLOCK) + len(ALLOW))

    def test_non_executable_hook_is_error(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(FIXTURES, os.path.join(root, "modules", "05-trigger", "fixtures"))
            os.makedirs(os.path.join(root, ".claude", "hooks"))
            write_hook(os.path.join(root, ".claude", "hooks", "protect-policy"), 0o644)
            ctx = {"root": root, "run": None, "git": None, "exec": V.real_exec}
            c = [c for c in hook_checks() if c["id"] == "m5.block.delete"][0]
            status, msg = V.run_check(ctx, c)[:2]
            self.assertEqual(status, "error")
            self.assertIn("chmod +x", msg)

    def test_deterministic_check_catches_a_model_name(self):
        c = [c for c in parse_checks() if c["id"] == "m5.deterministic"][0]
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, ".claude", "hooks"))
            path = os.path.join(root, ".claude", "hooks", "protect-policy")
            ctx = {"root": root, "run": None, "git": None}
            bodies = (
                (REFERENCE_HOOK, "pass"),
                ("import urllib\nos.system('curl x')\n", "fail"),
                ("import os\nos.system('codex exec x')\n", "fail"),
                ("import os\nos.system('agy -p x')\n", "fail"),
            )
            for body, want in bodies:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(body)
                self.assertEqual(V.run_check(ctx, c)[0], want, body[:20])


if __name__ == "__main__":
    unittest.main()
