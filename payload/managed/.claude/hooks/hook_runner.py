#!/usr/bin/env python3
"""Adapter between Claude Code hooks and the harness gates.

Usage (from .claude/settings.json):
    python3 .claude/hooks/hook_runner.py prompt   # UserPromptSubmit
    python3 .claude/hooks/hook_runner.py edit     # PreToolUse
    python3 .claude/hooks/hook_runner.py session  # SessionStart

Fails open (allows) on unexpected internal errors and reports them on stderr,
so a harness bug never locks the human out of their own project.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT / "scripts" / "harness"))


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    payload = json.load(sys.stdin)
    try:
        from harness_lib import Harness
        harness = Harness(ROOT)
        if mode == "prompt":
            decision = harness.prompt_gate().evaluate(payload)
            if not decision.allow:
                print(json.dumps({"decision": "block", "reason": decision.reason}))
            elif decision.context:
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit", "additionalContext": decision.context}}))
        elif mode == "session":
            text = harness.session_briefing().context_text()
            if text:
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "SessionStart", "additionalContext": text}}))
        elif mode == "edit":
            decision = harness.edit_gate().evaluate(payload)
            if not decision.allow:
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse", "permissionDecision": "deny",
                    "permissionDecisionReason": "HARNESS: " + decision.reason}}))
    except Exception as error:  # fail open, but loudly
        print(f"harness hook error ({mode}): {error!r}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
