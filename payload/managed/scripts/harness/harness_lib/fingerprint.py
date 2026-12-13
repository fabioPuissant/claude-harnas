"""Fingerprints of the app's source tree, used to prove 'green for THIS code'."""
from __future__ import annotations

import hashlib
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterator

from .config import HarnessConfig


class SourceTree:
    """The app's own files: everything except harness/docs/spec and build output."""

    def __init__(self, config: HarnessConfig) -> None:
        self._config = config

    def files(self) -> Iterator[Path]:
        root = self._config.root
        excluded = set(self._config.fingerprint_exclude)
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if any(part in excluded for part in relative.parts):
                continue
            if self._config.is_harness_path(relative.as_posix()):
                continue
            yield path

    def is_test_file(self, relative: str) -> bool:
        return any(fnmatch(relative, pattern) for pattern in self._config.test_globs)

    def relative(self, path: Path) -> str:
        return path.relative_to(self._config.root).as_posix()


class SourceFingerprint:
    """Content hash of the source tree and a per-file snapshot of the tests."""

    def __init__(self, tree: SourceTree) -> None:
        self._tree = tree

    @staticmethod
    def _hash_file(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def compute(self) -> str:
        digest = hashlib.sha256()
        for path in self._tree.files():
            digest.update(self._tree.relative(path).encode())
            digest.update(self._hash_file(path).encode())
        return digest.hexdigest()[:16]

    def test_snapshot(self) -> dict:
        snapshot = {}
        for path in self._tree.files():
            relative = self._tree.relative(path)
            if self._tree.is_test_file(relative):
                snapshot[relative] = self._hash_file(path)[:16]
        return snapshot

    def test_changes_since(self, snapshot: dict) -> dict:
        now = self.test_snapshot()
        return {
            "removed": sorted(set(snapshot) - set(now)),
            "modified": sorted(k for k in snapshot if k in now and now[k] != snapshot[k]),
            "added": sorted(set(now) - set(snapshot)),
        }
