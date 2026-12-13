"""Merging kit fragments into files a project may already own. Never destroys project content."""
from __future__ import annotations

import json
from typing import Optional


class MarkedBlock:
    """A block delimited by begin/end marker lines, replaced in place or appended."""

    def __init__(self, begin: str, end: str) -> None:
        self.begin = begin
        self.end = end

    def merge(self, existing: Optional[str], body: str, header: str = "") -> str:
        block = f"{self.begin}\n{body.strip()}\n{self.end}\n"
        if existing is None or not existing.strip():
            return (header + block) if header else block
        start = existing.find(self.begin)
        if start >= 0:
            stop = existing.find(self.end, start)
            if stop >= 0:
                stop += len(self.end)
                if existing[stop:stop + 1] == "\n":
                    stop += 1
                return existing[:start] + block + existing[stop:]
        return existing.rstrip("\n") + "\n\n" + block

    def contains(self, text: Optional[str]) -> bool:
        return bool(text) and self.begin in text


class MarkdownBlocks:
    CLAUDE = MarkedBlock(
        "<!-- CLAUDE-HARNESS:BEGIN — managed by the claude-harness kit; put your own rules outside this block -->",
        "<!-- CLAUDE-HARNESS:END -->")
    README = MarkedBlock(
        "<!-- CLAUDE-HARNESS:README:BEGIN — managed by the claude-harness kit -->",
        "<!-- CLAUDE-HARNESS:README:END -->")


class GitignoreMerger:
    BLOCK = MarkedBlock("# >>> claude-harness (managed) >>>", "# <<< claude-harness (managed) <<<")

    def merge(self, existing: Optional[str], lines: str) -> str:
        return self.BLOCK.merge(existing, lines)


class SettingsMerger:
    """Merges the harness hooks and permissions into ``.claude/settings.json``.

    The project's own keys, permissions and hooks stay. Harness hooks are recognised by their
    command (it runs ``.claude/hooks/hook_runner.py``) and replaced by the current version.
    """

    HARNESS_MARK = ".claude/hooks/hook_runner.py"

    def merge(self, existing: Optional[str], fragment: str) -> str:
        current = json.loads(existing) if existing and existing.strip() else {}
        if not isinstance(current, dict):
            raise ValueError(".claude/settings.json is not a JSON object")
        wanted = json.loads(fragment)

        allow = current.setdefault("permissions", {}).setdefault("allow", [])
        for rule in wanted.get("permissions", {}).get("allow", []):
            if rule not in allow:
                allow.append(rule)

        hooks = current.setdefault("hooks", {})
        for event, groups in wanted.get("hooks", {}).items():
            kept = [g for g in hooks.get(event, []) if not self._is_harness(g)]
            hooks[event] = kept + groups
        return json.dumps(current, indent=2) + "\n"

    def _is_harness(self, group: dict) -> bool:
        return any(self.HARNESS_MARK in (h.get("command") or "") for h in group.get("hooks", []))
