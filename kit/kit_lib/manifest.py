"""The record, inside the target repo, of what the kit installed: ``.claude/harness-manifest.json``."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Manifest:
    version: Optional[str] = None
    installed_at: Optional[str] = None
    files: dict = field(default_factory=dict)  # relative path -> sha256 of what the kit wrote
    source: Optional[str] = None  # where the kit comes from (its git remote), for upgrades

    RELATIVE_PATH = ".claude/harness-manifest.json"

    @classmethod
    def load(cls, target: Path) -> "Manifest":
        path = Path(target) / cls.RELATIVE_PATH
        if not path.exists():
            return cls()
        data = json.loads(path.read_text())
        return cls(data.get("version"), data.get("installed_at"), dict(data.get("files", {})), data.get("source"))

    @property
    def is_installed(self) -> bool:
        return self.version is not None

    def save(self, target: Path) -> None:
        path = Path(target) / self.RELATIVE_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"kit": "claude-harness", "version": self.version, "installed_at": self.installed_at}
        if self.source:
            data["source"] = self.source
        data["files"] = dict(sorted(self.files.items()))
        path.write_text(json.dumps(data, indent=2) + "\n")
