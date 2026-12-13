"""Project context: the one shared description of what this product is (not its features).

``_docs/project.md`` is imported by CLAUDE.md, so every chat of every contributor starts
from the same product understanding. ``SessionBriefing`` (SessionStart hook) makes sure a
chat opened in a repo without it — or with an unfinished draft — points the human to
``/init-project``.
"""
from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

from .config import HarnessConfig


class ContextState(str, Enum):
    MISSING = "MISSING"
    DRAFT = "DRAFT"
    READY = "READY"


class ProjectContext:
    """The ``_docs/project.md`` file and whether it is usable."""

    RELATIVE_PATH = "_docs/project.md"
    DRAFT_MARKER = "<!-- init-project:draft -->"
    IMPORT_LINE = "@" + RELATIVE_PATH

    def __init__(self, config: HarnessConfig) -> None:
        self._config = config

    @property
    def path(self) -> Path:
        return self._config.root / self.RELATIVE_PATH

    def state(self) -> ContextState:
        if not self.path.exists() or not self.path.read_text(errors="replace").strip():
            return ContextState.MISSING
        if self.DRAFT_MARKER in self.path.read_text(errors="replace"):
            return ContextState.DRAFT
        return ContextState.READY

    def is_imported(self) -> bool:
        claude_md = self._config.root / "CLAUDE.md"
        return claude_md.exists() and any(
            line.strip() == self.IMPORT_LINE for line in claude_md.read_text(errors="replace").splitlines()
        )


class SessionBriefing:
    """SessionStart policy: tell Claude when the project context is missing or unfinished."""

    def __init__(self, context: ProjectContext) -> None:
        self._context = context

    def context_text(self) -> Optional[str]:
        state = self._context.state()
        problems = []
        if state == ContextState.MISSING:
            problems.append(f"`{ProjectContext.RELATIVE_PATH}` does not exist")
        elif state == ContextState.DRAFT:
            problems.append(f"`{ProjectContext.RELATIVE_PATH}` is still an unfinished draft")
        if not self._context.is_imported():
            problems.append(f"CLAUDE.md does not import it (`{ProjectContext.IMPORT_LINE}`)")
        if not problems:
            return None
        return (
            "Harness: this repository has no usable project context — " + "; ".join(problems) + ". "
            "The project context is the shared description of what the product is (purpose, users, "
            "goals, non-goals, principles, constraints, glossary) that every contributor's chats rely on. "
            "At your first reply in this chat, tell the human once: run `/init-project` to create it "
            "(before `/new-spec`). Do not write it yourself without `/init-project`."
        )
