"""Closing a spec: the folder is reduced to ``spec.md`` with its complete, self-contained record.

After ``/signoff-spec`` the ledger, slice files, evaluation and cleanup reports and test-run
logs are removed (git history keeps them). The final Harness record stays in ``spec.md``,
including a machine-readable line the harness still reads (name taken, last green run).
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from .model import HarnessError, Ledger, SpecStatus, TestRun


@dataclass
class ArchivedSpec:
    """A closed spec: only ``spec.md`` is left; its archive line is the record."""

    feature: str
    folder: Path
    data: dict

    MARK = "<!-- HARNESS:ARCHIVE "
    PATTERN = re.compile(r"<!-- HARNESS:ARCHIVE (\{.*?\}) -->", re.S)

    @property
    def spec_md(self) -> Path:
        return self.folder / "spec.md"

    @property
    def title(self) -> str:
        return self.data.get("title", self.feature)

    @property
    def final_run(self) -> Optional[TestRun]:
        run = self.data.get("final_run")
        return TestRun.from_dict(run) if run else None

    @classmethod
    def read(cls, folder: Path) -> Optional["ArchivedSpec"]:
        spec_md = folder / "spec.md"
        if not spec_md.exists():
            return None
        match = cls.PATTERN.search(spec_md.read_text(errors="replace"))
        if not match:
            return None
        return cls(folder.name, folder, json.loads(match.group(1)))

    @classmethod
    def line(cls, ledger: Ledger) -> str:
        final = ledger.last_run(phase="spec-final")
        data = {"feature": ledger.feature, "title": ledger.title, "kind": ledger.kind.value,
                "completed_at": ledger.completed_at, "final_run": asdict(final) if final else None}
        return cls.MARK + json.dumps(data, ensure_ascii=False) + " -->"


class SpecArchiver:
    """Renders the closed record into spec.md and removes every other file of the spec folder."""

    def __init__(self, renderer) -> None:
        self._renderer = renderer

    def archive(self, folder: Path, ledger: Ledger) -> list:
        if ledger.status != SpecStatus.COMPLETE:
            raise HarnessError(f"Spec '{ledger.feature}' is {ledger.status.value}; only COMPLETE specs are closed.")
        spec_md = folder / "spec.md"
        self._renderer.render_into(spec_md, ledger, closed=True)
        removed = []
        for entry in sorted(folder.iterdir()):
            if entry.name == "spec.md":
                continue
            removed.append(entry.name + ("/" if entry.is_dir() else ""))
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        return removed
