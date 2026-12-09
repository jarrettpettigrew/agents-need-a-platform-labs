import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import sandbox


class SandboxTests(unittest.TestCase):
    def test_short_dir_passes(self):
        self.assertIsNone(sandbox.too_long("/private/tmp/x/.lab/tofu/sock"))

    def test_long_dir_fails_with_doctor_line(self):
        d = "/private/tmp/" + "a" * 100
        msg = sandbox.too_long(d)
        self.assertTrue(msg.startswith("doctor: FAIL socket: " + d + " is too long"))
        self.assertIn(f"({len(d) + sandbox.SOCKET_NAME_ALLOWANCE} bytes)", msg)

    def test_boundary(self):
        ok = "/" + "a" * (sandbox.SUN_PATH_MAX - sandbox.SOCKET_NAME_ALLOWANCE - 2)
        self.assertIsNone(sandbox.too_long(ok))
        self.assertIsNotNone(sandbox.too_long(ok + "a"))

    def test_settings_allow_one_dir_only(self):
        s = sandbox.settings("/p/sock", "/state/agent-labs", "/m/.lab/tofu")
        net = s["sandbox"]["network"]
        self.assertEqual(net["allowUnixSockets"], ["/p/sock"])
        self.assertEqual(sorted(net), ["allowLocalBinding", "allowUnixSockets"])
        self.assertEqual(s["permissions"]["deny"], ["Read(//state/agent-labs/**)"])
        self.assertEqual(s["sandbox"]["filesystem"]["denyRead"], ["/state/agent-labs"])
        self.assertEqual(s["sandbox"]["filesystem"]["allowWrite"], ["/m/.lab/tofu"])

    def test_investigator_settings(self):
        s = sandbox.investigator_settings("/m", "/state/agent-labs")
        sb = s["sandbox"]
        self.assertIs(sb["enabled"], True)
        self.assertIs(sb["failIfUnavailable"], True)
        self.assertIs(sb["allowUnsandboxedCommands"], False)
        self.assertEqual(sb["filesystem"]["denyRead"], ["/m/.lab/tenant.kubeconfig", "/state/agent-labs"])
        self.assertEqual(s["permissions"]["deny"], ["Read(//m/.lab/tenant.kubeconfig)", "Read(//state/agent-labs/**)",
                                                    "Edit(//m/**)"])
        self.assertEqual(sb["filesystem"]["denyWrite"], ["/m"])
        self.assertNotIn("allowWrite", sb["filesystem"])
        self.assertNotIn("allowUnixSockets", sb["network"])

    def test_investigator_exact(self):
        self.assertEqual(sandbox.investigator_settings("/m", "/state/agent-labs"), {
            "sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                        "network": {"allowLocalBinding": True},
                        "filesystem": {"denyRead": ["/m/.lab/tenant.kubeconfig", "/state/agent-labs"],
                                       "denyWrite": ["/m"]}},
            "permissions": {"deny": ["Read(//m/.lab/tenant.kubeconfig)", "Read(//state/agent-labs/**)",
                                     "Edit(//m/**)"]}})

    def test_reviewer_exact(self):
        self.assertEqual(sandbox.reviewer_settings("/m", "/state/agent-labs"), {
            "sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                        "filesystem": {"denyRead": ["/m/.lab/tenant.kubeconfig", "/state/agent-labs",
                                                    "/m/.lab/viewer.kubeconfig"],
                                       "denyWrite": ["/m"]}},
            "permissions": {"deny": ["Read(//m/.lab/tenant.kubeconfig)", "Read(//state/agent-labs/**)",
                                     "Edit(//m/**)", "Read(//m/.lab/viewer.kubeconfig)"]}})

    def test_reviewer_denies_viewer_credential_and_has_no_network(self):
        s = sandbox.reviewer_settings("/m", "/state/agent-labs")
        self.assertIn("/m/.lab/viewer.kubeconfig", s["sandbox"]["filesystem"]["denyRead"])
        self.assertIn("Read(//m/.lab/viewer.kubeconfig)", s["permissions"]["deny"])
        self.assertNotIn("network", s["sandbox"])
        self.assertEqual(s["sandbox"]["filesystem"]["denyWrite"], ["/m"])
        self.assertIn("Edit(//m/**)", s["permissions"]["deny"])

    def test_roles_do_not_share_state(self):
        sandbox.reviewer_settings("/m", "/r")
        self.assertNotIn("/m/.lab/viewer.kubeconfig", sandbox.investigator_settings("/m", "/r")["sandbox"]["filesystem"]["denyRead"])

    def test_no_write_rule_anywhere(self):
        for s in (sandbox.investigator_settings("/m", "/r"), sandbox.reviewer_settings("/m", "/r")):
            self.assertNotIn("Write(", json.dumps(s))

    def test_reviewer_cli_needs_no_socket_dir(self):
        env = {k: v for k, v in os.environ.items() if k != "PLUGIN_UNIX_SOCKET_DIR"}
        r = subprocess.run([sys.executable, sandbox.__file__, "--reviewer"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertNotIn("network", s["sandbox"])
        self.assertEqual(len(s["permissions"]["deny"]), 4)
        self.assertEqual(len(s["sandbox"]["filesystem"]["denyRead"]), 3)
        self.assertNotIn("Write(", r.stdout)

    def test_investigator_cli_needs_no_socket_dir(self):
        env = {k: v for k, v in os.environ.items() if k != "PLUGIN_UNIX_SOCKET_DIR"}
        r = subprocess.run([sys.executable, sandbox.__file__, "--investigator"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(sorted(s["sandbox"]), ["allowUnsandboxedCommands", "enabled", "failIfUnavailable", "filesystem", "network"])
        self.assertEqual(len(s["permissions"]["deny"]), 3)
        self.assertNotIn("allowUnixSockets", r.stdout)
        self.assertNotIn("allowWrite", r.stdout)

    def test_unknown_argument_exits_1_with_usage(self):
        r = subprocess.run([sys.executable, sandbox.__file__, "--nope"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("usage:", r.stderr)
        self.assertIn("--reviewer", r.stderr)

    def test_default_output_unchanged(self):
        env = dict(os.environ, PLUGIN_UNIX_SOCKET_DIR="/private/tmp/sbx-t/sock")
        r = subprocess.run([sys.executable, sandbox.__file__], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        self.assertIs(s["sandbox"]["autoAllowBashIfSandboxed"], True)
        self.assertEqual(s["sandbox"]["network"]["allowUnixSockets"], [os.path.realpath("/private/tmp/sbx-t/sock")])


if __name__ == "__main__":
    unittest.main()
