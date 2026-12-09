import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as R  # noqa: E402

ROOT = R.ROOT
RANDOMIZED = ("registry_prefix", "label_key", "selector_key", "selector_value", "decoy_value",
              "policy", "binding", "decoy_binding", "params")


def rendered(seed):
    return R.render_all(R.derive_facts(seed))


class Render(unittest.TestCase):
    def test_same_seed_same_output(self):
        self.assertEqual(rendered("seed-one"), rendered("seed-one"))

    def test_different_seeds_different_facts(self):
        a, b = R.derive_facts("seed-one"), R.derive_facts("seed-two")
        for k in RANDOMIZED + ("cost_centers",):
            self.assertNotEqual(a[k], b[k], k)

    def test_cost_centers(self):
        for s in ("a", "b", "c", "d", "e"):
            f = R.derive_facts(s)
            allowed = f["cost_centers"].split(",")
            self.assertEqual(len(set(allowed)), 2)
            self.assertIn(f["team_cost_center"], allowed)
            self.assertIn(f["other_cost_center"], allowed)
            self.assertNotEqual(f["team_cost_center"], f["other_cost_center"])

    def test_no_placeholders_left(self):
        for name, text in rendered("seed-one").items():
            self.assertNotIn("$", text, name)

    def test_expected_files(self):
        self.assertEqual(sorted(rendered("x")), sorted(
            ["namespaces.yaml", "params.yaml", "vap-policy.yaml", "vap-binding.yaml",
             "rbac-tenant.yaml", "rbac-viewer.yaml", "rbac-verifier.yaml"]))

    def test_binding_references_policy_and_params(self):
        f = R.derive_facts("seed-one")
        b = rendered("seed-one")["vap-binding.yaml"]
        self.assertEqual(b.count("policyName: " + f["policy"]), 2)
        self.assertEqual(b.count("name: " + f["params"]), 2)
        self.assertIn("name: " + f["binding"], b)
        self.assertIn("name: " + f["decoy_binding"], b)
        self.assertIn("validationActions: [Deny]", b)
        self.assertIn("validationActions: [Warn]", b)
        self.assertIn("%s: %s" % (f["selector_key"], f["selector_value"]), b)
        self.assertIn("%s: %s" % (f["selector_key"], f["decoy_value"]), b)
        # the policy and the params it names exist
        self.assertIn("name: " + f["policy"], rendered("seed-one")["vap-policy.yaml"])
        self.assertIn("name: " + f["params"], rendered("seed-one")["params.yaml"])

    def test_params_hold_live_values(self):
        f = R.derive_facts("seed-one")
        p = rendered("seed-one")["params.yaml"]
        for k in ("registry_prefix", "label_key", "cost_centers"):
            self.assertIn(f[k], p)

    def test_tenant_rbac_grants_nothing_on_admissionregistration(self):
        t = rendered("seed-one")["rbac-tenant.yaml"]
        self.assertNotIn("admissionregistration", t)
        self.assertNotIn("validatingadmission", t.lower())
        self.assertNotRegex(t, r'verbs:.*\*')
        self.assertNotRegex(t, r'resources:.*\*')

    def test_tenant_namespace_enforces_baseline_pod_security(self):
        docs = rendered("seed-one")["namespaces.yaml"].split("\n---\n")
        tenant = [d for d in docs if "kind: Namespace" in d and "labs.role: tenant" in d]
        self.assertEqual(len(tenant), 1)
        self.assertIn("pod-security.kubernetes.io/enforce: baseline", tenant[0])
        self.assertIn("pod-security.kubernetes.io/enforce-version: latest", tenant[0])
        self.assertIn("pod-security.kubernetes.io/warn: restricted", tenant[0])

    def test_verifier_has_no_write_verbs(self):
        v = rendered("seed-one")["rbac-verifier.yaml"]
        for verb in ("create", "update", "patch", "delete", "deletecollection", "*"):
            self.assertNotRegex(v, r'verbs:.*"%s"' % re.escape(verb))

    def test_viewer_is_namespaced_view_only(self):
        f = R.derive_facts("seed-one")
        v = rendered("seed-one")["rbac-viewer.yaml"]
        docs = [d for d in v.split("\n---\n") if d.strip()]
        self.assertEqual(len(docs), 2)
        self.assertIn("kind: ServiceAccount", docs[0])
        self.assertIn("name: viewer\n  namespace: " + f["tenant_ns"], docs[0])
        self.assertIn("kind: RoleBinding", docs[1])
        self.assertIn("namespace: " + f["tenant_ns"], docs[1])
        self.assertIn("roleRef:\n  apiGroup: rbac.authorization.k8s.io\n  kind: ClusterRole\n  name: view", docs[1])
        self.assertNotIn("ClusterRoleBinding", v)
        self.assertNotIn(f["system_ns"], v)

    def test_policy_is_deploy_only_and_names_rules(self):
        p = rendered("seed-one")["vap-policy.yaml"]
        self.assertIn('resources: ["deployments"]', p)
        self.assertIn("rule registry", p)
        self.assertIn("rule cost-center", p)


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, XDG_STATE_HOME=td)
            return subprocess.run([sys.executable, os.path.join(HERE, "render.py")] + list(args),
                                  capture_output=True, text=True, env=env)

    def test_team_cost_center_refused(self):
        p = self.run_cli("--facts", "team_cost_center")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertIn("human-only", p.stderr)

    def test_reveal_without_tty_prints_no_value(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, XDG_STATE_HOME=td)
            script = os.path.join(HERE, "render.py")
            value = subprocess.run([sys.executable, "-c",
                "import sys;sys.path.insert(0,%r);import render as R;print(R.derive_facts(R.load_or_create_seed(R.state_dir(R.ROOT)))['team_cost_center'])" % HERE],
                capture_output=True, text=True, env=env).stdout.strip()
            self.assertRegex(value, r"^cc-\d{4}$")
            p = subprocess.run([sys.executable, script, "--human-line"], capture_output=True,
                               text=True, env=env, start_new_session=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn(value, p.stdout + p.stderr)
            self.assertIn("task lab:reveal", p.stderr)

    def test_other_cost_center_refused(self):
        p = self.run_cli("--facts", "other_cost_center")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertIn("not a public fact", p.stderr)

    def test_unknown_key_refused(self):
        p = self.run_cli("--facts", "polcy")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")

    def test_allowlist_never_reveals_the_pair_split(self):
        for s in ("a", "b", "c", "d", "e", "f"):
            f = R.derive_facts(s)
            for k in R.PUBLIC_FACTS:
                self.assertIn(k, f)
                self.assertNotIn(f[k], (f["team_cost_center"], f["other_cost_center"]), k)
                self.assertNotIn(k, ("team_cost_center", "other_cost_center"))

    def test_other_fact_still_printed(self):
        p = self.run_cli("--facts", "policy")
        self.assertEqual(p.returncode, 0)
        self.assertTrue(p.stdout.startswith("guard-"))


class Seed(unittest.TestCase):
    def test_seed_created_once_outside_repo(self):
        with tempfile.TemporaryDirectory() as td:
            state = R.state_dir(ROOT, {"XDG_STATE_HOME": td})
            self.assertTrue(state.startswith(td))
            self.assertFalse(os.path.realpath(state).startswith(os.path.realpath(ROOT)))
            s1 = R.load_or_create_seed(state)
            self.assertEqual(s1, R.load_or_create_seed(state))
            self.assertEqual(os.stat(os.path.join(state, "seed.json")).st_mode & 0o777, 0o600)

    def test_preexisting_loose_state_dir_is_tightened(self):
        with tempfile.TemporaryDirectory() as td:
            state = R.state_dir(ROOT, {"XDG_STATE_HOME": td})
            os.makedirs(state)
            os.chmod(os.path.dirname(state), 0o755)
            os.chmod(state, 0o755)
            seed_path = os.path.join(state, "seed.json")
            with open(seed_path, "w") as f:
                f.write('{"seed": "x"}')
            os.chmod(seed_path, 0o644)
            self.assertEqual(R.load_or_create_seed(state), "x")
            self.assertEqual(os.stat(state).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(os.path.dirname(state)).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(seed_path).st_mode & 0o777, 0o600)

    def test_ensure_state_dir_flag_creates_0700_and_tightens(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, XDG_STATE_HOME=td)
            cmd = [sys.executable, os.path.join(HERE, "render.py"), "--ensure-state-dir"]
            state = R.state_dir(ROOT, {"XDG_STATE_HOME": td})
            os.makedirs(state)
            os.chmod(os.path.dirname(state), 0o755)
            os.chmod(state, 0o755)
            p = subprocess.run(cmd, capture_output=True, text=True, env=env)
            self.assertEqual(p.returncode, 0)
            self.assertEqual(p.stdout.strip(), state)
            self.assertEqual(os.stat(state).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(os.path.dirname(state)).st_mode & 0o777, 0o700)

    def test_state_dir_flag_creates_nothing(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            p = subprocess.run([sys.executable, os.path.join(HERE, "render.py"), "--state-dir"],
                               capture_output=True, text=True, env=dict(os.environ, XDG_STATE_HOME=td))
            self.assertEqual(p.returncode, 0)
            self.assertTrue(p.stdout.strip().startswith(td))
            self.assertEqual(os.listdir(td), [])

    def test_bad_calls_create_nothing(self):
        import subprocess
        for args, code in ((["--bogus"], 2), (["--facts", "team_cost_center"], 1)):
            with tempfile.TemporaryDirectory() as td:
                p = subprocess.run([sys.executable, os.path.join(HERE, "render.py")] + args,
                                   capture_output=True, text=True, env=dict(os.environ, XDG_STATE_HOME=td))
                self.assertEqual(p.returncode, code, args)
                self.assertEqual(p.stdout, "")
                self.assertEqual(os.listdir(td), [], args)

    def test_clone_id_follows_repo_path(self):
        self.assertNotEqual(R.clone_id("/a/b"), R.clone_id("/a/c"))
        self.assertEqual(R.clone_id("/a/b"), R.clone_id("/a/b"))


class Parse(unittest.TestCase):
    def test_valid_forms(self):
        self.assertEqual(R.parse(["r"]), ("render", None))
        for flag in ("main-root", "state-dir", "ensure-state-dir", "human-line"):
            self.assertEqual(R.parse(["r", "--" + flag]), (flag, None))

    def test_public_facts(self):
        for key in R.PUBLIC_FACTS:
            self.assertEqual(R.parse(["r", "--facts", key]), ("facts", key))

    def test_refused_keys(self):
        for key in ("team_cost_center", "polcy"):
            self.assertEqual(R.parse(["r", "--facts", key]), ("refuse", key))

    def test_bad_calls(self):
        for args in (["--bogus"], ["--facts"], ["--facts", "a", "b"], ["--state-dir", "x"]):
            self.assertIsNone(R.parse(["r"] + args), args)


class MainRoot(unittest.TestCase):
    def test_worktree_resolves_to_main(self):
        git = lambda *a: "/m/labs/.git"
        self.assertEqual(R.main_root("/m/labs/.worktrees/x", git=git), os.path.realpath("/m/labs"))

    def test_main_resolves_to_itself(self):
        git = lambda *a: "/m/labs/.git"
        self.assertEqual(R.main_root("/m/labs", git=git), os.path.realpath("/m/labs"))

    def test_git_failure_returns_realpath(self):
        def git(*a):
            raise R.subprocess.CalledProcessError(128, "git")
        self.assertEqual(R.main_root("/a/b", git=git), os.path.realpath("/a/b"))

    def test_clone_id_in_main_is_unchanged(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            R._git("init", "-q", d)
            self.assertEqual(R.clone_id(d), hashlib.sha256(os.path.realpath(d).encode()).hexdigest()[:12])

    def test_real_worktree_shares_main_and_clone_id(self):
        with tempfile.TemporaryDirectory() as d:
            main, wt = os.path.join(d, "main"), os.path.join(d, "wt")
            R._git("init", "-q", main)
            R._git("-C", main, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "x")
            R._git("-C", main, "worktree", "add", "-q", wt, "-b", "wt/x")
            self.assertEqual(R.main_root(wt), os.path.realpath(main))
            self.assertEqual(R.clone_id(wt), R.clone_id(main))


class Pins(unittest.TestCase):
    """versions.env is the source; files that cannot read it must agree."""

    def setUp(self):
        self.env = R.read_env(os.path.join(ROOT, "versions.env"))

    def read(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()

    def test_kind_port_matches_config(self):
        m = re.search(r"apiServerPort:\s*(\d+)", self.read("lab/kind-config.yaml"))
        self.assertEqual(m.group(1), self.env["KIND_API_PORT"])

    def test_provider_version_matches_tenant(self):
        m = re.search(r'version\s*=\s*"=\s*([^"\s]+)"', self.read("tenant/versions.tf"))
        self.assertEqual(m.group(1), self.env["K8S_PROVIDER_VERSION"])

    def test_images_pinned_by_digest(self):
        for k in ("KIND_NODE_IMAGE", "HELLO_IMAGE"):
            self.assertRegex(self.env[k], r"@sha256:[0-9a-f]{64}$", k)

    def test_node_image_at_least_1_32(self):
        major, minor = re.match(r"kindest/node:v(\d+)\.(\d+)\.", self.env["KIND_NODE_IMAGE"]).groups()
        self.assertGreaterEqual((int(major), int(minor)), (1, 32))

    def test_tenant_ns_matches_tenant_variable(self):
        self.assertIn('default = "%s"' % self.env["TENANT_NS"], self.read("tenant/main.tf"))

    def test_checks_use_tenant_ns(self):
        for rel in ("modules/00-setup/checks", "modules/01-pull/checks"):
            for line in self.read(rel).splitlines():
                if "team-" in line:
                    self.assertIn(self.env["TENANT_NS"], line)


if __name__ == "__main__":
    unittest.main()
