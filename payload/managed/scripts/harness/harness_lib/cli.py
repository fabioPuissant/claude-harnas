"""Command line interface of the harness (python3 scripts/harness/harness.py ...)."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Optional

from .container import Harness
from .model import CompletionCheck, HarnessError, SpecKind, SpecStatus


class CommandLine:
    ANY_STATUS = tuple(SpecStatus)

    def __init__(self, harness_factory=Harness) -> None:
        self._factory = harness_factory
        self._parser = self._build_parser()

    # ---- parser -------------------------------------------------------------
    def _build_parser(self) -> argparse.ArgumentParser:
        p = argparse.ArgumentParser(prog="harness.py", description="Spec / slice / red-green harness.")
        sub = p.add_subparsers(dest="command", required=True)

        def slice_cmd(name: str, help_text: str):
            c = sub.add_parser(name, help=help_text)
            c.add_argument("slice", type=int)
            c.add_argument("--feature")
            return c

        kinds = [k.value for k in SpecKind]
        c = sub.add_parser("branch", help="create + switch to <kind>/<name> (needs clean tree and green record)")
        c.add_argument("kind", choices=kinds); c.add_argument("feature")
        c = sub.add_parser("preflight", help="check the pre-start gates without changing anything")
        pre = c.add_subparsers(dest="target", required=True)
        c = pre.add_parser("spec", help="may a new spec start (or an open one be continued)?")
        c.add_argument("kind", choices=kinds); c.add_argument("feature")
        c = pre.add_parser("slice", help="may this slice start?")
        c.add_argument("slice", type=int); c.add_argument("--feature")
        c = sub.add_parser("init-spec", help="create _spec/<feature>/ (status DRAFT) — on branch <kind>/<feature>, clean, green")
        c.add_argument("feature"); c.add_argument("--title", required=True)
        c.add_argument("--kind", required=True, choices=kinds)
        c = sub.add_parser("add-slice", help="append a slice to a spec and create its file")
        c.add_argument("feature"); c.add_argument("--title", required=True)
        c = sub.add_parser("approve-plan", help="record the HUMAN approval of the acceptance criteria (token from /approve-spec); DRAFT -> READY")
        c.add_argument("feature"); c.add_argument("--note", default="")
        c = sub.add_parser("criteria", help="list the acceptance criteria and whether they are approved as they read now")
        c.add_argument("--feature")
        c = sub.add_parser("start-cleanup", help="start the end-of-spec cleanup (all slices DONE; normally via /spec-cleanup)")
        c.add_argument("--feature")
        c = sub.add_parser("record-cleanup", help="record the cleanup (latest run must be a green cleanup run)")
        c.add_argument("--feature"); c.add_argument("--report", required=True, help="path relative to the spec folder")

        slice_cmd("start-slice", "PLANNED -> IN_PROGRESS (previous slices must be DONE)")
        c = sub.add_parser("test", help="run the FULL app test suite and record it")
        c.add_argument("--feature"); c.add_argument("--slice", type=int)
        c.add_argument("--phase", required=True, choices=["baseline", "red", "green", "final", "cleanup", "spec-final", "adhoc"])
        slice_cmd("record-red", "record that the new tests fail (latest run must be a failing red run)").add_argument("--note", required=True)
        slice_cmd("test-changes", "list test files changed since RED")
        c = slice_cmd("record-evaluation", "record the slice-evaluator verdict")
        c.add_argument("--verdict", required=True, choices=["PASS", "FAIL", "pass", "fail"])
        c.add_argument("--report", required=True, help="path relative to the spec folder")
        slice_cmd("submit", "IN_PROGRESS -> AWAITING_SIGNOFF (needs RED, PASS, green run for current code)").add_argument("--ack-test-changes", action="store_true")
        slice_cmd("reopen-slice", "AWAITING_SIGNOFF -> IN_PROGRESS").add_argument("--reason", required=True)
        slice_cmd("signoff-slice", "record HUMAN sign-off (needs token from /signoff-slice)").add_argument("--note", default="")
        c = sub.add_parser("signoff-spec", help="final full run + HUMAN spec sign-off -> COMPLETE")
        c.add_argument("--feature"); c.add_argument("--note", default="")
        c = sub.add_parser("status", help="show specs and slices")
        c.add_argument("--feature"); c.add_argument("--json", action="store_true")
        c = sub.add_parser("next", help="print the next slice to build")
        c.add_argument("--feature")
        c = sub.add_parser("render", help="re-render the HARNESS:STATE block of spec.md")
        c.add_argument("--feature")
        sub.add_parser("personal-skills", help="list your user-level skills (~/.claude/skills) and how they relate to the harness")
        c = sub.add_parser("check-skill", help="validate a personal skill for adoption (front matter)")
        c.add_argument("name")
        c = sub.add_parser("adopt-skill", help="copy a personal skill into .claude/skills (needs token from /adopt-skill)")
        c.add_argument("name")
        c.add_argument("--remove-personal", action="store_true",
                       help="delete the user-level copy afterwards (it would otherwise shadow the harness version for you)")
        c = sub.add_parser("whoami", help="which slice a chat session is bound to")
        c.add_argument("--session", required=True)
        return p

    # ---- dispatch -----------------------------------------------------------
    def run(self, argv: Optional[list] = None) -> int:
        args = self._parser.parse_args(argv)
        harness = self._factory()
        try:
            handler = getattr(self, "_cmd_" + args.command.replace("-", "_"))
            return handler(harness, args) or 0
        except HarnessError as error:
            print(f"HARNESS GATE: {error}", file=sys.stderr)
            return 2

    # ---- commands -----------------------------------------------------------
    def _cmd_branch(self, h: Harness, a) -> int:
        branch = h.specs.create_branch(SpecKind.parse(a.kind), a.feature)
        print(f"On new branch '{branch}'. Now type: /new-spec {a.kind} {a.feature}")

    def _cmd_preflight(self, h: Harness, a) -> int:
        if a.target == "spec":
            kind = SpecKind.parse(a.kind)
            if h.repository.exists(a.feature):
                spec = h.repository.get(a.feature)
                if spec.ledger.kind != kind:
                    raise HarnessError(f"Spec '{a.feature}' is a {spec.ledger.kind.value}, not a {kind.value}.")
                report = h.preflight.resume_spec(spec)
            else:
                report = h.preflight.new_spec(kind, a.feature)
        else:
            spec = h.repository.resolve(a.feature)
            report = h.preflight.slice_start(spec, a.slice, allow_own_record=True)
        print(report.message(), file=sys.stdout if report.ok else sys.stderr)
        return 0 if report.ok else 2

    def _cmd_init_spec(self, h: Harness, a) -> int:
        spec = h.specs.create(a.feature, a.title, SpecKind.parse(a.kind))
        print(f"Created {spec.spec_md.relative_to(h.config.root)} (DRAFT, {spec.ledger.kind.value}, "
              f"branch {spec.ledger.branch})")

    def _cmd_add_slice(self, h: Harness, a) -> int:
        spec = h.repository.get(a.feature)
        item = h.specs.add_slice(spec, a.title)
        print(f"Slice {item.label}: {item.title} -> {(spec.folder / item.file).relative_to(h.config.root)}")

    def _cmd_approve_plan(self, h: Harness, a) -> int:
        spec = h.repository.get(a.feature)
        approval = h.specs.approve_plan(spec, a.note)
        print(f"Acceptance criteria {', '.join(approval.criteria)} of '{spec.feature}' approved by {approval.by}. "
              f"Spec is {spec.ledger.status.value}. Commit, then build in a NEW chat: /build-slice "
              f"{h.slices.next_slice(spec) or 1}")

    def _cmd_criteria(self, h: Harness, a) -> int:
        from .acceptance import AcceptanceCriteria
        from .model import SpecStatus as S
        spec = h.repository.resolve(a.feature, (S.DRAFT, S.READY, S.IN_PROGRESS))
        for c in AcceptanceCriteria.from_spec(spec.spec_md).items:
            where = f"slice {c.slice:02d}" if c.slice else "no slice"
            print(f"{c.id} ({where}): {c.text}")
        problems = h.specs.criteria_problems(spec)
        unapproved = h.specs.approvals.problem(spec)
        if problems:
            print("Not approvable yet: " + "; ".join(problems))
        print(unapproved or f"Approved by {spec.ledger.approval.by} at {spec.ledger.approval.at}.")
        return 0 if not (problems or unapproved) else 2

    def _cmd_start_cleanup(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature, (SpecStatus.IN_PROGRESS,))
        h.specs.start_cleanup(spec)
        print(json.dumps({"feature": spec.feature, "branch": spec.ledger.branch,
                          "base_branch": h.config.base_branch, "spec_folder": str(spec.folder.relative_to(h.config.root)),
                          "report": "cleanup.md", "test_command": h.config.resolved_test_command()}, indent=2))

    def _cmd_record_cleanup(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature, (SpecStatus.IN_PROGRESS,))
        h.specs.record_cleanup(spec, a.report)
        print(f"Cleanup of '{spec.feature}' recorded. Commit, then the human types /signoff-spec.")

    def _cmd_start_slice(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        h.slices.start(spec, a.slice)
        item = spec.ledger.slice(a.slice)
        root = h.config.root
        print(json.dumps({
            "feature": spec.feature, "slice": item.number, "title": item.title,
            "status": item.status.value, "spec": str(spec.spec_md.relative_to(root)),
            "slice_file": str(spec.slice_path(item.number).relative_to(root)),
            "spec_folder": str(spec.folder.relative_to(root)),
            "test_command": h.config.resolved_test_command(),
            "red_recorded": item.red is not None,
            "evaluation": item.evaluation.verdict if item.evaluation else None,
        }, indent=2))

    def _cmd_test(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature, self.ANY_STATUS if a.slice is None else (SpecStatus.READY, SpecStatus.IN_PROGRESS))
        run = h.tests.run(spec, a.slice, a.phase)
        verdict = "GREEN" if run.passed else "RED"
        print(f"{verdict}  run={run.id}  phase={run.phase}  summary: {run.summary}")
        print(f"log: {(spec.folder / run.log).relative_to(h.config.root)}")
        if not run.passed and a.phase == "red":
            print("(a failing run is what the RED phase expects — check it fails for the right reason)")
        return 0 if run.passed else 1

    def _cmd_record_red(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        evidence = h.slices.record_red(spec, a.slice, a.note)
        print(f"RED recorded from run {evidence.run_id}; {len(evidence.test_snapshot)} test file(s) snapshotted.")

    def _cmd_test_changes(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        print(json.dumps(h.slices.test_changes(spec, a.slice), indent=2))

    def _cmd_record_evaluation(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        h.slices.record_evaluation(spec, a.slice, a.verdict, a.report)
        print(f"Evaluation {a.verdict.upper()} recorded for slice {a.slice:02d}.")

    def _cmd_submit(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        h.slices.submit(spec, a.slice, a.ack_test_changes)
        print(f"Slice {a.slice:02d} is AWAITING_SIGNOFF. The human types: /signoff-slice {a.slice} [note]")

    def _cmd_reopen_slice(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        h.slices.reopen(spec, a.slice, a.reason)
        print(f"Slice {a.slice:02d} reopened (IN_PROGRESS). Re-evaluate and resubmit when green.")

    def _cmd_signoff_slice(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        h.slices.signoff(spec, a.slice, a.note)
        item = spec.ledger.slice(a.slice)
        nxt = h.slices.next_slice(spec)
        print(f"Slice {item.label} DONE — signed off by {item.signoff.by}.")
        print(f"Next: open a NEW chat and type /build-slice {nxt}" if nxt else
              "All slices DONE. The human closes the spec with /signoff-spec in a new chat.")

    def _cmd_signoff_spec(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature, (SpecStatus.IN_PROGRESS,))
        h.specs.signoff(spec, a.note)
        print(f"Spec '{spec.feature}' is COMPLETE and closed. Recorded in {spec.spec_md.relative_to(h.config.root)}; "
              f"removed from the folder: {', '.join(h.specs.closed_files) or 'nothing'}.")

    def _cmd_status(self, h: Harness, a) -> int:
        specs = [h.repository.get(a.feature)] if a.feature else h.repository.all()
        if a.json:
            print(json.dumps([s.ledger.to_dict() for s in specs], indent=2))
            return 0
        archived = [] if a.feature else h.repository.archived()
        if not specs and not archived:
            print("No specs yet. Start with /triage or /new-spec <feature|bugfix> <spec-name>.")
        for closed in archived:
            print(f"■ {closed.feature} — {closed.title} [COMPLETE, closed]")
        for spec in specs:
            ledger = spec.ledger
            print(f"■ {spec.feature} — {ledger.title} [{ledger.status.value}] {ledger.kind.value} · branch {ledger.branch}")
            for item in ledger.slices:
                sign = f" signed off by {item.signoff.by}" if item.signoff else ""
                print(f"   {item.label} {item.status.value:<17} {item.title}{sign}")
            last = ledger.last_run()
            if last:
                print(f"   last run: {last.id} {'GREEN' if last.passed else 'RED'} — {last.summary}")
            missing = CompletionCheck(ledger).missing()
            print("   complete: yes" if not missing else "   missing: " + "; ".join(missing))

    def _cmd_next(self, h: Harness, a) -> int:
        spec = h.repository.resolve(a.feature)
        nxt = h.slices.next_slice(spec)
        print(nxt if nxt else "none")

    def _cmd_render(self, h: Harness, a) -> int:
        for spec in ([h.repository.get(a.feature)] if a.feature else h.repository.all()):
            h.repository.save(spec)
            print(f"rendered {spec.spec_md.relative_to(h.config.root)}")

    def _cmd_personal_skills(self, h: Harness, a) -> int:
        lib = h.skill_library
        skills = lib.personal_skills()
        if not skills:
            print(f"No personal skills in {lib.personal_dir}. Create one with /new-skill.")
        for skill in skills:
            problems = lib.problems(skill)
            relation = lib.relation(skill)
            hint = ("adoptable → /adopt-skill " + skill.name) if not problems else "not adoptable: " + "; ".join(problems)
            if relation == "same as harness":
                hint = "already in the harness"
            print(f"■ {skill.name} ({relation}) — {hint}")

    def _cmd_check_skill(self, h: Harness, a) -> int:
        skill = h.skills.check(a.name)
        print(f"Personal skill '{skill.name}' ({h.skill_library.relation(skill)}) can be adopted. "
              f"Only the human decides: /adopt-skill {skill.name}")

    def _cmd_adopt_skill(self, h: Harness, a) -> int:
        name, replaced, by = h.skills.adopt(a.name, a.remove_personal)
        verb = "replaced" if replaced else "added"
        print(f"Skill '{name}' {verb} in .claude/skills/{name}/ (adopted by {by}). Commit it to share it.")
        if not a.remove_personal:
            print(f"Note: your personal copy ~/.claude/skills/{name}/ still exists and takes precedence for you "
                  "over the harness version (personal > project).")

    def _cmd_whoami(self, h: Harness, a) -> int:
        bound = h.repository.find_session(a.session)
        if not bound:
            print("not bound to any slice")
            return 1
        spec, item = bound
        print(f"{spec.feature} slice {item.label} ({item.status.value})")
