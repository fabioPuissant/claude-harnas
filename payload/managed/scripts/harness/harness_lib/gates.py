"""Hook policies. The scripts in .claude/hooks are thin adapters around these classes.

* PromptGate  (UserPromptSubmit): one fresh chat per slice; issues human sign-off tokens.
* EditGate    (PreToolUse): app code only inside an IN_PROGRESS slice chat; the
                generated harness record is never edited by hand.
"""
from __future__ import annotations

import json
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import HarnessConfig, HumanIdentity
from .model import FeatureName, HarnessError, SliceStatus, SpecKind
from .preflight import StartPreflight
from .render import StateBlock
from .repository import SpecRepository
from .signoff_tokens import SignoffTokenStore
from .skills import SkillAdoption, SkillName
from .workflow import SliceWorkflow, SpecWorkflow


@dataclass
class GateDecision:
    allow: bool = True
    reason: str = ""
    context: str = ""

    @classmethod
    def deny(cls, reason: str) -> "GateDecision":
        return cls(False, reason)


class SlashCommand:
    PATTERN = re.compile(r"^\s*/([a-z0-9][a-z0-9:_-]*)\b(.*)$", re.S)

    def __init__(self, name: str, args: str) -> None:
        self.name = name.split(":")[-1]
        self.args = args.strip()

    @classmethod
    def parse(cls, prompt: str) -> Optional["SlashCommand"]:
        match = cls.PATTERN.match(prompt or "")
        return cls(match.group(1), match.group(2)) if match else None

    def tokens(self) -> list:
        try:
            return shlex.split(self.args)
        except ValueError:
            return self.args.split()


class TranscriptInspector:
    """Reads the chat transcript (JSONL) and lists what the human has typed so far."""

    REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
    COMMAND = re.compile(r"<command-name>\s*(/?[^<\s]+)\s*</command-name>")
    COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
    IGNORED_PREFIXES = ("<local-command-stdout>", "<local-command-caveat>", "<local-command-stderr>",
                        "Base directory for this skill:", "Caveat:")

    def __init__(self, path: Optional[str]) -> None:
        self._path = Path(path) if path else None

    def user_prompts(self) -> list:
        if not self._path or not self._path.exists():
            return []
        prompts = []
        for line in self._path.read_text(errors="replace").splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = self._prompt_text(entry)
            if text:
                prompts.append(text)
        return prompts

    def _prompt_text(self, entry: dict) -> Optional[str]:
        if entry.get("type") != "user" or entry.get("isSidechain") or entry.get("isMeta"):
            return None
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
                return None
            content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
        if not isinstance(content, str):
            return None
        command = self.COMMAND.search(content)
        if command:
            args = self.COMMAND_ARGS.search(content)
            name = command.group(1) if command.group(1).startswith("/") else "/" + command.group(1)
            return f"{name} {args.group(1).strip() if args else ''}".strip()
        text = self.REMINDER.sub("", content).strip()
        if not text or text.startswith(self.IGNORED_PREFIXES):
            return None
        return text


