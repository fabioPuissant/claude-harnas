"""Versions and release notes of the kit.

* ``VERSION``       — semantic version of the harness (MAJOR.MINOR.PATCH).
* ``CHANGELOG.md``  — release notes, newest first: ``## [1.1.0] — 2026-12-13``.
* ``release.lock``  — the version and a digest of the payload it was released with.

Every change to the payload is a release: the lock no longer matches until ``VERSION`` is
bumped, the release notes describe that version and ``./install release`` records the lock.
The kit tests and the installer refuse an unreleased payload.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .payload import Digest, Payload


class SemVer:
    PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

    @classmethod
    def key(cls, version: str) -> tuple:
        match = cls.PATTERN.match(version or "")
        if not match:
            raise ValueError(f"not a MAJOR.MINOR.PATCH version: {version!r}")
        return tuple(int(part) for part in match.groups())

    @classmethod
    def valid(cls, version: str) -> bool:
        return bool(cls.PATTERN.match(version or ""))


@dataclass(frozen=True)
class ReleaseEntry:
    version: str
    date: str
    body: str

    def as_markdown(self) -> str:
        return f"## [{self.version}] — {self.date}\n\n{self.body.strip()}\n"


class ReleaseNotes:
    FILE = "CHANGELOG.md"
    HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\]\s*[—-]\s*(?P<date>\S+)\s*$", re.M)

    def __init__(self, text: str) -> None:
        self._text = text
        self.entries = self._parse(text)

    @classmethod
    def load(cls, kit_root: Path) -> "ReleaseNotes":
        path = Path(kit_root) / cls.FILE
        return cls(path.read_text() if path.exists() else "")

    @property
    def text(self) -> str:
        return self._text

    def entry(self, version: str) -> Optional[ReleaseEntry]:
        return next((e for e in self.entries if e.version == version), None)

    def between(self, old: Optional[str], new: str) -> list:
        """Entries newer than ``old`` up to and including ``new`` (newest first)."""
        low = SemVer.key(old) if old and SemVer.valid(old) else (-1, -1, -1)
        high = SemVer.key(new)
        return [e for e in self.entries if SemVer.valid(e.version) and low < SemVer.key(e.version) <= high]

    def _parse(self, text: str) -> list:
        matches = list(self.HEADING.finditer(text))
        entries = []
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            entries.append(ReleaseEntry(match.group("version"), match.group("date"), text[match.end():end]))
        return entries


class ReleaseLock:
    FILE = "release.lock"

    def __init__(self, kit_root: Path) -> None:
        self._path = Path(kit_root) / self.FILE

    def read(self) -> dict:
        return json.loads(self._path.read_text()) if self._path.exists() else {}

    def write(self, version: str, digest: str) -> None:
        self._path.write_text(json.dumps({"version": version, "payload_sha256": digest}, indent=2) + "\n")


class Release:
    """Is the payload released — versioned, described and locked?"""

    def __init__(self, kit_root: Path) -> None:
        self._root = Path(kit_root)
        self._payload = Payload(kit_root)
        self.notes = ReleaseNotes.load(kit_root)
        self.lock = ReleaseLock(kit_root)

    SHIPPED = ("kit", ".claude", "install")  # besides the payload: the installer and the kit's own skills

    def payload_digest(self) -> str:
        """Digest of everything a release ships: payload, installer and the kit's own Claude setup."""
        parts = []
        for part in ("managed", "seed", "merge"):
            for rel, data in self._payload.files(part).items():
                parts.append(f"{part}/{rel}:{Digest.of(data)}")
        for name in self.SHIPPED:
            base = self._root / name
            paths = [base] if base.is_file() else sorted(base.rglob("*")) if base.exists() else []
            for path in paths:
                rel = path.relative_to(self._root)
                if path.is_file() and not (set(rel.parts) & Payload.IGNORED):
                    parts.append(f"{rel.as_posix()}:{Digest.of(path.read_bytes())}")
        return Digest.of("\n".join(parts).encode())

    def problems(self) -> list:
        version = self._payload.version
        found = []
        if not SemVer.valid(version):
            return [f"VERSION is {version!r}, not MAJOR.MINOR.PATCH"]
        top = self.notes.entries[0] if self.notes.entries else None
        if top is None or top.version != version:
            found.append(f"{ReleaseNotes.FILE} has no release notes for {version} at the top")
        elif not top.body.strip():
            found.append(f"the release notes for {version} are empty")
        lock = self.lock.read()
        if lock.get("payload_sha256") != self.payload_digest():
            if lock.get("version") == version:
                found.append(f"the kit changed after {version} was released: bump VERSION, describe the "
                             f"change in {ReleaseNotes.FILE} and run `./install release`")
            else:
                found.append(f"{version} is not released yet: run `./install release`")
        elif lock.get("version") != version:
            found.append(f"release.lock records {lock.get('version')} but VERSION is {version}")
        return found

    def cut(self) -> str:
        """Record the lock for the current VERSION (after the notes are written)."""
        version = self._payload.version
        if not SemVer.valid(version):
            raise ValueError(f"VERSION is {version!r}, not MAJOR.MINOR.PATCH")
        lock = self.lock.read()
        if lock.get("version") and lock.get("version") != version and SemVer.key(version) <= SemVer.key(lock["version"]):
            raise ValueError(f"VERSION {version} must be higher than the last release {lock['version']}")
        if lock.get("version") == version and lock.get("payload_sha256") != self.payload_digest():
            raise ValueError(f"{version} was already released with a different payload: bump VERSION")
        top = self.notes.entries[0] if self.notes.entries else None
        if top is None or top.version != version or not top.body.strip():
            raise ValueError(f"write the release notes for {version} at the top of {ReleaseNotes.FILE} first")
        self.lock.write(version, self.payload_digest())
        return version
