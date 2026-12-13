"""Domain model of the harness: specs, slices, test runs, sign-offs.

The Ledger is the aggregate root. It is persisted as ``ledger.json`` and rendered
into the ``HARNESS:STATE`` block of ``spec.md``.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class HarnessError(Exception):
    """A workflow rule was violated. The message is shown to the human / agent."""


class SliceStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    AWAITING_SIGNOFF = "AWAITING_SIGNOFF"
    DONE = "DONE"


class SpecStatus(str, Enum):
    DRAFT = "DRAFT"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETE = "COMPLETE"


class SpecKind(str, Enum):
    """What a spec delivers. Decides the git branch the spec must live on."""

    FEATURE = "feature"
    BUGFIX = "bugfix"

    @classmethod
    def parse(cls, value: str) -> "SpecKind":
        try:
            return cls((value or "").strip().lower())
        except ValueError:
            raise HarnessError(
                f"Unknown spec kind '{value}'. Use one of: {', '.join(k.value for k in cls)}."
            ) from None

    def branch_for(self, feature: str) -> str:
        return f"{self.value}/{feature}"


class FeatureName:
    """Value object: a kebab-case feature name."""

    PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def __init__(self, value: str) -> None:
        if not self.PATTERN.match(value or ""):
            raise HarnessError(
                f"Invalid feature name '{value}'. Use kebab-case, e.g. 'disk-scan'."
            )
        self.value = value

    def __str__(self) -> str:
        return self.value


class Slug:
    """Turns a title into a file-name friendly slug."""

    @staticmethod
    def of(title: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        return slug[:48] or "slice"


@dataclass
class Signoff:
    by: str
    at: str
    note: str = ""

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["Signoff"]:
        return cls(**data) if data else None


@dataclass
class TestRun:
    id: str
    at: str
    phase: str
    passed: bool
    exit_code: int
    summary: str
    fingerprint: str
    log: str
    slice: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "TestRun":
        return cls(**data)


@dataclass
class RedEvidence:
    run_id: str
    at: str
    note: str
    test_snapshot: dict

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["RedEvidence"]:
        return cls(**data) if data else None


@dataclass
class Evaluation:
    verdict: str
    at: str
    report: str

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["Evaluation"]:
        return cls(**data) if data else None


@dataclass
class Approval:
    """The human's approval of the acceptance criteria (the definition of done)."""
    by: str
    at: str
    digest: str
    criteria: list
    note: str = ""

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["Approval"]:
        return cls(**data) if data else None


@dataclass
class Cleanup:
    """The end-of-spec cleanup: AI housekeeping comments removed, suite green afterwards."""
    sessions: list = field(default_factory=list)
    run_id: Optional[str] = None
    at: Optional[str] = None
    report: Optional[str] = None

    @property
    def done(self) -> bool:
        return self.run_id is not None

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["Cleanup"]:
        return cls(**data) if data else None


@dataclass
class Slice:
    number: int
    title: str
    file: str
    status: SliceStatus = SliceStatus.PLANNED
    sessions: list = field(default_factory=list)
    red: Optional[RedEvidence] = None
    green_run_id: Optional[str] = None
    evaluation: Optional[Evaluation] = None
    signoff: Optional[Signoff] = None
    history: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"{self.number:02d}"

    def require_status(self, *allowed: SliceStatus) -> None:
        if self.status not in allowed:
            names = ", ".join(s.value for s in allowed)
            raise HarnessError(
                f"Slice {self.label} is {self.status.value}; this step needs {names}."
            )

    def transition(self, to: SliceStatus, at: str, why: str) -> None:
        self.history.append(
            {"at": at, "from": self.status.value, "to": to.value, "why": why}
        )
        self.status = to

    def bind_session(self, session_id: str) -> None:
        if session_id and session_id not in self.sessions:
            self.sessions.append(session_id)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Slice":
        return cls(
            number=data["number"],
            title=data["title"],
            file=data["file"],
            status=SliceStatus(data.get("status", "PLANNED")),
            sessions=list(data.get("sessions", [])),
            red=RedEvidence.from_dict(data.get("red")),
            green_run_id=data.get("green_run_id"),
            evaluation=Evaluation.from_dict(data.get("evaluation")),
            signoff=Signoff.from_dict(data.get("signoff")),
            history=list(data.get("history", [])),
        )