class PromptGate:
    SLICE_CHAT_FORBIDDEN = {"new-spec", "triage", "signoff-spec", "init-project", "new-skill", "adopt-skill",
                            "approve-spec", "spec-cleanup", "upgrade-harness"}
    NEW_SPEC_USAGE = "Usage: /new-spec <feature|bugfix> <spec-name> [short description]"

    def __init__(self, repository: SpecRepository, slices: SliceWorkflow,
                 tokens: SignoffTokenStore, preflight: StartPreflight,
                 skills: SkillAdoption, specs: SpecWorkflow,
                 identity: HumanIdentity = HumanIdentity()) -> None:
        self._repo = repository
        self._slices = slices
        self._tokens = tokens
        self._preflight = preflight
        self._skills = skills
        self._specs = specs
        self._identity = identity

    def evaluate(self, payload: dict) -> GateDecision:
        prompt = payload.get("prompt", "")
        session = payload.get("session_id", "")
        command = SlashCommand.parse(prompt)
        bound = self._repo.find_session(session)

        if command and command.name == "build-slice":
            return self._build_slice(command, session, bound, payload.get("transcript_path"))
        if bound and command and command.name in self.SLICE_CHAT_FORBIDDEN:
            spec, item = bound
            return GateDecision.deny(
                f"This chat is dedicated to slice {item.label} of '{spec.feature}'. "
                f"Run /{command.name} in a new chat."
            )
        if command and command.name == "new-spec":
            return self._new_spec(command)
        if command and command.name == "signoff-slice":
            return self._issue_slice_token(command, session, bound)
        if command and command.name == "signoff-spec":
            return self._issue_spec_token(command, session)
        if command and command.name == "adopt-skill":
            return self._issue_skill_token(command, session)
        if command and command.name == "approve-spec":
            return self._issue_approval_token(command, session)
        if command and command.name == "spec-cleanup":
            return self._spec_cleanup(command, session)
        return GateDecision()

    # ---- /build-slice -------------------------------------------------------
    def _build_slice(self, command: SlashCommand, session: str, bound, transcript: Optional[str]) -> GateDecision:
        args = command.tokens()
        if not args or not args[0].isdigit():
            return GateDecision.deny("Usage: /build-slice <slice-number> [feature-name]")
        number = int(args[0])
        try:
            spec = self._repo.resolve(args[1] if len(args) > 1 else None)
            item = spec.ledger.slice(number)
        except HarnessError as error:
            return GateDecision.deny(str(error))

        if bound:
            bound_spec, bound_item = bound
            if bound_spec.feature != spec.feature or bound_item.number != number:
                return GateDecision.deny(
                    f"This chat already belongs to slice {bound_item.label} of '{bound_spec.feature}'. "
                    f"Open a NEW chat and type /build-slice {number} there."
                )
        earlier = [p for p in TranscriptInspector(transcript).user_prompts() if not self._same_build(p, number)]
        if earlier:
            return GateDecision.deny(
                "A slice must be built in a brand-new chat that is used for nothing else. "
                f"This chat already has {len(earlier)} other message(s). Open a NEW chat and type "
                f"`/build-slice {number}` as its first message."
            )
        report = self._preflight.slice_start(spec, number)
        if not report.ok:
            return GateDecision.deny(report.message())
        self._slices.bind_session(spec, number, session)
        return GateDecision(
            context=f"Harness: this chat is now bound to slice {item.label} ('{item.title}') "
                    f"of spec '{spec.feature}'. Use it for this slice only. {report.message()}"
        )

    # ---- /new-spec --------------------------------------------------------
    def _new_spec(self, command: SlashCommand) -> GateDecision:
        args = command.tokens()
        if len(args) < 2:
            return GateDecision.deny(self.NEW_SPEC_USAGE)
        try:
            kind = SpecKind.parse(args[0])
            name = str(FeatureName(args[1]))
            if self._repo.exists(name):
                spec = self._repo.get(name)
                if spec.ledger.kind != kind:
                    return GateDecision.deny(
                        f"Spec '{name}' exists as a {spec.ledger.kind.value}, not a {kind.value}.")
                report = self._preflight.resume_spec(spec)
            else:
                report = self._preflight.new_spec(kind, name)
        except HarnessError as error:
            return GateDecision.deny(f"{error}\n{self.NEW_SPEC_USAGE}")
        if not report.ok:
            return GateDecision.deny(report.message())
        return GateDecision(context=f"Harness: {report.message()}")

    @staticmethod
    def _same_build(prompt: str, number: int) -> bool:
        cmd = SlashCommand.parse(prompt)
        if not cmd or cmd.name != "build-slice":
            return False
        args = cmd.tokens()
        return bool(args) and args[0].isdigit() and int(args[0]) == number

    # ---- sign-off tokens ----------------------------------------------------
    def _split_feature(self, args: list) -> tuple:
        if args and self._repo.exists(args[0]):
            return args[0], args[1:]
        return None, args

    def _issue_slice_token(self, command: SlashCommand, session: str, bound) -> GateDecision:
        args = command.tokens()
        if not args or not args[0].isdigit():
            return GateDecision.deny("Usage: /signoff-slice <slice-number> [feature-name] [note]")
        number = int(args[0])
        feature, rest = self._split_feature(args[1:])
        try:
            spec = self._repo.resolve(feature or (bound[0].feature if bound else None))
            item = spec.ledger.slice(number)
        except HarnessError as error:
            return GateDecision.deny(str(error))
        if item.status != SliceStatus.AWAITING_SIGNOFF:
            return GateDecision.deny(f"Slice {item.label} is {item.status.value}; only AWAITING_SIGNOFF slices can be signed off.")
        self._tokens.issue(spec.feature, number, self._identity.current(), " ".join(rest), session)
        return GateDecision(context=f"Harness: human sign-off token issued for slice {item.label} of '{spec.feature}'.")

    def _issue_approval_token(self, command: SlashCommand, session: str) -> GateDecision:
        from .model import SpecStatus
        feature, rest = self._split_feature(command.tokens())
        try:
            spec = self._repo.resolve(feature, (SpecStatus.DRAFT, SpecStatus.READY, SpecStatus.IN_PROGRESS))
        except HarnessError as error:
            return GateDecision.deny(f"{error} Usage: /approve-spec [spec-name] [note]")
        problems = self._specs.criteria_problems(spec)
        if problems:
            return GateDecision.deny("The acceptance criteria cannot be approved yet: " + "; ".join(problems) + ".")
        if spec.ledger.approval and self._specs.approvals.problem(spec) is None:
            return GateDecision.deny(f"The acceptance criteria of '{spec.feature}' are already approved as they read now.")
        self._tokens.issue(self._specs.approvals.token_key(spec.feature), None, self._identity.current(),
                           " ".join(rest), session)
        return GateDecision(context=f"Harness: human approval token issued for the acceptance criteria of '{spec.feature}'.")

    def _spec_cleanup(self, command: SlashCommand, session: str) -> GateDecision:
        from .model import SpecStatus
        feature, _ = self._split_feature(command.tokens())
        try:
            spec = self._repo.resolve(feature, (SpecStatus.IN_PROGRESS,))
            self._specs.start_cleanup(spec, session)
        except HarnessError as error:
            return GateDecision.deny(str(error))
        return GateDecision(context=f"Harness: this chat is bound to the cleanup of spec '{spec.feature}'. "
                                    "It may remove housekeeping comments from app code; the spec file stays read-only.")

    def _issue_skill_token(self, command: SlashCommand, session: str) -> GateDecision:
        args = command.tokens()
        if not args:
            return GateDecision.deny("Usage: /adopt-skill <skill-name> [note]")
        try:
            draft = self._skills.check(args[0])
        except HarnessError as error:
            return GateDecision.deny(str(error))
        self._tokens.issue(SkillName(draft.name).token_key, None, self._identity.current(),
                           " ".join(args[1:]), session)
        return GateDecision(context=f"Harness: human adoption token issued for skill draft '{draft.name}'.")

    def _issue_spec_token(self, command: SlashCommand, session: str) -> GateDecision:
        feature, rest = self._split_feature(command.tokens())
        try:
            spec = self._repo.resolve(feature)
        except HarnessError as error:
            return GateDecision.deny(str(error))
        self._tokens.issue(spec.feature, None, self._identity.current(), " ".join(rest), session)
        return GateDecision(context=f"Harness: human sign-off token issued for spec '{spec.feature}'.")


