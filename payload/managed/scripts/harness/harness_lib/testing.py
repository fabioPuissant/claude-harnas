"""Running the FULL app test suite and recording the result in the ledger."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import Clock
from .fingerprint import SourceFingerprint
from .model import HarnessError, TestRun
from .repository import Spec, SpecRepository


@dataclass
class TestOutcome:
    exit_code: int
    output: str
    ran: bool = True

    @property
    def passed(self) -> bool:
        return self.exit_code == 0

    def summary(self) -> str:
        if not self.ran:
            return self.output
        lines = [line.strip() for line in self.output.splitlines() if line.strip()]
        return (lines[-1] if lines else f"exit code {self.exit_code}")[:160]


class TestRunner:
    """Runs the project's whole test command. Never a subset."""

    def __init__(self, command: Optional[str], root: Path, timeout_seconds: int) -> None:
        self._command = command
        self._root = root
        self._timeout = timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self._command)

    def run(self) -> TestOutcome:
        if not self._command:
            raise HarnessError(
                "No test command configured or detected. Set 'test_command' in "
                ".claude/harness.json (or add Package.swift / package.json / pyproject.toml). "
                "The first slice of the first spec must bootstrap the project and its test suite."
            )
        try:
            completed = subprocess.run(
                self._command, shell=True, cwd=self._root, capture_output=True,
                text=True, timeout=self._timeout,
            )
        except subprocess.TimeoutExpired as exc:
            output = (exc.stdout or "") + (exc.stderr or "") if isinstance(exc.stdout, str) else ""
            return TestOutcome(124, output + f"\nTIMEOUT after {self._timeout}s")
        return TestOutcome(completed.returncode, (completed.stdout or "") + (completed.stderr or ""))


class TestRunService:
    """Runs the suite, stores the log next to the spec and records a TestRun."""

    PHASES = ("baseline", "red", "green", "final", "cleanup", "spec-final", "adhoc")

    def __init__(self, runner: TestRunner, fingerprint: SourceFingerprint,
                 repository: SpecRepository, clock: Clock) -> None:
        self._runner = runner
        self._fingerprint = fingerprint
        self._repository = repository
        self._clock = clock

    def run(self, spec: Spec, slice_number: Optional[int], phase: str) -> TestRun:
        if phase not in self.PHASES:
            raise HarnessError(f"Unknown phase '{phase}'. Use one of: {', '.join(self.PHASES)}.")
        if slice_number is not None:
            spec.ledger.slice(slice_number)  # validates
        if not self._runner.configured and phase == "baseline":
            outcome = TestOutcome(0, "no test suite yet — project not bootstrapped (allowed for baseline only)", ran=False)
        else:
            outcome = self._runner.run()

        where = f"s{slice_number:02d}" if slice_number is not None else "spec"
        run_id = f"{self._clock.stamp()}-{where}-{phase}"
        suffix = 2
        while spec.ledger.run(run_id) is not None:
            run_id = f"{self._clock.stamp()}-{where}-{phase}-{suffix}"
            suffix += 1
        spec.runs_dir.mkdir(parents=True, exist_ok=True)
        log_path = spec.runs_dir / f"{run_id}.log"
        log_path.write_text(
            f"# phase={phase} slice={slice_number} exit={outcome.exit_code}\n{outcome.output}"
        )
        run = TestRun(
            id=run_id, at=self._clock.iso(), phase=phase, passed=outcome.passed,
            exit_code=outcome.exit_code, summary=outcome.summary(),
            fingerprint=self._fingerprint.compute(),
            log=log_path.relative_to(spec.folder).as_posix(), slice=slice_number,
        )
        spec.ledger.add_run(run)
        self._repository.save(spec)
        return run