@dataclass
class Ledger:
    feature: str
    title: str
    created: str
    status: SpecStatus = SpecStatus.DRAFT
    kind: SpecKind = SpecKind.FEATURE
    slices: list = field(default_factory=list)
    test_runs: list = field(default_factory=list)
    signoff: Optional[Signoff] = None
    completed_at: Optional[str] = None
    approval: Optional[Approval] = None
    cleanup: Optional[Cleanup] = None

    @property
    def branch(self) -> str:
        """The only git branch this spec and its slices may be worked on."""
        return self.kind.branch_for(self.feature)

    # ---- slices -------------------------------------------------------------
    def slice(self, number: int) -> Slice:
        for candidate in self.slices:
            if candidate.number == number:
                return candidate
        raise HarnessError(
            f"Spec '{self.feature}' has no slice {number:02d} "
            f"(it has {len(self.slices)} slice(s))."
        )

    def add_slice(self, title: str) -> Slice:
        number = len(self.slices) + 1
        new = Slice(number=number, title=title, file=f"slices/{number:02d}-{Slug.of(title)}.md")
        self.slices.append(new)
        return new

    def slices_before(self, number: int) -> list:
        return [s for s in self.slices if s.number < number]

    def all_slices_done(self) -> bool:
        return bool(self.slices) and all(s.status == SliceStatus.DONE for s in self.slices)

    def slice_for_session(self, session_id: str) -> Optional[Slice]:
        for candidate in self.slices:
            if session_id in candidate.sessions:
                return candidate
        return None

    # ---- test runs ----------------------------------------------------------
    def add_run(self, run: TestRun) -> None:
        self.test_runs.append(run)

    def run(self, run_id: Optional[str]) -> Optional[TestRun]:
        return next((r for r in self.test_runs if r.id == run_id), None)

    def last_run(self, slice_number: Optional[int] = None, phase: Optional[str] = None) -> Optional[TestRun]:
        for run in reversed(self.test_runs):
            if slice_number is not None and run.slice != slice_number:
                continue
            if phase is not None and run.phase != phase:
                continue
            return run
        return None

    # ---- persistence --------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "feature": self.feature,
            "title": self.title,
            "created": self.created,
            "status": self.status.value,
            "kind": self.kind.value,
            "slices": [s.to_dict() for s in self.slices],
            "test_runs": [asdict(r) for r in self.test_runs],
            "signoff": asdict(self.signoff) if self.signoff else None,
            "completed_at": self.completed_at,
            "approval": asdict(self.approval) if self.approval else None,
            "cleanup": asdict(self.cleanup) if self.cleanup else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Ledger":
        return cls(
            feature=data["feature"],
            title=data["title"],
            created=data["created"],
            status=SpecStatus(data.get("status", "DRAFT")),
            kind=SpecKind(data.get("kind", SpecKind.FEATURE.value)),
            slices=[Slice.from_dict(s) for s in data.get("slices", [])],
            test_runs=[TestRun.from_dict(r) for r in data.get("test_runs", [])],
            signoff=Signoff.from_dict(data.get("signoff")),
            completed_at=data.get("completed_at"),
            approval=Approval.from_dict(data.get("approval")),
            cleanup=Cleanup.from_dict(data.get("cleanup")),
        )


class CompletionCheck:
    """Answers: is this spec complete, and if not, why not?"""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger

    def missing(self) -> list:
        ledger = self._ledger
        reasons = []
        if not ledger.slices:
            reasons.append("no slices planned")
        if ledger.approval is None:
            reasons.append("acceptance criteria not approved by the human")
        for s in ledger.slices:
            if s.status != SliceStatus.DONE:
                reasons.append(f"slice {s.label} is {s.status.value}")
            elif s.signoff is None:
                reasons.append(f"slice {s.label} has no human sign-off")
        if ledger.cleanup is None or not ledger.cleanup.done:
            reasons.append("no spec cleanup recorded (/spec-cleanup)")
        final = ledger.last_run(phase="spec-final")
        if final is None or not final.passed:
            reasons.append("no green final full-suite run (spec-final)")
        if ledger.signoff is None:
            reasons.append("spec has no human sign-off")
        return reasons

    def is_complete(self) -> bool:
        return not self.missing()


def plain(value: Any) -> Any:
    """Small helper for JSON serialisation of enums."""
    return value.value if isinstance(value, Enum) else value
