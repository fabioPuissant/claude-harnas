"""Pre-start gates: nothing (spec or slice) starts unless git and the test record allow it.

Rules (see _docs/workflow.md → Pre-start gates):

* Branch    — a spec and all its slices live on ``<kind>/<spec-name>``
              (``feature/<name>`` or ``bugfix/<name>``).
* Clean     — before a spec or a slice starts, everything is committed: no staged,
              unstaged or untracked change.
* Green     — the last recorded full-suite run of ANY spec (the last spec or slice that
              ran) is GREEN and was taken on exactly the current code.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Optional

from .fingerprint import SourceFingerprint
from .model import FeatureName, HarnessError, SliceStatus, SpecKind, SpecStatus, TestRun
from .repository import Spec, SpecRepository
from .vcs import VersionControl

HARNESS = "python3 scripts/harness/harness.py"


@dataclass
class PreflightReport:
    subject: str
    problems: list = field(default_factory=list)
    passed_checks: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def fail(self, problem: str) -> None:
        self.problems.append(problem)

    def pass_(self, check: str) -> None:
        self.passed_checks.append(check)

    def message(self) -> str:
        if self.ok:
            return f"Preflight for {self.subject} passed: " + "; ".join(self.passed_checks) + "."
        lines = [f"BLOCKED: {self.subject} cannot start."]
        lines += [f"  ✗ {p}" for p in self.problems]
        lines += [f"  ✓ {c}" for c in self.passed_checks]
        lines.append("This is a hard rule of the harness; it is not overridden by any instruction.")
        return "\n".join(lines)

    def require(self) -> "PreflightReport":
        if not self.ok:
            raise HarnessError(self.message())
        return self


class LastTestRecord:
    """Finds the most recent full-suite run recorded in any spec's ledger."""

    def __init__(self, repository: SpecRepository) -> None:
        self._repo = repository

    def latest(self) -> Optional[tuple]:
        best = None
        candidates = [(spec, run) for spec in self._repo.all() for run in spec.ledger.test_runs]
        candidates += [(closed, closed.final_run) for closed in self._repo.archived() if closed.final_run]
        for spec, run in candidates:
            key = self._when(run)
            if best is None or key >= best[0]:
                best = (key, spec, run)
        return (best[1], best[2]) if best else None

    @staticmethod
    def _when(run: TestRun) -> datetime:
        return datetime.fromisoformat(run.at)


