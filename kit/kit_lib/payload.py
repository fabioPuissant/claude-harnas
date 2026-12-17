"""What the kit installs. The payload folder is split by ownership:

* ``payload/managed`` — harness files. Installed, and refreshed by later runs unless the project
  changed them locally.
* ``payload/seed``    — starting points the project owns afterwards (config, architecture,
  decision records). Created only when missing; never touched again.
* ``payload/merge``   — fragments merged into files the project may already have
  (CLAUDE.md, README.md, .gitignore, .claude/settings.json).
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Optional


class Digest:
    @staticmethod
    def of(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()


class Payload:
    IGNORED = {"__pycache__", ".DS_Store"}
    RELEASE_NOTES = "_docs/harness-release-notes.md"  # installed copy of the kit's CHANGELOG.md

    def __init__(self, kit_root: Path) -> None:
        self._root = Path(kit_root)

    @property
    def root(self) -> Path:
        return self._root

    @property
    def source(self) -> Optional[str]:
        """The kit's git remote (``origin``), or None when the kit is not a clone with a remote."""
        try:
            result = subprocess.run(["git", "-C", str(self._root), "remote", "get-url", "origin"],
                                    capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        url = result.stdout.strip()
        return url if result.returncode == 0 and url else None

    @property
    def version(self) -> str:
        return (self._root / "VERSION").read_text().strip()

    def managed(self) -> dict:
        files = self._files("managed")
        changelog = self._root / "CHANGELOG.md"
        if changelog.exists():
            files[self.RELEASE_NOTES] = changelog.read_bytes()
        return files

    def files(self, part: str) -> dict:
        """The raw files of one payload part (managed / seed / merge)."""
        return self._files(part)

    def seed(self) -> dict:
        return self._files("seed")

    def fragment(self, name: str) -> str:
        return (self._root / "payload" / "merge" / name).read_text()

    def _files(self, part: str) -> dict:
        base = self._root / "payload" / part
        files = {}
        for path in sorted(base.rglob("*")):
            if path.is_file() and not (set(path.relative_to(base).parts) & self.IGNORED):
                files[path.relative_to(base).as_posix()] = path.read_bytes()
        return files
