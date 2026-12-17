"""``./install <repo>`` — install or upgrade the harness; ``./install status <repo>`` — show it."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .installer import Installer, Kind, Plan
from .manifest import Manifest
from .payload import Payload
from .release import Release

KIT_ROOT = Path(__file__).resolve().parents[2]


class Report:
    """Prints a plan for a human."""

    LABELS = [
        (Kind.CREATE, "created"), (Kind.UPDATE, "updated"), (Kind.MERGE, "merged"),
        (Kind.REMOVE, "removed"), (Kind.FORCE, "replaced (backup made)"),
        (Kind.CONFLICT, "NOT changed — needs your attention"), (Kind.KEPT, "kept (yours)"),
    ]

    def __init__(self, out=None) -> None:
        self._out = out or sys.stdout

    def show(self, plan: Plan, applied: bool) -> None:
        print_ = lambda s="": print(s, file=self._out)  # noqa: E731
        verb = "" if applied else "would be "
        frm = plan.from_version or "not installed"
        print_(f"claude-harness {plan.to_version} → {plan.target}  (was: {frm})")
        for kind, label in self.LABELS:
            items = plan.of(kind)
            if not items:
                continue
            if kind == Kind.KEPT or (kind == Kind.CREATE and len(items) > 8):
                print_(f"  {verb}{label}: {len(items)} file(s)")
                continue
            print_(f"  {verb if kind != Kind.CONFLICT else ''}{label}: {len(items)}")
            for a in items:
                print_(f"    {a.path}" + (f" — {a.detail}" if a.detail and kind in (Kind.CONFLICT, Kind.FORCE, Kind.MERGE, Kind.REMOVE) else ""))
        print_(f"  unchanged: {len(plan.of(Kind.UNCHANGED))}")


class PlanDocument:
    """The plan as JSON, for tools and for the /install-harness skill."""

    def __init__(self, payload: Payload, release: Release) -> None:
        self._payload = payload
        self._release = release

    def build(self, plan: Plan, applied: bool, git: "GitCheck") -> dict:
        actions = []
        for action in plan.actions:
            item = {"kind": action.kind.value, "path": action.path, "detail": action.detail}
            if action.kind in (Kind.CONFLICT, Kind.FORCE):
                item["kit_source"] = str(self._source(action.path))
            actions.append(item)
        notes = self._release.notes.between(plan.from_version, plan.to_version) \
            if plan.from_version != plan.to_version else []
        return {
            "kit_version": plan.to_version,
            "installed_version": plan.from_version,
            "target": str(plan.target),
            "kit": {"root": str(self._payload.root), "source": self._payload.source},
            "applied": applied,
            "git": {"repository": git.is_repository(), "has_commit": git.is_repository() and git.has_commit()},
            "counts": {kind.value: len(plan.of(kind)) for kind in Kind if plan.of(kind)},
            "conflicts": [a for a in actions if a["kind"] == Kind.CONFLICT.value],
            "actions": [a for a in actions if a["kind"] != Kind.UNCHANGED.value],
            "release_notes": [{"version": e.version, "date": e.date, "markdown": e.as_markdown()} for e in notes],
        }

    def _source(self, rel: str) -> Path:
        if rel == Payload.RELEASE_NOTES:
            return self._payload.root / "CHANGELOG.md"
        return self._payload.root / "payload" / "managed" / rel


class GitCheck:
    def __init__(self, target: Path) -> None:
        self._target = target

    def is_repository(self) -> bool:
        try:
            result = subprocess.run(["git", "-C", str(self._target), "rev-parse", "--is-inside-work-tree"],
                                    capture_output=True, text=True, timeout=15)
        except OSError:
            return False
        return result.returncode == 0

    def has_commit(self) -> bool:
        result = subprocess.run(["git", "-C", str(self._target), "rev-parse", "--verify", "--quiet", "HEAD"],
                                capture_output=True, text=True, timeout=15)
        return result.returncode == 0


class CommandLine:
    def __init__(self, kit_root: Path = KIT_ROOT) -> None:
        self._payload = Payload(kit_root)
        self._release = Release(kit_root)

    def _parser(self) -> argparse.ArgumentParser:
        p = argparse.ArgumentParser(
            prog="install",
            description="Install or upgrade the claude-harness (spec-driven, sliced, red/green Claude Code "
                        "workflow) in a new or existing repository.")
        sub = p.add_subparsers(dest="command")
        sub.add_parser("release", help="(kit maintainers) record the release of the current VERSION")
        sub.add_parser("check", help="(kit maintainers) is the payload released: version, notes, lock?")
        sub.add_parser("version", help="kit version and its release notes")
        for name, help_text in (("apply", "install or upgrade (default)"), ("status", "show what an install would change")):
            c = sub.add_parser(name, help=help_text)
            c.add_argument("target", help="path of the repository to set up")
            c.add_argument("--name", help="project name for new CLAUDE.md / README.md (default: folder name)")
            c.add_argument("--json", action="store_true", help="print the plan as JSON")
            if name == "apply":
                c.add_argument("--force", action="store_true",
                               help="replace harness files you changed (each one is backed up to <file>.bak)")
                c.add_argument("--take", action="append", default=[], metavar="PATH",
                               help="replace only this changed harness file with the kit's version "
                                    "(backup made); repeatable")
                c.add_argument("--dry-run", action="store_true", help="show the plan, write nothing")
        return p

    def run(self, argv: Optional[list] = None) -> int:
        argv = list(sys.argv[1:] if argv is None else argv)
        if argv and argv[0] not in ("apply", "status", "release", "check", "version", "-h", "--help"):
            argv.insert(0, "apply")
        args = self._parser().parse_args(argv)
        if not args.command:
            self._parser().print_help()
            return 1
        if args.command in ("release", "check", "version"):
            return {"release": self._cut, "check": self._check, "version": self._version}[args.command]()
        target = Path(args.target).expanduser().resolve()
        if not target.is_dir():
            print(f"Target folder does not exist: {target}", file=sys.stderr)
            return 2
        if args.command == "status":
            return self._status(target, args.name, args.json)
        return self._apply(target, args.name, args.force, args.dry_run, args.take, args.json)

    def _check(self) -> int:
        problems = self._release.problems()
        for problem in problems:
            print(f"✗ {problem}")
        if not problems:
            print(f"✓ claude-harness {self._payload.version} is released (version, release notes, payload lock).")
        return 1 if problems else 0

    def _cut(self) -> int:
        try:
            version = self._release.cut()
        except ValueError as error:
            print(f"✗ {error}", file=sys.stderr)
            return 1
        print(f"✓ Released claude-harness {version}. Commit, then tag: git tag v{version}")
        return 0

    def _version(self) -> int:
        entry = self._release.notes.entry(self._payload.version)
        print(f"claude-harness {self._payload.version}")
        if entry:
            print()
            print(entry.as_markdown())
        return 0

    def _status(self, target: Path, name: Optional[str], as_json: bool = False) -> int:
        if as_json:
            plan = Installer(self._payload, target, name).plan()
            print(json.dumps(PlanDocument(self._payload, self._release).build(plan, False, GitCheck(target)), indent=2))
            return 0
        manifest = Manifest.load(target)
        print(f"Installed version: {manifest.version or 'none'} · kit version: {self._payload.version}")
        plan = Installer(self._payload, target, name).plan()
        Report().show(plan, applied=False)
        self._notes_since(manifest.version)
        return 0

    def _notes_since(self, installed: Optional[str]) -> None:
        if installed == self._payload.version:
            return
        entries = self._release.notes.between(installed, self._payload.version)
        if not entries:
            return
        print("\nRelease notes" + (f" since {installed}" if installed else "") + ":\n")
        for entry in entries:
            print(entry.as_markdown())

    def _apply(self, target: Path, name: Optional[str], force: bool, dry_run: bool,
               take: Optional[list] = None, as_json: bool = False) -> int:
        problems = self._release.problems()
        if problems:
            print("This kit's payload is not a released version, so it is not installed:", file=sys.stderr)
            for problem in problems:
                print(f"  ✗ {problem}", file=sys.stderr)
            return 4
        take = [t.strip("/") for t in (take or [])]
        installer = Installer(self._payload, target, name, force, take)
        plan = installer.plan()
        unknown = sorted(set(take) - {a.path for a in plan.of(Kind.FORCE)})
        if unknown:
            print("--take only applies to harness files changed in the repository; not one: "
                  + ", ".join(unknown), file=sys.stderr)
            return 2
        if as_json:
            if not dry_run:
                installer.apply(plan)
            print(json.dumps(PlanDocument(self._payload, self._release).build(plan, not dry_run, GitCheck(target)),
                             indent=2))
            return 3 if plan.of(Kind.CONFLICT) and not dry_run else 0
        if dry_run:
            Report().show(plan, applied=False)
            return 0
        installer.apply(plan)
        Report().show(plan, applied=True)
        self._notes_since(plan.from_version)
        self._next_steps(target, plan)
        return 3 if plan.of(Kind.CONFLICT) else 0

    def _next_steps(self, target: Path, plan: Plan) -> None:
        git = GitCheck(target)
        steps = []
        if plan.of(Kind.CONFLICT):
            steps.append("Review the files marked 'needs your attention': compare with the kit's version in "
                         f"{KIT_ROOT / 'payload/managed'} or re-run with --force (backups are made).")
        if not git.is_repository():
            steps.append("The harness needs git: `git init -b main` in the repository.")
        steps.append("Commit the harness on main: `git add -A && git commit -m \"chore: install claude-harness "
                     f"{plan.to_version}\"` (specs and slices refuse to start on uncommitted changes).")
        if plan.from_version is None:
            steps.append("Open Claude Code in the repository and run `/init-project` to describe the product.")
            steps.append("Then: `python3 scripts/harness/harness.py branch feature <name>` and `/new-spec feature <name>`.")
        steps.append("Guide: _docs/harness-guide.md")
        print("\nNext steps:")
        for number, step in enumerate(steps, 1):
            print(f"  {number}. {step}")
