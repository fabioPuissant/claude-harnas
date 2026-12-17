"""Tests of the installer: python3 -m unittest discover -s tests -v"""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / "kit"))

from kit_lib.cli import CommandLine  # noqa: E402
from kit_lib.installer import Installer, Kind  # noqa: E402
from kit_lib.manifest import Manifest  # noqa: E402
from kit_lib.payload import Payload  # noqa: E402


class KitTestCase(unittest.TestCase):
    """Works on a copy of the kit so tests can change the payload (new kit versions)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.kit = self.tmp / "kit"
        shutil.copytree(KIT, self.kit, ignore=self._ignore)
        self.target = self.tmp / "repo"
        self.target.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    @staticmethod
    def _ignore(folder, names):
        skip = {"__pycache__", ".git"}
        if Path(folder) == KIT:
            skip.add("tests")  # the kit's own tests, not the payload's harness tests
        return [n for n in names if n in skip]

    def install(self, force=False, name=None):
        installer = Installer(Payload(self.kit), self.target, name, force)
        plan = installer.plan()
        installer.apply(plan)
        return plan

    def managed(self, rel):
        return self.kit / "payload" / "managed" / rel

    def new_kit_version(self, version="1.1.0"):
        (self.kit / "VERSION").write_text(version + "\n")

    def read(self, rel):
        return (self.target / rel).read_text()


class FreshInstallTests(KitTestCase):
    def test_installs_managed_seed_and_merged_files(self):
        self.install(name="Shop")
        for rel in ("scripts/harness/harness.py", ".claude/skills/new-spec/SKILL.md", ".claude/hooks/hook_runner.py",
                    "_docs/architecture.md", ".claude/harness.json", "_spec/_templates/spec.md"):
            self.assertTrue((self.target / rel).exists(), rel)
        self.assertTrue(self.read("CLAUDE.md").startswith("# Shop\n"))
        self.assertIn("@_docs/project.md", self.read("CLAUDE.md"))
        self.assertIn("harness-guide.md", self.read("README.md"))
        self.assertIn(".claude/harness-state/", self.read(".gitignore"))
        settings = json.loads(self.read(".claude/settings.json"))
        self.assertIn("SessionStart", settings["hooks"])

    def test_manifest_records_version_and_managed_files_only(self):
        self.install()
        manifest = Manifest.load(self.target)
        self.assertEqual(manifest.version, Payload(self.kit).version)
        self.assertIn("scripts/harness/harness.py", manifest.files)
        self.assertNotIn("_docs/architecture.md", manifest.files)  # seed: project-owned

    def test_second_run_changes_nothing(self):
        self.install()
        plan = self.install()
        self.assertEqual(plan.changes, [])

    def test_installed_harness_passes_its_own_tests(self):
        import subprocess
        self.install()
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "scripts/harness/tests"],
                                cwd=self.target, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])


class ExistingRepoTests(KitTestCase):
    def test_existing_claude_md_is_kept_and_block_appended(self):
        (self.target / "CLAUDE.md").write_text("# Legacy\n\nAlways use tabs.\n")
        self.install()
        text = self.read("CLAUDE.md")
        self.assertTrue(text.startswith("# Legacy\n\nAlways use tabs.\n"))
        self.assertIn("CLAUDE-HARNESS:BEGIN", text)

    def test_block_is_replaced_not_duplicated_on_upgrade(self):
        (self.target / "CLAUDE.md").write_text("# Legacy\n\nmine\n")
        self.install()
        fragment = self.kit / "payload" / "merge" / "CLAUDE.md"
        fragment.write_text(fragment.read_text() + "\nNEW RULE\n")
        self.new_kit_version()
        self.install()
        text = self.read("CLAUDE.md")
        self.assertEqual(text.count("CLAUDE-HARNESS:BEGIN"), 1)
        self.assertIn("NEW RULE", text)
        self.assertIn("mine", text)

    def test_existing_settings_keep_own_hooks_and_permissions(self):
        (self.target / ".claude").mkdir()
        (self.target / ".claude/settings.json").write_text(json.dumps({
            "model": "opus",
            "permissions": {"allow": ["Bash(make:*)"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "./lint.sh"}]}]},
        }))
        self.install()
        self.install()  # idempotent: harness hooks not duplicated
        settings = json.loads(self.read(".claude/settings.json"))
        self.assertEqual(settings["model"], "opus")
        self.assertIn("Bash(make:*)", settings["permissions"]["allow"])
        commands = [h["command"] for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertIn("./lint.sh", commands)
        self.assertEqual(sum("hook_runner.py" in c for c in commands), 1)

    def test_existing_gitignore_kept(self):
        (self.target / ".gitignore").write_text("node_modules/\n")
        self.install()
        self.install()
        text = self.read(".gitignore")
        self.assertTrue(text.startswith("node_modules/\n"))
        self.assertEqual(text.count("claude-harness (managed) >>>"), 1)

    def test_clashing_skill_is_not_overwritten_without_force(self):
        own = self.target / ".claude/skills/triage/SKILL.md"
        own.parent.mkdir(parents=True)
        own.write_text("my own triage")
        plan = self.install()
        self.assertEqual(own.read_text(), "my own triage")
        self.assertIn(".claude/skills/triage/SKILL.md", [a.path for a in plan.of(Kind.CONFLICT)])

    def test_force_replaces_with_backup(self):
        own = self.target / ".claude/skills/triage/SKILL.md"
        own.parent.mkdir(parents=True)
        own.write_text("my own triage")
        self.install(force=True)
        self.assertNotEqual(own.read_text(), "my own triage")
        self.assertEqual((own.parent / "SKILL.md.bak").read_text(), "my own triage")

    def test_existing_seed_file_is_never_touched(self):
        (self.target / "_docs").mkdir()
        (self.target / "_docs/architecture.md").write_text("ours")
        self.install()
        self.assertEqual(self.read("_docs/architecture.md"), "ours")


class UpgradeTests(KitTestCase):
    def test_unmodified_managed_file_is_updated(self):
        self.install()
        self.managed("_docs/testing.md").write_text("new testing rules")
        self.new_kit_version()
        plan = self.install()
        self.assertEqual(self.read("_docs/testing.md"), "new testing rules")
        self.assertIn("_docs/testing.md", [a.path for a in plan.of(Kind.UPDATE)])
        self.assertEqual(Manifest.load(self.target).version, "1.1.0")

    def test_locally_modified_file_is_kept_and_reported(self):
        self.install()
        (self.target / "_docs/testing.md").write_text("our tweak")
        self.managed("_docs/testing.md").write_text("new testing rules")
        plan = self.install()
        self.assertEqual(self.read("_docs/testing.md"), "our tweak")
        self.assertIn("_docs/testing.md", [a.path for a in plan.of(Kind.CONFLICT)])
        # still reported on the next run: the record keeps the originally installed version
        self.assertIn("_docs/testing.md", [a.path for a in self.install().of(Kind.CONFLICT)])

    def test_file_dropped_from_kit_is_removed_if_unchanged(self):
        self.install()
        self.managed("_docs/testing.md").unlink()
        self.install()
        self.assertFalse((self.target / "_docs/testing.md").exists())
        self.assertNotIn("_docs/testing.md", Manifest.load(self.target).files)

    def test_file_dropped_from_kit_is_kept_if_changed(self):
        self.install()
        (self.target / "_docs/testing.md").write_text("ours")
        self.managed("_docs/testing.md").unlink()
        self.install()
        self.assertEqual(self.read("_docs/testing.md"), "ours")

    def test_specs_and_project_files_are_never_touched(self):
        self.install()
        spec = self.target / "_spec/shop/spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("spec")
        (self.target / "_docs/project.md").write_text("project")
        self.new_kit_version()
        self.install(force=True)
        self.assertEqual(spec.read_text(), "spec")
        self.assertEqual(self.read("_docs/project.md"), "project")


class CommandLineTests(KitTestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = CommandLine(self.kit).run(list(argv))
        return code, out.getvalue()

    def test_dry_run_writes_nothing(self):
        code, out = self.run_cli(str(self.target), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would be", out)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_conflicts_give_exit_code_3(self):
        own = self.target / ".claude/skills/triage/SKILL.md"
        own.parent.mkdir(parents=True)
        own.write_text("mine")
        code, out = self.run_cli(str(self.target))
        self.assertEqual(code, 3)
        self.assertIn("needs your attention", out)

    def test_status_reports_versions(self):
        self.run_cli(str(self.target))
        code, out = self.run_cli("status", str(self.target))
        self.assertEqual(code, 0)
        self.assertIn("Installed version: " + Payload(self.kit).version, out)


class JsonAndTakeTests(KitTestCase):
    """What the /install-harness skill relies on: a JSON plan and per-file conflict decisions."""

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = CommandLine(self.kit).run(list(argv))
        return code, out.getvalue()

    def own_skill(self):
        path = self.target / ".claude/skills/triage/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("my own triage")
        return path

    def test_status_json_lists_conflicts_with_kit_source(self):
        self.own_skill()
        code, out = self.run_cli("status", str(self.target), "--json")
        plan = json.loads(out)
        self.assertEqual(code, 0)
        self.assertIsNone(plan["installed_version"])
        self.assertFalse(plan["applied"])
        self.assertEqual([c["path"] for c in plan["conflicts"]], [".claude/skills/triage/SKILL.md"])
        self.assertTrue(Path(plan["conflicts"][0]["kit_source"]).is_file())
        self.assertFalse((self.target / "scripts").exists())

    def test_take_replaces_only_the_named_file_with_a_backup(self):
        mine = self.own_skill()
        other = self.target / ".claude/skills/new-spec/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_text("my own new-spec")
        code, out = self.run_cli(str(self.target), "--json", "--take", ".claude/skills/triage/SKILL.md")
        plan = json.loads(out)
        self.assertEqual(code, 3)                                   # new-spec still conflicts, kept
        self.assertTrue(plan["applied"])
        self.assertNotEqual(mine.read_text(), "my own triage")
        self.assertEqual((mine.parent / "SKILL.md.bak").read_text(), "my own triage")
        self.assertEqual(other.read_text(), "my own new-spec")

    def test_take_of_a_file_without_conflict_is_refused(self):
        code, _ = self.run_cli(str(self.target), "--take", ".claude/skills/triage/SKILL.md")
        self.assertEqual(code, 2)
        self.assertFalse((self.target / "scripts").exists())

    def test_upgrade_json_carries_release_notes(self):
        self.run_cli(str(self.target))
        path = self.managed(".claude/skills/new-spec/SKILL.md")
        path.write_text(path.read_text() + "\nchanged\n")
        major, minor, _ = (int(x) for x in Payload(self.kit).version.split("."))
        version = f"{major}.{minor + 1}.0"
        self.new_kit_version(version)
        notes = self.kit / "CHANGELOG.md"
        text = notes.read_text(); first = text.index("## [")
        notes.write_text(text[:first] + f"## [{version}] — 2026-12-14\n\n### Upgrade notes\n- do X\n\n" + text[first:])
        self.run_cli("release")
        plan = json.loads(self.run_cli("status", str(self.target), "--json")[1])
        self.assertEqual([n["version"] for n in plan["release_notes"]], [version])
        self.assertIn("do X", plan["release_notes"][0]["markdown"])


class KitSourceTests(KitTestCase):
    """What /upgrade-harness relies on: the project knows where its kit comes from."""

    URL = "git@example.com:team/claude-harness.git"

    def give_kit_a_remote(self):
        subprocess.run(["git", "init", "-q", str(self.kit)], check=True)
        subprocess.run(["git", "-C", str(self.kit), "remote", "add", "origin", self.URL], check=True)

    def test_manifest_records_the_kit_remote(self):
        self.give_kit_a_remote()
        self.install()
        self.assertEqual(Manifest.load(self.target).source, self.URL)
        self.assertEqual(json.loads(self.read(Manifest.RELATIVE_PATH))["source"], self.URL)

    def test_known_source_is_kept_when_the_kit_has_no_remote(self):
        self.give_kit_a_remote()
        self.install()
        shutil.rmtree(self.kit / ".git")
        self.install()
        self.assertEqual(Manifest.load(self.target).source, self.URL)

    def test_no_remote_no_source(self):
        self.install()
        self.assertIsNone(Manifest.load(self.target).source)
        self.assertNotIn("source", json.loads(self.read(Manifest.RELATIVE_PATH)))

    def test_status_json_names_the_kit(self):
        self.give_kit_a_remote()
        out = io.StringIO()
        with redirect_stdout(out):
            CommandLine(self.kit).run(["status", str(self.target), "--json"])
        kit = json.loads(out.getvalue())["kit"]
        self.assertEqual(kit, {"root": str(self.kit), "source": self.URL})


class ReleaseTests(KitTestCase):
    """Every payload change is a release: version, release notes, lock."""

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        from contextlib import redirect_stderr
        with redirect_stdout(out), redirect_stderr(err):
            code = CommandLine(self.kit).run(list(argv))
        return code, out.getvalue() + err.getvalue()

    def change_payload(self):
        path = self.managed(".claude/skills/new-spec/SKILL.md")
        path.write_text(path.read_text() + "\nchanged\n")

    def add_notes(self, version):
        notes = self.kit / "CHANGELOG.md"
        text = notes.read_text()
        first = text.index("## [")
        notes.write_text(text[:first] + f"## [{version}] — 2026-12-14\n\n### Fixed\n- something\n\n" + text[first:])

    def next_versions(self):
        """Two versions above the kit's current one: (next patch, next minor)."""
        major, minor, patch = (int(x) for x in Payload(self.kit).version.split("."))
        return f"{major}.{minor}.{patch + 1}", f"{major}.{minor + 1}.0"

    def test_the_kit_itself_is_released(self):
        from kit_lib.release import Release
        self.assertEqual(Release(KIT).problems(), [])

    def test_installer_or_kit_skill_change_needs_a_release_too(self):
        for rel in ("kit/kit_lib/cli.py", ".claude/skills/install-harness/SKILL.md"):
            path = self.kit / rel
            original = path.read_text()
            path.write_text(original + "\n# changed\n")
            self.assertEqual(self.run_cli("check")[0], 1, rel)
            path.write_text(original)
        self.assertEqual(self.run_cli("check")[0], 0)

    def test_payload_change_without_release_is_refused(self):
        self.change_payload()
        code, out = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("kit changed after", out)
        code, out = self.run_cli(str(self.target))
        self.assertEqual(code, 4)
        self.assertFalse((self.target / "scripts").exists())

    def test_release_needs_a_higher_version_and_notes(self):
        self.change_payload()
        self.assertEqual(self.run_cli("release")[0], 1)          # same version, different payload
        patch, _ = self.next_versions()
        self.new_kit_version(patch)
        code, out = self.run_cli("release")
        self.assertEqual(code, 1)                                 # no notes yet
        self.assertIn(f"release notes for {patch}", out)
        self.add_notes(patch)
        self.assertEqual(self.run_cli("release")[0], 0)
        self.assertEqual(self.run_cli("check")[0], 0)

    def test_release_notes_are_installed_and_shown_on_upgrade(self):
        installed_version = Payload(self.kit).version
        self.assertEqual(self.run_cli(str(self.target))[0], 0)
        installed = self.read("_docs/harness-release-notes.md")
        self.assertIn("## [" + installed_version + "]", installed)
        self.change_payload()
        _, minor = self.next_versions()
        self.new_kit_version(minor)
        self.add_notes(minor)
        self.run_cli("release")
        code, out = self.run_cli(str(self.target))
        self.assertEqual(code, 0)
        self.assertIn("Release notes since " + installed_version, out)
        self.assertIn(f"## [{minor}]", out)
        self.assertNotIn(f"## [{installed_version}]", out)


if __name__ == "__main__":
    unittest.main()