class EditGate:
    FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
    BYPASS_ENV = "HARNESS_ALLOW_UNBOUND_EDITS"
    WRITE_HINTS = (">", "sed -i", "tee ", "mv ", "cp ", "rm ", "perl ", "python", "ruby ", "node ", "truncate", "dd ")
    PROTECTED_HINTS = ("ledger.json", "harness-state", "test-runs/")

    def __init__(self, config: HarnessConfig, repository: SpecRepository) -> None:
        self._config = config
        self._repo = repository

    def evaluate(self, payload: dict) -> GateDecision:
        tool = payload.get("tool_name", "")
        data = payload.get("tool_input") or {}
        if tool == "Bash":
            return self._bash(data.get("command", ""), payload.get("session_id", ""))
        if tool not in self.FILE_TOOLS:
            return GateDecision()
        raw = data.get("file_path") or data.get("notebook_path")
        if not raw:
            return GateDecision()
        path = Path(raw)
        path = (self._config.root / path).resolve() if not path.is_absolute() else path.resolve()
        try:
            relative = path.relative_to(self._config.root).as_posix()
        except ValueError:
            return GateDecision()  # outside the project

        if self._is_protected(relative):
            return GateDecision.deny(
                f"{relative} is part of the harness record and is written only by "
                "`python3 scripts/harness/harness.py`."
            )
        if relative.startswith("_spec/"):
            scoped = self._spec_scope(relative, payload.get("session_id", ""))
            if scoped is not None:
                return scoped
        if relative.startswith("_spec/") and relative.endswith("/spec.md"):
            return self._spec_md(path, tool, data)
        if self._config.is_harness_path(relative):
            return GateDecision()
        return self._source(relative, payload.get("session_id", ""))

    # ---- rules --------------------------------------------------------------
    def _is_protected(self, relative: str) -> bool:
        parts = relative.split("/")
        if relative.startswith(".claude/harness-state/"):
            return True
        return parts[0] == "_spec" and (parts[-1] == "ledger.json" or "test-runs" in parts[:-1])

    def _spec_scope(self, relative: str, session: str) -> Optional[GateDecision]:
        """In slice and cleanup chats the spec is read-only, except the chat's own working files."""
        bound = self._repo.find_session(session)
        if bound:
            spec, item = bound
            own = f"_spec/{spec.feature}/slices/{item.label}-"
            if relative.startswith(own):
                return GateDecision()
            return GateDecision.deny(
                f"A slice chat never changes the spec. Slice {item.label} may only write its own files "
                f"({own}*.md); progress is recorded in spec.md by `python3 scripts/harness/harness.py` only. "
                "To change the spec or its acceptance criteria, do it outside slice chats (then /approve-spec).")
        cleanup = self._repo.find_cleanup_session(session)
        if cleanup:
            own = f"_spec/{cleanup.feature}/cleanup"
            if relative.startswith(own):
                return GateDecision()
            return GateDecision.deny(
                f"The cleanup chat never changes the spec. It may only write its report ({own}.md); "
                "progress is recorded by `python3 scripts/harness/harness.py` only.")
        return None

    def _bash(self, command: str, session: str = "") -> GateDecision:
        touches = any(h in command for h in self.PROTECTED_HINTS)
        writes = any(h in command for h in self.WRITE_HINTS)
        if touches and writes and "scripts/harness/harness.py" not in command:
            return GateDecision.deny(
                "This command looks like it writes the harness record (ledger.json / test-runs / "
                "harness-state). Use `python3 scripts/harness/harness.py` instead."
            )
        bound = self._repo.find_session(session) or self._repo.find_cleanup_session(session)
        if bound and writes and "spec.md" in command and "scripts/harness/harness.py" not in command:
            return GateDecision.deny("Slice and cleanup chats never change spec.md; the harness CLI records progress.")
        return GateDecision()

    def _spec_md(self, path: Path, tool: str, data: dict) -> GateDecision:
        if not path.exists():
            return GateDecision()
        current = path.read_text()
        after = self._apply(current, tool, data)
        if after is None:
            return GateDecision()
        if StateBlock.extract(after) != StateBlock.extract(current):
            return GateDecision.deny(
                "The HARNESS:STATE block of spec.md (ledger, test runs, sign-offs, completion) is "
                "generated by scripts/harness. Edit the narrative sections only."
            )
        return GateDecision()

    @staticmethod
    def _apply(text: str, tool: str, data: dict) -> Optional[str]:
        if tool == "Write":
            return data.get("content", "")
        edits = data.get("edits") if tool == "MultiEdit" else [data]
        for edit in edits or []:
            old, new = edit.get("old_string", ""), edit.get("new_string", "")
            if old not in text:
                return None  # the edit tool will fail on its own
            text = text.replace(old, new) if edit.get("replace_all") else text.replace(old, new, 1)
        return text

    def _source(self, relative: str, session: str) -> GateDecision:
        if os.environ.get(self.BYPASS_ENV) == "1":
            return GateDecision()
        bound = self._repo.find_session(session)
        if bound and bound[1].status == SliceStatus.IN_PROGRESS:
            return GateDecision()
        cleanup = self._repo.find_cleanup_session(session)
        if cleanup and cleanup.ledger.cleanup and not cleanup.ledger.cleanup.done:
            return GateDecision()  # removing housekeeping comments at the end of the spec
        if bound:
            spec, item = bound
            return GateDecision.deny(
                f"Slice {item.label} of '{spec.feature}' is {item.status.value}. App code can only change "
                f"while the slice is IN_PROGRESS (`harness.py reopen-slice {item.number} --reason ...`)."
            )
        return GateDecision.deny(
            f"'{relative}' is app code. App code is changed only inside a slice chat: open a NEW chat "
            "and run /build-slice <n>. (Use /triage to turn this request into a spec or slice.)"
        )
