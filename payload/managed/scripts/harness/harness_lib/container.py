"""Composition root: builds the object graph from a project root."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .archive import SpecArchiver
from .config import Clock, HarnessConfig
from .context import ProjectContext, SessionBriefing
from .fingerprint import SourceFingerprint, SourceTree
from .gates import EditGate, PromptGate
from .preflight import StartPreflight
from .render import SpecRenderer
from .repository import SpecRepository, TemplateLibrary
from .signoff_tokens import SignoffTokenStore
from .skills import SkillAdoption, SkillLibrary
from .testing import TestRunner, TestRunService
from .vcs import GitRepository, VersionControl
from .workflow import SliceWorkflow, SpecWorkflow


class Harness:
    def __init__(self, root: Optional[Path] = None, clock: Optional[Clock] = None,
                 runner: Optional[TestRunner] = None, vcs: Optional[VersionControl] = None,
                 personal_skills_dir: Optional[Path] = None) -> None:
        self.config = HarnessConfig.load(root or HarnessConfig.find_root())
        self.clock = clock or Clock()
        self.repository = SpecRepository(
            self.config.spec_root, SpecRenderer(), TemplateLibrary(self.config.templates_dir)
        )
        self.fingerprint = SourceFingerprint(SourceTree(self.config))
        self.runner = runner or TestRunner(
            self.config.resolved_test_command(), self.config.root, self.config.test_timeout_seconds
        )
        self.tests = TestRunService(self.runner, self.fingerprint, self.repository, self.clock)
        self.tokens = SignoffTokenStore(self.config.state_dir, self.clock)
        self.skill_library = SkillLibrary(
            self.config, personal_skills_dir or Path.home() / ".claude" / "skills")
        self.skills = SkillAdoption(self.skill_library, self.tokens)
        self.vcs = vcs or GitRepository(self.config.root)
        self.preflight = StartPreflight(self.vcs, self.repository, self.fingerprint)
        self.specs = SpecWorkflow(self.repository, self.tests, self.tokens, self.clock,
                                  self.preflight, self.vcs, self.fingerprint, SpecArchiver(SpecRenderer()))
        self.slices = SliceWorkflow(self.repository, self.tests, self.fingerprint, self.tokens,
                                    self.clock, self.preflight)

    def prompt_gate(self) -> PromptGate:
        return PromptGate(self.repository, self.slices, self.tokens, self.preflight, self.skills, self.specs)

    def session_briefing(self) -> SessionBriefing:
        return SessionBriefing(ProjectContext(self.config))

    def edit_gate(self) -> EditGate:
        return EditGate(self.config, self.repository)

    def approvals(self):
        return self.specs.approvals
