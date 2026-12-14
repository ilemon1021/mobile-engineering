import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for folder in ("scripts", "skills/mobile-engineering/scripts", "skills/mobile-swarm/scripts",
               "skills/mobile-performance/scripts"):
    sys.path.insert(0, str(ROOT / folder))
import manage
import release
from route import route
from plan import plan
from compare import compare


def example(skill, name):
    ref = ROOT / "skills" / skill / "references" / name
    return json.loads(ref.read_text().split("```json")[1].split("```")[0])


class Routes(unittest.TestCase):
    def test_read_only_specialists(self):
        for intent, skill in (("design", "architect"), ("review", "code-review"), ("swarm", "swarm")):
            result = route(intent, authorized=True)
            self.assertEqual(result["target"], "mobile-" + skill)
            self.assertEqual(result["action"], "read-only")

    def test_write_requires_intent(self):
        for intent in ("refactor", "performance"):
            self.assertEqual(route(intent)["action"], "read-only")
            result = route(intent, authorized=True)
            self.assertEqual(result["target"], "mobile-" + intent)
            self.assertEqual(result["action"], intent)
            self.assertEqual(route(intent, authorized=True, existing=True)["action"], "restore")

    def test_all_installed_modules_reachable(self):
        from route import INTENTS
        targets = {route(i, explicit=True, document=True, authorized=True)["target"] for i in INTENTS}
        self.assertNotIn("mobile-engineering", targets)
        self.assertEqual(targets - {"standard"}, set(manage.SKILLS) - {"mobile-engineering"})


class Coordination(unittest.TestCase):
    def setUp(self):
        self.args = example("mobile-swarm", "plan.md")

    def test_no_implicit_delegation(self):
        self.assertEqual(plan(self.args)["mode"], "plan-only")
        self.args.update(implementation_allowed=True, host_supports_delegation=True)
        self.assertEqual(plan(self.args)["mode"], "serial")
        self.args.update(delegation_allowed=True, host_supports_delegation=False)
        self.assertEqual(plan(self.args)["mode"], "serial")
        self.args.update(host_supports_delegation=True)
        self.assertEqual(plan(self.args)["mode"], "parallel")

    def test_roles_and_single_platform(self):
        self.args.update(platforms=["HarmonyOS"], writes={"HarmonyOS": ["entry"]},
                         implementation_allowed=True, delegation_allowed=True,
                         host_supports_delegation=True)
        result = plan(self.args)
        self.assertEqual(result["mode"], "serial")
        self.assertEqual(result["jobs"][0]["role"], "harmony-agent")
        for role in [result["review"], result["jobs"][0]["role"]]:
            self.assertTrue((ROOT / "skills/mobile-swarm/references" / (role + ".md")).is_file())

    def test_overlap_and_escape(self):
        for path in ("android/app/src", "ANDROID/app", "android/app/src/foo", "shared",
                     "docs/requirements/feature", "../other", "/etc", ".git/config", "src/*", "."):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.args["writes"]["iOS"] = [path]
                plan(self.args)

    def test_undeclared_platform(self):
        self.args["writes"]["HarmonyOS"] = ["entry"]
        with self.assertRaises(ValueError):
            plan(self.args)

    def test_cli_refuses_conflicts(self):
        self.args["shared"] = ["ios"]
        result = subprocess.run([sys.executable, "-B", str(ROOT / "skills/mobile-swarm/scripts/plan.py")],
                                input=json.dumps(self.args), text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("重叠", result.stderr)


class Performance(unittest.TestCase):
    def setUp(self):
        self.args = example("mobile-performance", "samples.md")

    def test_summary_and_direction(self):
        result = compare(self.args)
        self.assertEqual(result["median_delta"], -7)
        self.assertEqual(result["after"]["p95"], 97)
        self.assertAlmostEqual(result["median_improvement_pct"], 700/103)
        self.args["direction"] = "higher"
        self.assertAlmostEqual(compare(self.args)["median_improvement_pct"], -700/103)

    def test_reject_different_conditions(self):
        self.args["after"]["conditions"]["mode"] = "debug"
        with self.assertRaises(ValueError):
            compare(self.args)

    def test_invalid_readings(self):
        for values in ([], [-1], [True], ["3"], [float("nan")], [float("inf")]):
            self.args["before"]["samples"] = values
            with self.assertRaises(ValueError):
                compare(self.args)

    def test_zero_baseline(self):
        self.args["before"]["samples"] = [0]
        self.assertIsNone(compare(self.args)["median_improvement_pct"])

    def test_tail_regression(self):
        self.args["after"]["samples"] = [80] * 18 + [150, 210]
        result = compare(self.args)
        self.assertEqual(result["after"]["p95"], 150)
        self.assertTrue(any("反向" in warning for warning in result["warnings"]))


class Publishing(unittest.TestCase):
    def test_manifest_reproducible(self):
        files = release.payload(ROOT)
        self.assertEqual(files, release.payload(ROOT))
        manifest = json.loads(files["manifest.json"])
        self.assertEqual(set(manifest["skills"]), set(manage.SKILLS))
        self.assertEqual(set(manifest["sha256"]), set(files) - {"manifest.json"})
        self.assertFalse(any(name.startswith((".git", "dist/")) for name in files))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name) / "skills"
        self.old = self.target / "mobile-feature-delivery"
        self.old.mkdir(parents=True)
        (self.old / "SKILL.md").write_text("fixture")

    def test_local_changes_protected(self):
        with self.assertRaises(ValueError):
            manage.upgrade(self.target)
        self.assertEqual((self.old / "SKILL.md").read_text(), "fixture")

    def legacy(self):
        original = Path.read_text
        snapshot = json.dumps(manage.digest(self.old))
        def read(p, *args, **kwargs):
            if p.name == "legacy-1.7.1.json":
                return snapshot
            return original(p, *args, **kwargs)
        return patch.object(Path, "read_text", read)

    def test_upgrade_backup(self):
        with self.legacy():
            saved = manage.upgrade(self.target)
        self.assertEqual((saved / "SKILL.md").read_text(), "fixture")
        self.assertNotIn(self.target, saved.parents)
        manage.install(self.target, verify=True)

    def test_rollback_on_final_check_failure(self):
        original = manage.install
        def fail(target, **kwargs):
            if target == self.target and kwargs.get("verify"):
                raise ValueError("simulated failure")
            return original(target, **kwargs)
        with self.legacy(), patch.object(manage, "install", fail), self.assertRaises(ValueError):
            manage.upgrade(self.target)
        self.assertEqual(list(self.target.iterdir()), [self.old])
        self.assertEqual((self.old / "SKILL.md").read_text(), "fixture")
