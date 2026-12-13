"""State machines for specs and slices. Every gate of the process lives here."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .acceptance import AcceptanceCriteria
from .archive import SpecArchiver
from .config import Clock
from .fingerprint import SourceFingerprint
from .model import (Approval, Cleanup, CompletionCheck, Evaluation, HarnessError, RedEvidence,
                    Signoff, SliceStatus, SpecKind, SpecStatus)
from .preflight import StartPreflight
from .repository import Spec, SpecRepository
from .signoff_tokens import SignoffTokenStore
from .testing import TestRunService
from .vcs import VersionControl


class ApprovalCheck:
    """Is the spec's definition of done approved by the human, exactly as it reads now?"""

    @staticmethod
    def token_key(feature: str) -> str:
        return f"approve:{feature}"

    def problem(self, spec: Spec) -> Optional[str]:
        approval = spec.ledger.approval
        if approval is None:
            return (f"The acceptance criteria of '{spec.feature}' are not approved. The human reviews every "
                    f"criterion and types `/approve-spec {spec.feature}`.")
        if AcceptanceCriteria.from_spec(spec.spec_md).digest() != approval.digest:
            return (f"The acceptance criteria of '{spec.feature}' changed after {approval.by} approved them. "
                    f"No slice starts until the human approves them again: `/approve-spec {spec.feature}`.")
        return None


class SpecWorkflow:
    def __init__(self, repository: SpecRepository, tests: TestRunService,
                 tokens: SignoffTokenStore, clock: Clock, preflight: StartPreflight,
                 vcs: VersionControl, fingerprint: SourceFingerprint, archiver: SpecArchiver) -> None:
        self._repo = repository
        self._tests = tests
        self._tokens = tokens
        self._clock = clock
        self._preflight = preflight
        self._vcs = vcs
        self._fingerprint = fingerprint
        self._archiver = archiver
        self.approvals = ApprovalCheck()

    # ---- acceptance criteria ----------------------------------------------------
    def criteria_problems(self, spec: Spec) -> list:
        criteria = AcceptanceCriteria.from_spec(spec.spec_md)
        problems = criteria.problems([s.number for s in spec.ledger.slices])
        if not spec.ledger.slices:
            problems.insert(0, "the spec has no slices yet")
        return problems

    def create_branch(self, kind: SpecKind, feature: str) -> str:
        """Create and switch to ``<kind>/<feature>`` — only from a clean, green state."""
        self._preflight.new_branch(kind, feature).require()
        branch = kind.branch_for(feature)
        self._vcs.create_branch(branch)
        return branch

    def create(self, feature: str, title: str, kind: SpecKind = SpecKind.FEATURE) -> Spec:
        self._preflight.new_spec(kind, feature).require()
        return self._repo.create(feature, title, self._clock.iso(), kind)

    def add_slice(self, spec: Spec, title: str):
        self._preflight.resume_spec(spec).require()
        item = spec.ledger.add_slice(title)
        self._repo.create_slice_file(spec, item.number)
        self._repo.save(spec)
        return item

    def approve_plan(self, spec: Spec, note: str = "") -> Approval:
        """Record the HUMAN's approval of every acceptance criterion (needs the /approve-spec token).

        DRAFT → READY. On an open spec whose criteria changed, it renews the approval.
        """
        ledger = spec.ledger
        if ledger.status == SpecStatus.COMPLETE:
            raise HarnessError(f"Spec '{spec.feature}' is COMPLETE.")
        problems = self.criteria_problems(spec)
        if problems:
            raise HarnessError("The acceptance criteria cannot be approved yet: " + "; ".join(problems) + ".")
        if ledger.approval and self.approvals.problem(spec) is None:
            raise HarnessError(f"The acceptance criteria of '{spec.feature}' are already approved as they read now.")
        try:
            token = self._tokens.consume(self.approvals.token_key(spec.feature), None)
        except HarnessError:
            raise HarnessError(
                f"No human approval token for '{spec.feature}'. Only the human approves the acceptance "
                f"criteria, by typing `/approve-spec {spec.feature}` after reviewing them (tokens expire after 2h)."
            ) from None
        criteria = AcceptanceCriteria.from_spec(spec.spec_md)
        ledger.approval = Approval(by=token.by, at=self._clock.iso(), digest=criteria.digest(),
                                   criteria=criteria.ids, note=note or token.note)
        if ledger.status == SpecStatus.DRAFT:
            ledger.status = SpecStatus.READY
        self._repo.save(spec)
        return ledger.approval

    # ---- end-of-spec cleanup ------------------------------------------------------
    def start_cleanup(self, spec: Spec, session_id: str = "") -> None:
        ledger = spec.ledger
        open_slices = [s.label for s in ledger.slices if s.status != SliceStatus.DONE or s.signoff is None]
        if ledger.status != SpecStatus.IN_PROGRESS or not ledger.slices or open_slices:
            raise HarnessError("Spec cleanup runs after the last slice: every slice must be DONE and signed off"
                               + (f" (open: {', '.join(open_slices)})." if open_slices else "."))
        resuming = ledger.cleanup is not None and bool(ledger.cleanup.sessions) and not ledger.cleanup.done
        self._preflight.cleanup_start(spec, resuming).require()
        ledger.cleanup = ledger.cleanup or Cleanup()
        if ledger.cleanup.done:
            ledger.cleanup = Cleanup(sessions=ledger.cleanup.sessions)  # cleanup again: new evidence needed
        if session_id and session_id not in ledger.cleanup.sessions:
            ledger.cleanup.sessions.append(session_id)
        self._repo.save(spec)

    def record_cleanup(self, spec: Spec, report: str) -> None:
        ledger = spec.ledger
        if ledger.cleanup is None:
            raise HarnessError("Start the cleanup first (/spec-cleanup).")
        run = ledger.last_run()
        if run is None or run.phase != "cleanup" or run.slice is not None or not run.passed:
            raise HarnessError("The latest full-suite run must be a GREEN cleanup run "
                               f"(`harness.py test --feature {spec.feature} --phase cleanup`).")
        if run.fingerprint != self._fingerprint.compute():
            raise HarnessError("Code changed after the cleanup run. Run the cleanup test run again.")
        if not (spec.folder / report).exists():
            raise HarnessError(f"Cleanup report not found: _spec/{spec.feature}/{report}")
        ledger.cleanup.run_id = run.id
        ledger.cleanup.at = self._clock.iso()
        ledger.cleanup.report = report
        self._repo.save(spec)

    def signoff(self, spec: Spec, note: str = "") -> None:
        ledger = spec.ledger
        if ledger.status == SpecStatus.COMPLETE:
            raise HarnessError(f"Spec '{spec.feature}' is already COMPLETE.")
        not_done = [s.label for s in ledger.slices if s.status != SliceStatus.DONE or s.signoff is None]
        if not ledger.slices or not_done:
            raise HarnessError(
                "Every slice must be DONE and signed off first. Open: " + (", ".join(not_done) or "no slices")
            )
        cleanup_run = ledger.run(ledger.cleanup.run_id) if ledger.cleanup and ledger.cleanup.done else None
        if cleanup_run is None:
            raise HarnessError("Run /spec-cleanup first: AI housekeeping comments are removed before the spec closes.")
        if cleanup_run.fingerprint != self._fingerprint.compute():
            raise HarnessError("Code changed after the spec cleanup. Run /spec-cleanup again.")
        token = self._tokens.consume(spec.feature, None)
        run = self._tests.run(spec, None, "spec-final")
        if not run.passed:
            raise HarnessError(f"Final full test run is RED ({run.summary}). Spec cannot be completed. Log: {run.log}")
        ledger.signoff = Signoff(by=token.by, at=self._clock.iso(), note=note or token.note)
        ledger.completed_at = self._clock.iso()
        ledger.status = SpecStatus.COMPLETE
        missing = CompletionCheck(ledger).missing()
        if missing:  # defensive: should be impossible here
            raise HarnessError("Completion check failed: " + "; ".join(missing))
        self._repo.save(spec)
        self.closed_files = self._archiver.archive(spec.folder, ledger)


