import itertools
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "skills/mobile-engineering/scripts"))
import manage
from route import INTENTS, route


class Routing(unittest.TestCase):
    def test_same_symptom_different_scope(self):
        self.assertEqual(route("fix")["target"], "mobile-investigate")
        self.assertEqual(route("fix", authorized=True)["target"], "mobile-bug-fix")
        self.assertEqual(route("fix", existing=True, authorized=True)["action"], "restore")

    def test_read_only_wins_even_over_existing_workpack(self):
        for intent in INTENTS:
            with self.subTest(intent=intent):
                self.assertEqual(route(intent, read_only=True, authorized=True, existing=True,
                                       document=True, explicit=True)["action"], "read-only")

    def test_new_feature_needs_all_three(self):
        for explicit, document, authorized in itertools.product((True, False), repeat=3):
            result = route("feature", explicit=explicit, document=document, authorized=authorized)
            expected = "preflight" if explicit and document and authorized else "hold"
            self.assertEqual(result["action"], expected, result)

    def test_resume_requires_real_pack(self):
        self.assertEqual(route("resume")["action"], "locate")
        self.assertEqual(route("resume", existing=True)["action"], "restore")

    def test_unknown_needs_clarification(self):
        self.assertEqual(route("unknown")["action"], "clarify")

    def test_specialists_resolve_in_installed_bundle(self):
        with tempfile.TemporaryDirectory() as dest:
            manage.install(Path(dest), apply=True)
            for intent, name in (("impact", "blast-radius"), ("compare", "cross-platform"), ("verify", "verify")):
                result = route(intent)
                self.assertEqual(result["target"], "mobile-" + name)
                self.assertEqual(result["action"], "read-only")
                self.assertTrue((Path(dest) / result["target"] / "SKILL.md").is_file())

    def test_verify_authorization_never_repairs(self):
        self.assertEqual(route("verify", authorized=True)["action"], "verify")
        self.assertEqual(route("verify", authorized=True, read_only=True)["action"], "read-only")
        for intent in ("compare", "impact"):
            self.assertEqual(route(intent, authorized=True)["action"], "read-only")

    def test_cli_no_workpack_or_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            example = Path(folder) / "App.kt"
            example.write_text("unchanged")
            cli = ROOT / "skills/mobile-engineering/scripts/route.py"
            raw = subprocess.check_output([sys.executable, str(cli), "fix", "--authorized",
                                           "--read-only"], cwd=folder)
            self.assertEqual(json.loads(raw)["target"], "mobile-investigate")
            self.assertEqual(list(Path(folder).iterdir()), [example])
            self.assertEqual(example.read_text(), "unchanged")


class Bundle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / "skills"

    def test_architect_guide_survives_standalone_delivery(self):
        manage.install(self.target, apply=True)
        delivery = self.target / "mobile-feature-delivery"
        guide = Path("references/design-review.md")
        source = (self.target / "mobile-architect" / guide).read_bytes()
        (self.target / "mobile-architect").rename(self.target.parent / "detached")
        self.assertEqual((delivery / guide).read_bytes(), source)
        self.assertEqual(route("design", authorized=True)["action"], "read-only")

    def test_reject_divergent_design_guide(self):
        root = self.target.parent
        shutil.copytree(ROOT / "principles", root / "principles")
        shutil.copytree(ROOT / "skills", self.target)
        manage.check(root)
        (self.target / "mobile-feature-delivery/references/design-review.md").write_text("old")
        with self.assertRaisesRegex(ValueError, "设计指南"):
            manage.check(root)

    def test_plan_never_writes(self):
        self.assertEqual(len(manage.install(self.target)), 12)
        self.assertFalse(self.target.exists())

    def test_install_twice_and_verify(self):
        self.assertEqual(len(manage.install(self.target, apply=True)), 12)
        before = {p: p.stat().st_mtime_ns for p in self.target.rglob("*")}
        self.assertEqual(manage.install(self.target, apply=True), [])
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.target.rglob("*")})
        manage.install(self.target, verify=True)

    def test_conflict_prevents_entire_install(self):
        local = self.target / "mobile-feature-delivery" / "SKILL.md"
        local.parent.mkdir(parents=True)
        local.write_text("local edits")
        with self.assertRaises(ValueError):
            manage.install(self.target, apply=True)
        self.assertEqual(local.read_text(), "local edits")
        self.assertEqual(list(self.target.iterdir()), [local.parent])

    def test_link_refused(self):
        self.target.mkdir()
        (self.target / "mobile-bug-fix").symlink_to(self.target / "missing")
        with self.assertRaises(ValueError):
            manage.install(self.target, apply=True)

    def test_verify_missing_and_drift(self):
        with self.assertRaises(ValueError):
            manage.install(self.target, verify=True)
        manage.install(self.target, apply=True)
        (self.target / "mobile-investigate/references/scope.md").write_text("changed")
        with self.assertRaises(ValueError):
            manage.install(self.target, verify=True)

    def test_installed_entrypoint_and_old_workpack_suite(self):
        manage.install(self.target, apply=True)
        router = self.target / "mobile-engineering/scripts/route.py"
        data = subprocess.check_output([sys.executable, str(router), "resume", "--existing"])
        chosen = self.target / json.loads(data)["target"]
        subprocess.run([sys.executable, "-B", str(chosen / "scripts/test_check_workpack.py")],
                       check=True, cwd=self.target)


if __name__ == "__main__":
    unittest.main()
