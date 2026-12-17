"""Plans and applies an install or upgrade of the harness into a target repository.

Planning never writes; ``apply`` writes exactly what the plan says. Rules:

* managed file missing                      → create
* managed file identical to the new version → unchanged
* managed file unchanged since last install → update
* managed file changed by the project, or present before the kit (no record)
                                            → conflict: kept as is (``--force``: backed up to
                                              ``<file>.bak`` and replaced)
* managed file dropped from the kit         → removed if unchanged, else kept and reported
* seed file                                 → created if missing, otherwise never touched
* merge target (CLAUDE.md, README.md, .gitignore, .claude/settings.json)
                                            → kit block / hooks merged, project content kept
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Iterable, Optional

from .manifest import Manifest
from .merge import GitignoreMerger, MarkdownBlocks, SettingsMerger
from .payload import Digest, Payload


class Kind(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    MERGE = "merge"
    REMOVE = "remove"
    UNCHANGED = "unchanged"
    KEPT = "kept"          # project-owned or locally modified: left alone, not a problem
    CONFLICT = "conflict"  # left alone, needs the human's attention
    FORCE = "force"        # conflict overwritten because of --force (backup made)


@dataclass
class Action:
    kind: Kind
    path: str
    detail: str = ""
    content: Optional[bytes] = None
    record: Optional[str] = None  # digest to store in the manifest (None: drop the entry)


@dataclass
class Plan:
    target: Path
    from_version: Optional[str]
    to_version: str
    actions: list = field(default_factory=list)

    def of(self, *kinds: Kind) -> list:
        return [a for a in self.actions if a.kind in kinds]

    @property
    def changes(self) -> list:
        return self.of(Kind.CREATE, Kind.UPDATE, Kind.MERGE, Kind.REMOVE, Kind.FORCE)


class Installer:
    def __init__(self, payload: Payload, target: Path, project_name: Optional[str] = None,
                 force: bool = False, take: Iterable[str] = ()) -> None:
        """``force``: replace every locally changed harness file; ``take``: only these paths."""
        self._payload = payload
        self._target = Path(target).resolve()
        self._name = project_name or self._target.name
        self._force = force
        self._take = set(take)

    # ---- planning -----------------------------------------------------------------
    def plan(self) -> Plan:
        if not self._target.is_dir():
            raise FileNotFoundError(f"Target folder does not exist: {self._target}")
        manifest = Manifest.load(self._target)
        plan = Plan(self._target, manifest.version, self._payload.version)
        managed = self._payload.managed()
        for rel, data in managed.items():
            plan.actions.append(self._managed(rel, data, manifest.files.get(rel)))
        for rel, recorded in manifest.files.items():
            if rel not in managed:
                plan.actions.append(self._dropped(rel, recorded))
        for rel, data in self._payload.seed().items():
            plan.actions.append(self._seed(rel, data))
        plan.actions += self._merges()
        return plan

    def _read(self, rel: str) -> Optional[bytes]:
        path = self._target / rel
        return path.read_bytes() if path.is_file() else None

    def _managed(self, rel: str, data: bytes, recorded: Optional[str]) -> Action:
        new = Digest.of(data)
        current_bytes = self._read(rel)
        if current_bytes is None:
            return Action(Kind.CREATE, rel, content=data, record=new)
        current = Digest.of(current_bytes)
        if current == new:
            return Action(Kind.UNCHANGED, rel, record=new)
        if recorded is not None and current == recorded:
            return Action(Kind.UPDATE, rel, content=data, record=new)
        why = "changed in this repo since it was installed" if recorded else "already existed before the kit"
        if self._force or rel in self._take:
            return Action(Kind.FORCE, rel, f"{why}; backed up to {rel}.bak", content=data, record=new)
        return Action(Kind.CONFLICT, rel, f"{why}; kept your version (use --force to replace it, with a backup)",
                      record=recorded)

    def _dropped(self, rel: str, recorded: str) -> Action:
        current = self._read(rel)
        if current is None:
            return Action(Kind.UNCHANGED, rel, "no longer part of the kit", record=None)
        if Digest.of(current) == recorded:
            return Action(Kind.REMOVE, rel, "no longer part of the kit", record=None)
        return Action(Kind.KEPT, rel, "no longer part of the kit, but changed here; kept", record=None)

    def _seed(self, rel: str, data: bytes) -> Action:
        if self._read(rel) is not None:
            return Action(Kind.KEPT, rel, "project-owned")
        text = data.decode().replace("{{PROJECT_NAME}}", self._name)
        return Action(Kind.CREATE, rel, "starting point, owned by the project from now on", content=text.encode())

    def _merges(self) -> list:
        actions = []

        def merged(rel: str, new_text: str, detail: str) -> None:
            old = self._read(rel)
            if old is not None and old.decode() == new_text:
                actions.append(Action(Kind.UNCHANGED, rel))
            else:
                kind = Kind.CREATE if old is None else Kind.MERGE
                actions.append(Action(kind, rel, detail, content=new_text.encode()))

        def text(rel: str) -> Optional[str]:
            raw = self._read(rel)
            return raw.decode() if raw is not None else None

        header = f"# {self._name}\n\n"
        merged("CLAUDE.md",
               MarkdownBlocks.CLAUDE.merge(text("CLAUDE.md"), self._payload.fragment("CLAUDE.md"), header),
               "harness rules block (your own content outside the block is kept)")
        merged("README.md",
               MarkdownBlocks.README.merge(text("README.md"), self._payload.fragment("README.md"), header),
               "short 'Working on this repository' section")
        merged(".gitignore",
               GitignoreMerger().merge(text(".gitignore"), self._payload.fragment("gitignore.txt")),
               "harness ignore rules")
        merged(".claude/settings.json",
               SettingsMerger().merge(text(".claude/settings.json"), self._payload.fragment("settings.json")),
               "harness hooks and permissions (your own settings are kept)")
        return actions

    # ---- applying -------------------------------------------------------------------
    def apply(self, plan: Plan) -> Manifest:
        manifest = Manifest.load(self._target)
        managed = set(self._payload.managed())
        for action in plan.actions:
            path = self._target / action.path
            if action.kind == Kind.FORCE:
                shutil.copy2(path, path.with_name(path.name + ".bak"))
            if action.kind in (Kind.CREATE, Kind.UPDATE, Kind.MERGE, Kind.FORCE):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(action.content)
            elif action.kind == Kind.REMOVE:
                path.unlink()
            if action.path in managed or action.path in manifest.files:
                if action.record is None:
                    manifest.files.pop(action.path, None)
                else:
                    manifest.files[action.path] = action.record
        manifest.version = plan.to_version
        manifest.source = self._payload.source or manifest.source
        manifest.installed_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        manifest.save(self._target)
        return manifest
