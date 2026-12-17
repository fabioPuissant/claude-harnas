"""Tests of the harness itself: python3 -m unittest discover -s scripts/harness/tests -v"""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
PROJECT = HERE.parents[3]

from harness_lib import Harness, HarnessError  # noqa: E402
from harness_lib.config import Clock  # noqa: E402
from harness_lib.model import SliceStatus, SpecKind, SpecStatus  # noqa: E402
from harness_lib.render import StateBlock  # noqa: E402
from harness_lib.testing import TestOutcome  # noqa: E402


class FixedClock(Clock):
    def __init__(self):
        self.current = datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc)

    def now(self):
        self.current += timedelta(seconds=1)
        return self.current


class FakeRunner:
    """Pretends to run the suite; result is decided by the test."""

    def __init__(self):
        self.passing = True
        self.configured = True
        self.calls = 0

    def run(self):
        self.calls += 1
        return TestOutcome(0 if self.passing else 1, "Executed 3 tests" if self.passing else "1 failure")


class FakeVcs:
    """In-memory git: a branch name, a list of dirty paths, known branches."""

    def __init__(self, branch="feature/disk-scan"):
        self.repository = True
        self.branch = branch
        self.dirty = []
        self.branches = {"main", branch}

    def is_repository(self):
        return self.repository

    def current_branch(self):
        return self.branch

    def uncommitted_paths(self):
        return list(self.dirty)

    def branch_exists(self, name):
        return name in self.branches

    def create_branch(self, name):
        self.branches.add(name)
        self.branch = name


class HarnessTestCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "CLAUDE.md").write_text("x")
        shutil.copytree(PROJECT / "_spec" / "_templates", self.root / "_spec" / "_templates")
        self.runner = FakeRunner()
        self.vcs = FakeVcs()
        self.harness = Harness(self.root, clock=FixedClock(), runner=self.runner, vcs=self.vcs)

    def tearDown(self):
        shutil.rmtree(self.root)

    # helpers ---------------------------------------------------------------
    def write_criteria(self, spec, rows):
        """rows: [(id, text, slice)] — replaces the template's acceptance criteria table rows."""
        text = spec.spec_md.read_text()
        table = "\n".join(f"| {i} | {t} | {n:02d} |" for i, t, n in rows)
        text = text.replace("| AC-1 | | 01 |", table)
        spec.spec_md.write_text(text)

    def approve(self, feature="disk-scan"):
        h = self.harness
        h.tokens.issue(f"approve:{feature}", None, "Ada", "", "s")
        return h.specs.approve_plan(h.repository.get(feature))

    def ready_spec(self, slices=2):
        h = self.harness
        spec = h.specs.create("disk-scan", "Disk scan")
        for i in range(slices):
            h.specs.add_slice(spec, f"Slice {i + 1}")
        self.write_criteria(spec, [(f"AC-{i + 1}", f"User sees result {i + 1}", i + 1) for i in range(slices)])
        self.approve()
        return h.repository.get("disk-scan")

    def finish_slices(self, count):
        h = self.harness
        for number in range(1, count + 1):
            spec = self.build_to_awaiting(number)
            h.tokens.issue("disk-scan", number, "Ada", "", "s")
            h.slices.signoff(spec, number)
        return h.repository.get("disk-scan")

    def clean_up(self, session="c"):
        h = self.harness
        spec = h.repository.get("disk-scan")
        h.specs.start_cleanup(spec, session)
        spec = h.repository.get("disk-scan")
        h.tests.run(spec, None, "cleanup")
        (spec.folder / "cleanup.md").write_text("removed 3 comments")
        h.specs.record_cleanup(spec, "cleanup.md")
        return h.repository.get("disk-scan")

    def write_source(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def build_to_awaiting(self, number=1):
        h = self.harness
        spec = h.repository.get("disk-scan")
        h.slices.start(spec, number)
        self.write_source(f"Tests/T{number}Tests.swift", f"test {number}")
        self.runner.passing = False
        h.tests.run(spec, number, "red")
        h.slices.record_red(spec, number, "fails as expected")
        self.write_source(f"Sources/S{number}.swift", f"impl {number}")
        self.runner.passing = True
        report = f"slices/{number:02d}-eval.md"
        (spec.folder / report).write_text("PASS")
        h.slices.record_evaluation(spec, number, "PASS", report)
        h.tests.run(spec, number, "final")
        h.slices.submit(spec, number)
        return spec


class SpecLifecycleTests(HarnessTestCase):
    def test_create_renders_state_block_into_spec_md(self):
        spec = self.harness.specs.create("disk-scan", "Disk scan")
        text = spec.spec_md.read_text()
        self.assertIn("HARNESS:STATE:BEGIN", text)
        self.assertIn("`DRAFT`", text)

    def test_rejects_invalid_feature_name(self):
        with self.assertRaises(HarnessError):
            self.harness.specs.create("Disk Scan", "x")

    def test_plan_cannot_be_approved_without_slices(self):
        spec = self.harness.specs.create("disk-scan", "Disk scan")
        with self.assertRaises(HarnessError):
            self.harness.specs.approve_plan(spec)

    def test_add_slice_creates_numbered_file(self):
        spec = self.harness.specs.create("disk-scan", "Disk scan")
        item = self.harness.specs.add_slice(spec, "Walking skeleton")
        self.assertEqual(item.file, "slices/01-walking-skeleton.md")
        self.assertTrue((spec.folder / item.file).exists())


class SliceGateTests(HarnessTestCase):
    def test_cannot_start_slice_while_spec_is_draft(self):
        spec = self.harness.specs.create("disk-scan", "Disk scan")
        self.harness.specs.add_slice(spec, "One")
        with self.assertRaises(HarnessError):
            self.harness.slices.start(spec, 1)

    def test_slices_are_built_in_order(self):
        spec = self.ready_spec()
        with self.assertRaises(HarnessError):
            self.harness.slices.start(spec, 2)

    def test_red_must_actually_fail(self):
        spec = self.ready_spec()
        self.harness.slices.start(spec, 1)
        self.runner.passing = True
        self.harness.tests.run(spec, 1, "red")
        with self.assertRaises(HarnessError):
            self.harness.slices.record_red(spec, 1, "should not be accepted")

    def test_submit_requires_evaluation_pass(self):
        spec = self.ready_spec()
        h = self.harness
        h.slices.start(spec, 1)
        self.runner.passing = False
        h.tests.run(spec, 1, "red")
        h.slices.record_red(spec, 1, "ok")
        self.runner.passing = True
        h.tests.run(spec, 1, "final")
        with self.assertRaises(HarnessError):
            h.slices.submit(spec, 1)

    def test_submit_requires_green_for_current_code(self):
        spec = self.ready_spec()
        h = self.harness
        h.slices.start(spec, 1)
        self.runner.passing = False
        h.tests.run(spec, 1, "red")
        h.slices.record_red(spec, 1, "ok")
        (spec.folder / "slices/e.md").write_text("PASS")
        h.slices.record_evaluation(spec, 1, "PASS", "slices/e.md")
        self.runner.passing = True
        h.tests.run(spec, 1, "final")
        self.write_source("Sources/Late.swift", "changed after green")
        with self.assertRaises(HarnessError):
            h.slices.submit(spec, 1)

    def test_submit_refuses_modified_red_tests_without_ack(self):
        spec = self.ready_spec()
        h = self.harness
        h.slices.start(spec, 1)
        self.write_source("Tests/ATests.swift", "strict")
        self.runner.passing = False
        h.tests.run(spec, 1, "red")
        h.slices.record_red(spec, 1, "ok")
        self.write_source("Tests/ATests.swift", "weakened")
        (spec.folder / "slices/e.md").write_text("PASS")
        h.slices.record_evaluation(spec, 1, "PASS", "slices/e.md")
        self.runner.passing = True
        h.tests.run(spec, 1, "final")
        with self.assertRaises(HarnessError):
            h.slices.submit(spec, 1)
        h.slices.submit(spec, 1, acknowledge_test_changes=True)
        self.assertEqual(spec.ledger.slice(1).status, SliceStatus.AWAITING_SIGNOFF)


class SignoffTests(HarnessTestCase):
    def test_signoff_without_human_token_is_refused(self):
        self.ready_spec()
        spec = self.build_to_awaiting(1)
        with self.assertRaises(HarnessError):
            self.harness.slices.signoff(spec, 1)

    def test_signoff_with_token_marks_done_and_records_it(self):
        self.ready_spec()
        spec = self.build_to_awaiting(1)
        self.harness.tokens.issue("disk-scan", 1, "Ada", "looks good", "s1")
        self.harness.slices.signoff(spec, 1)
        item = spec.ledger.slice(1)
        self.assertEqual(item.status, SliceStatus.DONE)
        self.assertIn("signed off by **Ada**", spec.spec_md.read_text())

    def test_token_is_single_use(self):
        self.harness.tokens.issue("disk-scan", 1, "Ada", "", "s1")
        self.harness.tokens.consume("disk-scan", 1)
        with self.assertRaises(HarnessError):
            self.harness.tokens.consume("disk-scan", 1)

    def test_signoff_refused_when_code_changed_after_green(self):
        self.ready_spec()
        spec = self.build_to_awaiting(1)
        self.write_source("Sources/Sneaky.swift", "x")
        self.harness.tokens.issue("disk-scan", 1, "Ada", "", "s1")
        with self.assertRaises(HarnessError):
            self.harness.slices.signoff(spec, 1)

    def test_spec_completes_only_after_all_slices_and_final_green_run(self):
        h = self.harness
        self.ready_spec(slices=2)
        spec = self.build_to_awaiting(1)
        h.tokens.issue("disk-scan", 1, "Ada", "", "s")
        h.slices.signoff(spec, 1)
        h.tokens.issue("disk-scan", None, "Ada", "", "s")
        with self.assertRaises(HarnessError):
            h.specs.signoff(h.repository.get("disk-scan"))
        spec = self.build_to_awaiting(2)
        h.tokens.issue("disk-scan", 2, "Ada", "", "s")
        h.slices.signoff(spec, 2)
        self.clean_up()
        h.tokens.issue("disk-scan", None, "Ada", "ship it", "s")
        spec = h.repository.get("disk-scan")
        h.specs.signoff(spec)
        self.assertEqual(spec.ledger.status, SpecStatus.COMPLETE)
        self.assertIn("✅ **COMPLETE**", spec.spec_md.read_text())

    def test_spec_signoff_refused_when_final_suite_is_red(self):
        h = self.harness
        self.ready_spec(slices=1)
        spec = self.build_to_awaiting(1)
        h.tokens.issue("disk-scan", 1, "Ada", "", "s")
        h.slices.signoff(spec, 1)
        self.clean_up()
        h.tokens.issue("disk-scan", None, "Ada", "", "s")
        self.runner.passing = False
        with self.assertRaises(HarnessError):
            h.specs.signoff(h.repository.get("disk-scan"))
        self.assertNotEqual(h.repository.get("disk-scan").ledger.status, SpecStatus.COMPLETE)


class PromptGateTests(HarnessTestCase):
    def transcript(self, *prompts):
        path = self.root / "t.jsonl"
        path.write_text("\n".join(
            json.dumps({"type": "user", "message": {"role": "user", "content": p}}) for p in prompts))
        return str(path)

    def test_build_slice_in_fresh_chat_binds_session(self):
        self.ready_spec()
        decision = self.harness.prompt_gate().evaluate(
            {"prompt": "/build-slice 1", "session_id": "abc", "transcript_path": None})
        self.assertTrue(decision.allow)
        self.assertIn("abc", self.harness.repository.get("disk-scan").ledger.slice(1).sessions)

    def test_build_slice_in_used_chat_is_blocked(self):
        self.ready_spec()
        decision = self.harness.prompt_gate().evaluate(
            {"prompt": "/build-slice 1", "session_id": "abc",
             "transcript_path": self.transcript("fix the readme please")})
        self.assertFalse(decision.allow)

    def test_system_reminders_and_same_command_do_not_count_as_use(self):
        self.ready_spec()
        decision = self.harness.prompt_gate().evaluate(
            {"prompt": "/build-slice 1", "session_id": "abc",
             "transcript_path": self.transcript("<system-reminder>ctx</system-reminder>",
                                                "<command-name>/build-slice</command-name><command-args>1</command-args>")})
        self.assertTrue(decision.allow)

    def test_second_slice_in_same_chat_is_blocked(self):
        self.ready_spec()
        gate = self.harness.prompt_gate()
        gate.evaluate({"prompt": "/build-slice 1", "session_id": "abc"})
        decision = gate.evaluate({"prompt": "/build-slice 2", "session_id": "abc"})
        self.assertFalse(decision.allow)

    def test_signoff_command_issues_token(self):
        self.ready_spec()
        self.build_to_awaiting(1)
        decision = self.harness.prompt_gate().evaluate(
            {"prompt": "/signoff-slice 1 great work", "session_id": "abc"})
        self.assertTrue(decision.allow)
        token = self.harness.tokens.consume("disk-scan", 1)
        self.assertEqual(token.note, "great work")


class PreflightTests(HarnessTestCase):
    """Branch naming, clean tree and green last record gate every spec / slice start."""

    # -- branch ----------------------------------------------------------------
    def test_new_spec_on_wrong_branch_is_blocked(self):
        self.vcs.branch = "main"
        with self.assertRaises(HarnessError) as ctx:
            self.harness.specs.create("disk-scan", "Disk scan")
        self.assertIn("feature/disk-scan", str(ctx.exception))

    def test_bugfix_spec_needs_bugfix_branch(self):
        with self.assertRaises(HarnessError):
            self.harness.specs.create("disk-scan", "x", SpecKind.BUGFIX)
        self.vcs.branch = "bugfix/disk-scan"
        spec = self.harness.specs.create("disk-scan", "x", SpecKind.BUGFIX)
        self.assertEqual(spec.ledger.branch, "bugfix/disk-scan")
        self.assertEqual(self.harness.repository.get("disk-scan").ledger.kind, SpecKind.BUGFIX)

    def test_slice_start_on_wrong_branch_is_blocked(self):
        spec = self.ready_spec()
        self.vcs.branch = "main"
        with self.assertRaises(HarnessError):
            self.harness.slices.start(spec, 1)

    def test_add_slice_on_wrong_branch_is_blocked(self):
        spec = self.harness.specs.create("disk-scan", "Disk scan")
        self.vcs.branch = "feature/other"
        with self.assertRaises(HarnessError):
            self.harness.specs.add_slice(spec, "One")

    def test_not_a_git_repository_is_blocked(self):
        self.vcs.repository = False
        with self.assertRaises(HarnessError) as ctx:
            self.harness.specs.create("disk-scan", "Disk scan")
        self.assertIn("git", str(ctx.exception))

    # -- clean tree --------------------------------------------------------------
    def test_new_spec_with_uncommitted_changes_is_blocked(self):
        self.vcs.dirty = ["README.md"]
        with self.assertRaises(HarnessError) as ctx:
            self.harness.specs.create("disk-scan", "Disk scan")
        self.assertIn("README.md", str(ctx.exception))

    def test_slice_start_with_uncommitted_changes_is_blocked(self):
        spec = self.ready_spec()
        self.vcs.dirty = ["Sources/App.swift"]
        with self.assertRaises(HarnessError):
            self.harness.slices.start(spec, 1)

    def test_slice_start_tolerates_only_its_own_record_written_by_the_binding(self):
        spec = self.ready_spec()
        self.vcs.dirty = ["_spec/disk-scan/" + "ledger.json", "_spec/disk-scan/spec.md"]
        self.harness.slices.start(spec, 1)
        self.assertEqual(spec.ledger.slice(1).status, SliceStatus.IN_PROGRESS)

    def test_resuming_an_in_progress_slice_allows_work_in_progress(self):
        spec = self.ready_spec()
        self.harness.slices.start(spec, 1)
        self.vcs.dirty = ["Sources/App.swift"]
        self.harness.slices.start(self.harness.repository.get("disk-scan"), 1)

    # -- green record ------------------------------------------------------------
    def test_new_spec_blocked_when_last_recorded_run_is_red(self):
        spec = self.ready_spec()
        self.harness.slices.start(spec, 1)
        self.runner.passing = False
        self.harness.tests.run(spec, 1, "red")
        self.vcs.branch = "feature/next-thing"
        with self.assertRaises(HarnessError) as ctx:
            self.harness.specs.create("next-thing", "Next")
        self.assertIn("RED", str(ctx.exception))

    def test_next_slice_blocked_when_a_later_run_is_red(self):
        self.ready_spec()
        spec = self.build_to_awaiting(1)
        self.harness.tokens.issue("disk-scan", 1, "Ada", "", "s")
        self.harness.slices.signoff(spec, 1)
        self.runner.passing = False
        self.harness.tests.run(spec, None, "adhoc")
        with self.assertRaises(HarnessError):
            self.harness.slices.start(self.harness.repository.get("disk-scan"), 2)

    def test_green_record_must_match_current_code(self):
        self.ready_spec()
        self.build_to_awaiting(1)
        self.write_source("Sources/Untested.swift", "never ran")
        self.vcs.branch = "feature/next-thing"
        with self.assertRaises(HarnessError) as ctx:
            self.harness.specs.create("next-thing", "Next")
        self.assertIn("different code", str(ctx.exception))

    def test_green_record_of_previous_spec_allows_new_spec(self):
        self.ready_spec()
        self.build_to_awaiting(1)
        self.vcs.branch = "bugfix/scan-crash"
        spec = self.harness.specs.create("scan-crash", "Crash", SpecKind.BUGFIX)
        self.assertEqual(spec.ledger.status, SpecStatus.DRAFT)

    # -- branch helper -----------------------------------------------------------
    def test_branch_helper_creates_branch_only_from_clean_state(self):
        self.vcs.branch = "main"
        self.vcs.dirty = ["x.txt"]
        with self.assertRaises(HarnessError):
            self.harness.specs.create_branch(SpecKind.FEATURE, "new-thing")
        self.vcs.dirty = []
        self.assertEqual(self.harness.specs.create_branch(SpecKind.FEATURE, "new-thing"), "feature/new-thing")
        self.assertEqual(self.vcs.branch, "feature/new-thing")

    def test_branch_helper_refuses_existing_branch(self):
        self.vcs.branch = "main"
        with self.assertRaises(HarnessError):
            self.harness.specs.create_branch(SpecKind.FEATURE, "disk-scan")

    # -- prompt hook -------------------------------------------------------------
    def test_new_spec_prompt_blocked_on_wrong_branch(self):
        self.vcs.branch = "main"
        decision = self.harness.prompt_gate().evaluate({"prompt": "/new-spec feature disk-scan", "session_id": "a"})
        self.assertFalse(decision.allow)
        self.assertIn("feature/disk-scan", decision.reason)

    def test_new_spec_prompt_blocked_with_dirty_tree(self):
        self.vcs.dirty = ["notes.txt"]
        decision = self.harness.prompt_gate().evaluate({"prompt": "/new-spec feature disk-scan", "session_id": "a"})
        self.assertFalse(decision.allow)

    def test_new_spec_prompt_needs_kind_and_name(self):
        decision = self.harness.prompt_gate().evaluate({"prompt": "/new-spec disk-scan", "session_id": "a"})
        self.assertFalse(decision.allow)
        decision = self.harness.prompt_gate().evaluate({"prompt": "/new-spec feature Disk_Scan", "session_id": "a"})
        self.assertFalse(decision.allow)

    def test_new_spec_prompt_allowed_when_all_gates_pass(self):
        decision = self.harness.prompt_gate().evaluate({"prompt": "/new-spec feature disk-scan scan disks", "session_id": "a"})
        self.assertTrue(decision.allow)
        self.assertIn("passed", decision.context)

    def test_build_slice_prompt_blocked_with_dirty_tree_and_chat_not_bound(self):
        self.ready_spec()
        self.vcs.dirty = ["Sources/App.swift"]
        decision = self.harness.prompt_gate().evaluate({"prompt": "/build-slice 1", "session_id": "abc"})
        self.assertFalse(decision.allow)
        self.assertEqual(self.harness.repository.get("disk-scan").ledger.slice(1).sessions, [])

    def test_build_slice_prompt_blocked_on_wrong_branch(self):
        self.ready_spec()
        self.vcs.branch = "main"
        decision = self.harness.prompt_gate().evaluate({"prompt": "/build-slice 1", "session_id": "abc"})
        self.assertFalse(decision.allow)


class ProjectContextTests(HarnessTestCase):
    """SessionStart points every new chat to /init-project until _docs/project.md is usable."""

    def write_context(self, text):
        self.write_source("_docs/project.md", text)

    def import_context(self):
        (self.root / "CLAUDE.md").write_text("# Rules\n\n@_docs/project.md\n")

    def test_missing_context_is_reported(self):
        self.import_context()
        text = self.harness.session_briefing().context_text()
        self.assertIn("/init-project", text)
        self.assertIn("does not exist", text)

    def test_draft_context_is_reported(self):
        self.import_context()
        self.write_context("# Project\n<!-- init-project:draft -->\n")
        self.assertIn("draft", self.harness.session_briefing().context_text())

    def test_context_not_imported_by_claude_md_is_reported(self):
        self.write_context("# Project\nPurpose.\n")
        self.assertIn("does not import", self.harness.session_briefing().context_text())

    def test_final_imported_context_is_silent(self):
        self.import_context()
        self.write_context("# Project\nPurpose.\n")
        self.assertIsNone(self.harness.session_briefing().context_text())

    def test_init_project_refused_in_slice_chat(self):
        self.ready_spec()
        gate = self.harness.prompt_gate()
        gate.evaluate({"prompt": "/build-slice 1", "session_id": "abc"})
        self.assertFalse(gate.evaluate({"prompt": "/init-project", "session_id": "abc"}).allow)

    def test_upgrade_harness_refused_in_slice_chat(self):
        self.ready_spec()
        gate = self.harness.prompt_gate()
        gate.evaluate({"prompt": "/build-slice 1", "session_id": "abc"})
        self.assertFalse(gate.evaluate({"prompt": "/upgrade-harness", "session_id": "abc"}).allow)
        self.assertTrue(gate.evaluate({"prompt": "/upgrade-harness", "session_id": "other"}).allow)


class SkillAdoptionTests(HarnessTestCase):
    """Personal skills enter the harness only through a human-typed /adopt-skill."""

    def setUp(self):
        super().setUp()
        self.personal = self.root.parent / (self.root.name + "-home-skills")
        self.harness = Harness(self.root, clock=FixedClock(), runner=self.runner, vcs=self.vcs,
                               personal_skills_dir=self.personal)

    def tearDown(self):
        shutil.rmtree(self.personal, ignore_errors=True)
        super().tearDown()

    def personal_skill(self, name="release-notes", front=None):
        front = front if front is not None else f"---\nname: {name}\ndescription: Writes release notes. Use when releasing.\n---\n"
        folder = self.personal / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(front + "# body\n")
        (folder / "template.md").write_text("tpl")
        return folder

    def adopt_command(self, name="release-notes"):
        return self.harness.prompt_gate().evaluate({"prompt": f"/adopt-skill {name}", "session_id": "s"})

    def test_valid_personal_skill_passes_check(self):
        self.personal_skill()
        self.assertEqual(self.harness.skills.check("release-notes").name, "release-notes")

    def test_skill_needs_front_matter_with_matching_name_and_description(self):
        self.personal_skill(front="---\nname: other\n---\n")
        with self.assertRaises(HarnessError) as ctx:
            self.harness.skills.check("release-notes")
        self.assertIn("name", str(ctx.exception))
        self.assertIn("description", str(ctx.exception))

    def test_unknown_personal_skill_is_refused(self):
        with self.assertRaises(HarnessError):
            self.harness.skills.check("nothing-here")

    def test_folders_without_skill_md_are_not_personal_skills(self):
        (self.personal / "synced" / "abc").mkdir(parents=True)
        self.personal_skill()
        self.assertEqual([s.name for s in self.harness.skill_library.personal_skills()], ["release-notes"])

    def test_adopt_without_human_token_is_refused(self):
        self.personal_skill()
        with self.assertRaises(HarnessError):
            self.harness.skills.adopt("release-notes")
        self.assertFalse((self.root / ".claude/skills/release-notes").exists())

    def test_human_command_issues_token_and_adoption_copies_whole_folder(self):
        self.personal_skill()
        self.assertTrue(self.adopt_command().allow)
        name, replaced, _ = self.harness.skills.adopt("release-notes")
        target = self.root / ".claude/skills/release-notes"
        self.assertTrue((target / "SKILL.md").exists())
        self.assertTrue((target / "template.md").exists())
        self.assertTrue((self.personal / "release-notes").exists())  # personal copy kept by default
        self.assertFalse(replaced)
        self.assertEqual(self.harness.skill_library.relation(self.harness.skill_library.personal(name)),
                         "same as harness")

    def test_adoption_can_remove_the_personal_copy(self):
        self.personal_skill()
        self.adopt_command()
        self.harness.skills.adopt("release-notes", remove_personal=True)
        self.assertFalse((self.personal / "release-notes").exists())
        self.assertTrue((self.root / ".claude/skills/release-notes/SKILL.md").exists())

    def test_adopt_command_for_invalid_skill_is_blocked(self):
        self.personal_skill(front="no front matter\n")
        self.assertFalse(self.adopt_command().allow)

    def test_adopting_replaces_the_existing_harness_skill(self):
        self.write_source(".claude/skills/release-notes/SKILL.md", "old")
        folder = self.personal_skill()
        self.assertEqual(self.harness.skill_library.relation(self.harness.skill_library.personal("release-notes")),
                         "differs from harness")
        self.adopt_command()
        _, replaced, _ = self.harness.skills.adopt("release-notes")
        self.assertTrue(replaced)
        self.assertEqual((self.root / ".claude/skills/release-notes/SKILL.md").read_text(),
                         (folder / "SKILL.md").read_text())

    def test_spec_token_cannot_adopt_a_skill(self):
        self.personal_skill()
        self.harness.tokens.issue("release-notes", None, "Ada", "", "s")
        with self.assertRaises(HarnessError):
            self.harness.skills.adopt("release-notes")


class AcceptanceCriteriaTests(HarnessTestCase):
    """The definition of done is approved by the human, criterion by criterion, before slice 01."""

    def draft(self, rows=None, slices=2):
        h = self.harness
        spec = h.specs.create("disk-scan", "Disk scan")
        for i in range(slices):
            h.specs.add_slice(spec, f"Slice {i + 1}")
        self.write_criteria(spec, rows if rows is not None else [("AC-1", "User sees sizes", 1), ("AC-2", "User sees totals", 2)])
        return h.repository.get("disk-scan")

    def test_parser_reads_id_text_and_slice(self):
        from harness_lib.acceptance import AcceptanceCriteria
        criteria = AcceptanceCriteria.from_spec(self.draft().spec_md)
        self.assertEqual([(c.id, c.text, c.slice) for c in criteria.items],
                         [("AC-1", "User sees sizes", 1), ("AC-2", "User sees totals", 2)])

    def test_approval_needs_the_human_token(self):
        spec = self.draft()
        with self.assertRaises(HarnessError):
            self.harness.specs.approve_plan(spec)
        self.assertEqual(self.harness.repository.get("disk-scan").ledger.status, SpecStatus.DRAFT)

    def test_human_command_issues_token_and_approval_records_every_criterion(self):
        self.draft()
        decision = self.harness.prompt_gate().evaluate({"prompt": "/approve-spec disk-scan looks right", "session_id": "s"})
        self.assertTrue(decision.allow)
        approval = self.harness.specs.approve_plan(self.harness.repository.get("disk-scan"))
        spec = self.harness.repository.get("disk-scan")
        self.assertEqual(approval.criteria, ["AC-1", "AC-2"])
        self.assertEqual(spec.ledger.status, SpecStatus.READY)
        self.assertIn("Approved by **Ada**" if approval.by == "Ada" else "Approved by", spec.spec_md.read_text())

    def test_unapprovable_criteria_block_the_command(self):
        self.draft(rows=[("AC-1", "", 1), ("AC-2", "Totals", 7)])
        decision = self.harness.prompt_gate().evaluate({"prompt": "/approve-spec disk-scan", "session_id": "s"})
        self.assertFalse(decision.allow)
        self.assertIn("no wording", decision.reason)
        self.assertIn("does not exist", decision.reason)

    def test_spec_without_criteria_cannot_be_approved(self):
        self.draft(rows=[])
        with self.assertRaises(HarnessError):
            self.approve()

    def test_no_slice_starts_without_approval(self):
        spec = self.draft()
        with self.assertRaises(HarnessError):
            self.harness.slices.start(spec, 1)

    def test_changed_criteria_block_the_next_slice_until_reapproved(self):
        spec = self.ready_spec()
        spec.spec_md.write_text(spec.spec_md.read_text().replace("User sees result 2", "User sees result 2 fast"))
        with self.assertRaises(HarnessError) as ctx:
            self.harness.slices.start(self.harness.repository.get("disk-scan"), 1)
        self.assertIn("changed", str(ctx.exception))
        self.approve()
        self.harness.slices.start(self.harness.repository.get("disk-scan"), 1)

    def test_unchanged_criteria_cannot_be_approved_twice(self):
        self.ready_spec()
        decision = self.harness.prompt_gate().evaluate({"prompt": "/approve-spec disk-scan", "session_id": "s"})
        self.assertFalse(decision.allow)


class SliceChatSpecProtectionTests(HarnessTestCase):
    """A slice chat never changes the spec; only its own slice files and the harness record change."""

    def bound(self):
        spec = self.ready_spec()
        self.harness.prompt_gate().evaluate({"prompt": "/build-slice 1", "session_id": "chat"})
        self.harness.slices.start(self.harness.repository.get("disk-scan"), 1)
        return spec

    def edit(self, rel, session="chat"):
        return self.harness.edit_gate().evaluate({"tool_name": "Edit", "session_id": session, "tool_input": {
            "file_path": str(self.root / rel), "old_string": "## 1.", "new_string": "## 1."}})

    def test_slice_chat_cannot_edit_spec_md_narrative(self):
        self.bound()
        decision = self.edit("_spec/disk-scan/spec.md")
        self.assertFalse(decision.allow)
        self.assertIn("never changes the spec", decision.reason)

    def test_slice_chat_may_edit_its_own_slice_file_and_evaluation(self):
        self.bound()
        self.assertTrue(self.edit("_spec/disk-scan/slices/01-slice-1.md").allow)
        self.assertTrue(self.edit("_spec/disk-scan/slices/01-slice-1.evaluation.md").allow)

    def test_slice_chat_cannot_edit_other_slices(self):
        self.bound()
        self.assertFalse(self.edit("_spec/disk-scan/slices/02-slice-2.md").allow)

    def test_slice_chat_cannot_write_spec_md_through_bash(self):
        self.bound()
        decision = self.harness.edit_gate().evaluate({"tool_name": "Bash", "session_id": "chat", "tool_input": {
            "command": "sed -i '' 's/a/b/' _spec/disk-scan/spec.md"}})
        self.assertFalse(decision.allow)

    def test_outside_slice_chats_the_narrative_stays_editable(self):
        self.ready_spec()
        self.assertTrue(self.edit("_spec/disk-scan/spec.md", session="planning").allow)


class CleanupAndCloseTests(HarnessTestCase):
    """End of spec: remove AI housekeeping comments, then close the folder down to spec.md."""

    def test_cleanup_only_after_every_slice_is_done(self):
        self.ready_spec(slices=2)
        self.finish_slices(1)
        with self.assertRaises(HarnessError):
            self.harness.specs.start_cleanup(self.harness.repository.get("disk-scan"), "c")

    def test_cleanup_chat_may_edit_app_code_but_not_the_spec(self):
        self.ready_spec(slices=1)
        self.finish_slices(1)
        decision = self.harness.prompt_gate().evaluate({"prompt": "/spec-cleanup", "session_id": "c"})
        self.assertTrue(decision.allow, decision.reason)
        gate = self.harness.edit_gate()
        code = gate.evaluate({"tool_name": "Write", "session_id": "c", "tool_input": {
            "file_path": str(self.root / "Sources/App.swift"), "content": "x"}})
        spec_md = gate.evaluate({"tool_name": "Write", "session_id": "c", "tool_input": {
            "file_path": str(self.root / "_spec/disk-scan/spec.md"), "content": "x"}})
        report = gate.evaluate({"tool_name": "Write", "session_id": "c", "tool_input": {
            "file_path": str(self.root / "_spec/disk-scan/cleanup.md"), "content": "x"}})
        self.assertTrue(code.allow)
        self.assertFalse(spec_md.allow)
        self.assertTrue(report.allow)

    def test_cleanup_needs_a_green_cleanup_run_for_current_code(self):
        self.ready_spec(slices=1)
        spec = self.finish_slices(1)
        self.harness.specs.start_cleanup(spec, "c")
        spec = self.harness.repository.get("disk-scan")
        self.harness.tests.run(spec, None, "cleanup")
        self.write_source("Sources/Changed.swift", "after the run")
        (spec.folder / "cleanup.md").write_text("r")
        with self.assertRaises(HarnessError):
            self.harness.specs.record_cleanup(spec, "cleanup.md")

    def test_spec_signoff_needs_the_cleanup(self):
        self.ready_spec(slices=1)
        spec = self.finish_slices(1)
        self.harness.tokens.issue("disk-scan", None, "Ada", "", "s")
        with self.assertRaises(HarnessError) as ctx:
            self.harness.specs.signoff(spec)
        self.assertIn("/spec-cleanup", str(ctx.exception))

    def close(self):
        self.ready_spec(slices=1)
        self.finish_slices(1)
        self.clean_up()
        self.harness.tokens.issue("disk-scan", None, "Ada", "", "s")
        self.harness.specs.signoff(self.harness.repository.get("disk-scan"))
        return self.root / "_spec/disk-scan"

    def test_closing_keeps_only_spec_md_with_the_full_record(self):
        folder = self.close()
        self.assertEqual([p.name for p in folder.iterdir()], ["spec.md"])
        text = (folder / "spec.md").read_text()
        for expected in ("(closed)", "Approved by", "signed off by **Ada**", "spec-final", "HARNESS:ARCHIVE"):
            self.assertIn(expected, text)
        self.assertNotIn("](test-runs/", text)
        self.assertNotIn("](slices/", text)

    def test_closed_spec_name_stays_taken_and_its_final_run_counts_as_last_record(self):
        self.close()
        self.vcs.branch = "feature/disk-scan"
        with self.assertRaises(HarnessError):
            self.harness.specs.create("disk-scan", "Again")
        self.vcs.branch = "feature/next"
        self.harness.specs.create("next", "Next")  # green final run of the closed spec allows it
        self.write_source("Sources/Untested.swift", "x")
        self.vcs.branch = "feature/third"
        with self.assertRaises(HarnessError):
            self.harness.specs.create("third", "Third")  # record is for different code


class EditGateTests(HarnessTestCase):
    def edit(self, path, session="s", tool="Write", **extra):
        payload = {"tool_name": tool, "session_id": session,
                   "tool_input": {"file_path": str(self.root / path), "content": "x", **extra}}
        return self.harness.edit_gate().evaluate(payload)

    def test_app_code_outside_slice_chat_is_denied(self):
        self.assertFalse(self.edit("Sources/App.swift").allow)

    def test_docs_are_always_editable(self):
        self.assertTrue(self.edit("_docs/notes.md").allow)

    def test_app_code_in_bound_in_progress_slice_is_allowed(self):
        spec = self.ready_spec()
        self.harness.slices.bind_session(spec, 1, "s")
        self.harness.slices.start(self.harness.repository.get("disk-scan"), 1)
        self.assertTrue(self.edit("Sources/App.swift").allow)

    def test_ledger_is_protected(self):
        self.ready_spec()
        self.assertFalse(self.edit("_spec/disk-scan/ledger.json").allow)

    def test_generated_block_of_spec_md_is_protected_but_narrative_is_not(self):
        spec = self.ready_spec()
        block = StateBlock.extract(spec.spec_md.read_text())
        tampered = self.harness.edit_gate().evaluate({"tool_name": "Edit", "session_id": "s", "tool_input": {
            "file_path": str(spec.spec_md), "old_string": block, "new_string": block.replace("READY", "COMPLETE")}})
        narrative = self.harness.edit_gate().evaluate({"tool_name": "Edit", "session_id": "s", "tool_input": {
            "file_path": str(spec.spec_md), "old_string": "## 1. Problem & goal", "new_string": "## 1. Problem & goal\n\nWhy."}})
        self.assertFalse(tampered.allow)
        self.assertTrue(narrative.allow)

    def test_bash_writing_ledger_is_denied(self):
        decision = self.harness.edit_gate().evaluate(
            {"tool_name": "Bash", "tool_input": {"command": "echo {} > _spec/x/ledger.json"}})
        self.assertFalse(decision.allow)


if __name__ == "__main__":
    unittest.main()