class SliceWorkflow:
    def __init__(self, repository: SpecRepository, tests: TestRunService,
                 fingerprint: SourceFingerprint, tokens: SignoffTokenStore, clock: Clock,
                 preflight: StartPreflight) -> None:
        self._repo = repository
        self._tests = tests
        self._fingerprint = fingerprint
        self._tokens = tokens
        self._clock = clock
        self._preflight = preflight

    # ---- chat binding -------------------------------------------------------
    def bind_session(self, spec: Spec, number: int, session_id: str) -> None:
        item = spec.ledger.slice(number)
        item.bind_session(session_id)
        self._repo.save(spec)

    # ---- lifecycle ----------------------------------------------------------
    def start(self, spec: Spec, number: int) -> None:
        ledger = spec.ledger
        if ledger.status not in (SpecStatus.READY, SpecStatus.IN_PROGRESS):
            raise HarnessError(
                f"Spec '{spec.feature}' is {ledger.status.value}. Slices can be built only when "
                "the spec plan is approved (READY) or IN_PROGRESS."
            )
        item = ledger.slice(number)
        blocking = [s.label for s in ledger.slices_before(number) if s.status != SliceStatus.DONE]
        if blocking:
            raise HarnessError(f"Earlier slice(s) {', '.join(blocking)} are not DONE (signed off) yet.")
        if item.status == SliceStatus.AWAITING_SIGNOFF:
            raise HarnessError(
                f"Slice {item.label} is awaiting human sign-off. The human types /signoff-slice {number}, "
                f"or run `harness.py reopen-slice {number}` to change it."
            )
        item.require_status(SliceStatus.PLANNED, SliceStatus.IN_PROGRESS)
        unapproved = ApprovalCheck().problem(spec)
        if unapproved:
            raise HarnessError(unapproved)
        self._preflight.slice_start(spec, number, allow_own_record=True).require()
        if item.status == SliceStatus.PLANNED:
            item.transition(SliceStatus.IN_PROGRESS, self._clock.iso(), "build started")
        ledger.status = SpecStatus.IN_PROGRESS
        self._repo.save(spec)

    def record_red(self, spec: Spec, number: int, note: str) -> RedEvidence:
        item = spec.ledger.slice(number)
        item.require_status(SliceStatus.IN_PROGRESS)
        run = spec.ledger.last_run(number)
        if run is None or run.phase != "red":
            raise HarnessError(
                f"Run `harness.py test --slice {number} --phase red` right after writing the tests; "
                "the latest run of this slice must be that RED run."
            )
        if run.passed:
            raise HarnessError(
                "The RED run passed. New tests must FAIL before implementation — "
                "otherwise they do not prove anything. Strengthen the tests."
            )
        if run.fingerprint != self._fingerprint.compute():
            raise HarnessError("Code changed since the RED run. Re-run the RED phase test run.")
        item.red = RedEvidence(run.id, self._clock.iso(), note, self._fingerprint.test_snapshot())
        item.history.append({"at": self._clock.iso(), "event": "red recorded", "run": run.id})
        self._repo.save(spec)
        return item.red

    def test_changes(self, spec: Spec, number: int) -> dict:
        item = spec.ledger.slice(number)
        if item.red is None:
            raise HarnessError(f"Slice {item.label} has no RED evidence yet.")
        return self._fingerprint.test_changes_since(item.red.test_snapshot)

    def record_evaluation(self, spec: Spec, number: int, verdict: str, report: str) -> None:
        item = spec.ledger.slice(number)
        item.require_status(SliceStatus.IN_PROGRESS)
        if item.red is None:
            raise HarnessError("Record RED evidence before evaluating.")
        verdict = verdict.upper()
        if verdict not in ("PASS", "FAIL"):
            raise HarnessError("Verdict must be PASS or FAIL.")
        if not (spec.folder / report).exists() and not Path(report).exists():
            raise HarnessError(f"Evaluation report not found: {report}")
        item.evaluation = Evaluation(verdict, self._clock.iso(), report)
        item.history.append({"at": self._clock.iso(), "event": f"evaluation {verdict}", "report": report})
        self._repo.save(spec)

    def submit(self, spec: Spec, number: int, acknowledge_test_changes: bool = False) -> None:
        item = spec.ledger.slice(number)
        item.require_status(SliceStatus.IN_PROGRESS)
        if item.red is None:
            raise HarnessError("No RED evidence recorded — red/green was not followed.")
        if item.evaluation is None or item.evaluation.verdict != "PASS":
            raise HarnessError("The slice-evaluator verdict must be PASS before submitting.")
        changes = self._fingerprint.test_changes_since(item.red.test_snapshot)
        if (changes["removed"] or changes["modified"]) and not acknowledge_test_changes:
            raise HarnessError(
                "Tests written in RED were changed/removed since RED: "
                f"modified={changes['modified']} removed={changes['removed']}. "
                "The evaluator must justify this in its report; then pass --ack-test-changes."
            )
        run = spec.ledger.last_run(number)
        if run is None or run.phase not in ("green", "final") or not run.passed:
            raise HarnessError(
                f"The latest full-suite run of slice {item.label} must be GREEN "
                f"(`harness.py test --slice {number} --phase final`)."
            )
        if run.fingerprint != self._fingerprint.compute():
            raise HarnessError("Code changed after the last green run. Run the full suite again (phase final).")
        item.green_run_id = run.id
        item.transition(SliceStatus.AWAITING_SIGNOFF, self._clock.iso(), f"green run {run.id}")
        self._repo.save(spec)

    def reopen(self, spec: Spec, number: int, reason: str) -> None:
        item = spec.ledger.slice(number)
        item.require_status(SliceStatus.AWAITING_SIGNOFF)
        item.green_run_id = None
        item.evaluation = None
        item.transition(SliceStatus.IN_PROGRESS, self._clock.iso(), f"reopened: {reason}")
        self._repo.save(spec)

    def signoff(self, spec: Spec, number: int, note: str = "") -> None:
        item = spec.ledger.slice(number)
        item.require_status(SliceStatus.AWAITING_SIGNOFF)
        green = spec.ledger.run(item.green_run_id)
        if green is None or green.fingerprint != self._fingerprint.compute():
            raise HarnessError(
                "The code is not the code that was tested green. Reopen the slice, "
                "run the full suite again and resubmit."
            )
        token = self._tokens.consume(spec.feature, number)
        item.signoff = Signoff(by=token.by, at=self._clock.iso(), note=note or token.note)
        item.transition(SliceStatus.DONE, self._clock.iso(), f"signed off by {token.by}")
        self._repo.save(spec)

    def next_slice(self, spec: Spec) -> Optional[int]:
        for item in spec.ledger.slices:
            if item.status != SliceStatus.DONE:
                return item.number
        return None
