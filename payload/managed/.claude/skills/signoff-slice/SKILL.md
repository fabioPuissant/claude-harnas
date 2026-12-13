---
name: signoff-slice
description: HUMAN ONLY. Records the human's sign-off of a slice that is AWAITING_SIGNOFF. Usage /signoff-slice <slice-number> [feature-name] [note]
argument-hint: <slice-number> [feature-name] [note]
disable-model-invocation: true
---

# /signoff-slice $ARGUMENTS

The human has just typed this command; the prompt hook issued a one-time sign-off token
(or refused the command — if so, relay the refusal and stop).

1. Parse the arguments: slice number, optional feature name (only if it is an existing spec
   folder under `_spec/`), the rest is the note.
2. Run exactly:
   `python3 scripts/harness/harness.py signoff-slice <n> [--feature <f>] --note "<note>"`
3. If the harness refuses (e.g. code changed since the green run), relay the reason and what
   to do — do not work around it.
4. On success: show `python3 scripts/harness/harness.py status --feature <f>`.
5. **Commit** — the next slice (and the spec sign-off) is blocked while anything is uncommitted.
   Show `git status --short` and ask with `AskUserQuestion`: "Commit slice <NN> on
   `<branch>`?" (Commit / Not yet). On **Commit**:
   `git add -A && git commit -m "slice(<f>/<NN>): <slice title> — signed off"`.
6. Tell the human the next step printed by the harness (a NEW chat with `/build-slice <next>`,
   or `/signoff-spec`).

Never invoke this on your own initiative, never fill in a note the human did not give.
