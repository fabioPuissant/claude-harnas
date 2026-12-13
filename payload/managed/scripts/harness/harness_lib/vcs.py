"""Version control adapter. The harness only talks to git through ``VersionControl``."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional, Protocol

from .model import HarnessError


class VersionControl(Protocol):
    def is_repository(self) -> bool: ...

    def current_branch(self) -> Optional[str]:
        """Name of the checked-out branch, or None (no repo, detached HEAD, no commits)."""

    def uncommitted_paths(self) -> list:
        """Every changed, staged, deleted or untracked (not ignored) path."""

    def branch_exists(self, name: str) -> bool: ...

    def create_branch(self, name: str) -> None:
        """Create ``name`` from the current HEAD and switch to it."""


class GitRepository:
    """``VersionControl`` backed by the git command line."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(["git", "-C", str(self._root), *args],
                                  capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as error:
            return subprocess.CompletedProcess(args, 128, "", str(error))

    def is_repository(self) -> bool:
        result = self._git("rev-parse", "--is-inside-work-tree")
        return result.returncode == 0 and result.stdout.strip() == "true"

    def current_branch(self) -> Optional[str]:
        result = self._git("symbolic-ref", "--quiet", "--short", "HEAD")
        name = result.stdout.strip()
        if result.returncode != 0 or not name:
            return None
        has_commit = self._git("rev-parse", "--verify", "--quiet", "HEAD").returncode == 0
        return name if has_commit else None

    def uncommitted_paths(self) -> list:
        result = self._git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        if result.returncode != 0:
            raise HarnessError(f"`git status` failed: {result.stderr.strip() or result.returncode}")
        entries = result.stdout.split("\0")
        paths, index = [], 0
        while index < len(entries):
            entry = entries[index]
            index += 1
            if len(entry) < 4:
                continue
            status, path = entry[:2], entry[3:]
            paths.append(path)
            if "R" in status or "C" in status:
                index += 1  # the rename/copy source follows as its own entry
        return paths

    def branch_exists(self, name: str) -> bool:
        return self._git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}").returncode == 0

    def create_branch(self, name: str) -> None:
        result = self._git("switch", "-c", name)
        if result.returncode != 0:
            raise HarnessError(f"Could not create branch '{name}': {result.stderr.strip()}")
