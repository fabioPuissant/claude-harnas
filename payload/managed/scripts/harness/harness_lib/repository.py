"""Persistence of specs: folders under _spec/, ledger.json and the rendered spec.md."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Optional

from .model import FeatureName, HarnessError, Ledger, SpecKind, SpecStatus
from .render import SpecRenderer


class TemplateLibrary:
    """Fills {{placeholders}} in the markdown templates of _spec/_templates."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def render(self, name: str, **values: object) -> str:
        path = self._directory / name
        if not path.exists():
            raise HarnessError(f"Template missing: {path}")
        text = path.read_text()
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", str(value))
        return text


class Spec:
    """A spec folder plus its ledger (the aggregate)."""

    LEDGER_FILE = "ledger.json"
    SPEC_FILE = "spec.md"

    def __init__(self, folder: Path, ledger: Ledger) -> None:
        self.folder = folder
        self.ledger = ledger

    @property
    def feature(self) -> str:
        return self.ledger.feature

    @property
    def spec_md(self) -> Path:
        return self.folder / self.SPEC_FILE

    @property
    def ledger_path(self) -> Path:
        return self.folder / self.LEDGER_FILE

    @property
    def runs_dir(self) -> Path:
        return self.folder / "test-runs"

    def slice_path(self, number: int) -> Path:
        return self.folder / self.ledger.slice(number).file


class SpecRepository:
    def __init__(self, spec_root: Path, renderer: SpecRenderer, templates: TemplateLibrary) -> None:
        self._root = spec_root
        self._renderer = renderer
        self._templates = templates

    # ---- queries ------------------------------------------------------------
    def features(self) -> list:
        if not self._root.exists():
            return []
        return sorted(
            p.name for p in self._root.iterdir()
            if p.is_dir() and not p.name.startswith(("_", ".")) and (p / Spec.LEDGER_FILE).exists()
        )

    def archived(self) -> list:
        """Closed specs: only spec.md with its final record is left."""
        from .archive import ArchivedSpec
        if not self._root.exists():
            return []
        found = []
        for folder in sorted(p for p in self._root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
            if not (folder / Spec.LEDGER_FILE).exists():
                archived = ArchivedSpec.read(folder)
                if archived:
                    found.append(archived)
        return found

    def exists(self, feature: str) -> bool:
        return feature in self.features() or any(a.feature == feature for a in self.archived())

    def get(self, feature: str) -> Spec:
        folder = self._root / feature
        path = folder / Spec.LEDGER_FILE
        if not path.exists() and any(a.feature == feature for a in self.archived()):
            raise HarnessError(f"Spec '{feature}' is closed (COMPLETE and archived); open a new spec for new work.")
        if not path.exists():
            known = ", ".join(self.features()) or "none"
            raise HarnessError(f"No spec '{feature}'. Known specs: {known}.")
        return Spec(folder, Ledger.from_dict(json.loads(path.read_text())))

    def all(self) -> list:
        return [self.get(f) for f in self.features()]

    def resolve(self, feature: Optional[str], statuses: Iterable[SpecStatus] = (SpecStatus.READY, SpecStatus.IN_PROGRESS)) -> Spec:
        """The named spec, or the single spec currently in one of ``statuses``."""
        if feature:
            return self.get(feature)
        wanted = set(statuses)
        candidates = [s for s in self.all() if s.ledger.status in wanted]
        if len(candidates) == 1:
            return candidates[0]
        if not candidates:
            raise HarnessError(
                "No active spec (" + "/".join(s.value for s in wanted) + "). Name the feature explicitly."
            )
        names = ", ".join(s.feature for s in candidates)
        raise HarnessError(f"Several active specs ({names}); name the feature explicitly.")

    def find_cleanup_session(self, session_id: str):
        """The spec whose end-of-spec cleanup this chat session is bound to, or None."""
        if not session_id:
            return None
        for spec in self.all():
            if spec.ledger.cleanup and session_id in spec.ledger.cleanup.sessions:
                return spec
        return None

    def find_session(self, session_id: str):
        """(spec, slice) the given chat session is bound to, or None."""
        if not session_id:
            return None
        for spec in self.all():
            bound = spec.ledger.slice_for_session(session_id)
            if bound is not None:
                return spec, bound
        return None

    # ---- commands -----------------------------------------------------------
    def create(self, feature: str, title: str, created: str,
               kind: SpecKind = SpecKind.FEATURE) -> Spec:
        name = str(FeatureName(feature))
        folder = self._root / name
        if (folder / Spec.LEDGER_FILE).exists():
            raise HarnessError(f"Spec '{name}' already exists.")
        (folder / "slices").mkdir(parents=True, exist_ok=True)
        (folder / "test-runs").mkdir(exist_ok=True)
        spec = Spec(folder, Ledger(feature=name, title=title, created=created, kind=kind))
        if not spec.spec_md.exists():
            spec.spec_md.write_text(
                self._templates.render("spec.md", feature=name, title=title, date=created[:10],
                                       kind=kind.value, branch=spec.ledger.branch)
            )
        self.save(spec)
        return spec

    def create_slice_file(self, spec: Spec, number: int) -> Path:
        item = spec.ledger.slice(number)
        path = spec.folder / item.file
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                self._templates.render(
                    "slice.md", feature=spec.feature, number=item.label, title=item.title
                )
            )
        return path

    def save(self, spec: Spec) -> None:
        spec.ledger_path.write_text(json.dumps(spec.ledger.to_dict(), indent=2) + "\n")
        self._renderer.render_into(spec.spec_md, spec.ledger)