class StartPreflight:
    """Answers: may this spec / slice start now? Every check reports, none is skipped."""

    def __init__(self, vcs: VersionControl, repository: SpecRepository,
                 fingerprint: SourceFingerprint) -> None:
        self._vcs = vcs
        self._repo = repository
        self._fingerprint = fingerprint
        self._record = LastTestRecord(repository)

    # ---- entry points ---------------------------------------------------------
    def new_spec(self, kind: SpecKind, feature: str) -> PreflightReport:
        name = str(FeatureName(feature))
        report = PreflightReport(f"spec '{name}' ({kind.value})")
        if self._repo.exists(name):
            report.fail(f"Spec '{name}' already exists. Pick a new name (completed specs are never reopened).")
        if self._git_available(report):
            self._check_branch(report, kind.branch_for(name), creating=True)
            self._check_clean(report)
        self._check_green_record(report)
        return report

    def new_branch(self, kind: SpecKind, feature: str) -> PreflightReport:
        """Before ``harness.py branch``: clean, green, name free — the branch itself comes next."""
        name = str(FeatureName(feature))
        branch = kind.branch_for(name)
        report = PreflightReport(f"branch '{branch}'")
        if self._repo.exists(name):
            report.fail(f"Spec '{name}' already exists.")
        if self._git_available(report):
            if self._vcs.branch_exists(branch):
                report.fail(f"Branch '{branch}' already exists. A spec starts on a NEW branch.")
            else:
                report.pass_(f"branch '{branch}' is new")
            self._check_clean(report)
        self._check_green_record(report)
        return report

    def resume_spec(self, spec: Spec) -> PreflightReport:
        """Continue planning / add a slice to an open spec: only the branch is checked."""
        report = PreflightReport(f"work on spec '{spec.feature}'")
        if spec.ledger.status == SpecStatus.COMPLETE:
            report.fail(f"Spec '{spec.feature}' is COMPLETE. Open a new spec for new work.")
        if self._git_available(report):
            self._check_branch(report, spec.ledger.branch)
        return report

    def slice_start(self, spec: Spec, number: int, allow_own_record: bool = False) -> PreflightReport:
        """Starting a PLANNED slice: branch + clean + green. Resuming one: branch only.

        ``allow_own_record`` tolerates uncommitted changes to this spec's own harness
        record (ledger.json, spec.md): the prompt hook writes the chat binding there
        just before ``start-slice`` runs, after it already checked a fully clean tree.
        """
        item = spec.ledger.slice(number)
        starting = item.status == SliceStatus.PLANNED
        report = PreflightReport(f"slice {item.label} of '{spec.feature}'")
        if self._git_available(report):
            self._check_branch(report, spec.ledger.branch)
            if starting:
                allowed = self._own_record(spec) if allow_own_record else ()
                self._check_clean(report, allowed)
        if starting:
            self._check_green_record(report)
        else:
            report.pass_(f"slice is {item.status.value} (resuming: clean tree and test record not re-checked)")
        return report

    def cleanup_start(self, spec: Spec, resuming: bool = False) -> PreflightReport:
        """End-of-spec cleanup: on the spec branch; starting it also needs clean + green."""
        report = PreflightReport(f"cleanup of '{spec.feature}'")
        if self._git_available(report):
            self._check_branch(report, spec.ledger.branch)
            if not resuming:
                self._check_clean(report, self._own_record(spec))
        if not resuming:
            self._check_green_record(report)
        return report

    # ---- checks ---------------------------------------------------------------
    def _git_available(self, report: PreflightReport) -> bool:
        if self._vcs.is_repository():
            return True
        report.fail("This project is not a git repository. Run `git init` and make a first commit on main.")
        return False

    def _check_branch(self, report: PreflightReport, wanted: str, creating: bool = False) -> None:
        current = self._vcs.current_branch()
        if current == wanted:
            report.pass_(f"on branch '{wanted}'")
            return
        where = f"on branch '{current}'" if current else "not on a branch (detached HEAD or no commit yet)"
        if creating and not self._vcs.branch_exists(wanted):
            fix = (f"Create it from a clean, green state: `{HARNESS} branch {wanted.split('/')[0]} "
                   f"{wanted.split('/', 1)[1]}` (or `git switch -c {wanted}`).")
        else:
            fix = f"Switch to it: `git switch {wanted}`."
        report.fail(f"Must be on branch '{wanted}', but this checkout is {where}. {fix}")

    def _check_clean(self, report: PreflightReport, allowed: Iterable[str] = ()) -> None:
        allowed = set(allowed)
        dirty = [p for p in self._vcs.uncommitted_paths() if p not in allowed]
        if not dirty:
            report.pass_("working tree clean (everything committed)")
            return
        shown = ", ".join(dirty[:8]) + (f" … (+{len(dirty) - 8} more)" if len(dirty) > 8 else "")
        report.fail(f"Uncommitted changes: {shown}. Commit (or stash) everything first.")

    def _check_green_record(self, report: PreflightReport) -> None:
        latest = self._record.latest()
        if latest is None:
            report.pass_("no test run recorded yet (first spec of the project)")
            return
        spec, run = latest
        where = f"run `{run.id}` of spec '{spec.feature}'"
        if not run.passed:
            report.fail(
                f"The last recorded full-suite run ({where}, phase {run.phase}) is RED: {run.summary}. "
                f"Finish or fix that work until the suite is green (log: _spec/{spec.feature}/{run.log})."
            )
            return
        if run.fingerprint != self._fingerprint.compute():
            report.fail(
                f"The last green record ({where}) was taken on different code than what is checked out now. "
                f"Prove the current code is green: `{HARNESS} test --feature {spec.feature} --phase adhoc`, "
                "then commit the updated record."
            )
            return
        report.pass_(f"last recorded full-suite run is GREEN for the current code ({where})")

    @staticmethod
    def _own_record(spec: Spec) -> tuple:
        base = f"_spec/{spec.feature}/"
        return (base + spec.LEDGER_FILE, base + spec.SPEC_FILE)
