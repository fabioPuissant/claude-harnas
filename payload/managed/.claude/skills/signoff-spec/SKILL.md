---
name: signoff-spec
description: HUMAN ONLY. Closes a spec — checks every slice is done and signed off, runs the full test suite one last time, records the human's spec sign-off and marks it COMPLETE. Usage /signoff-spec [feature-name] [note]
argument-hint: [feature-name] [note]
disable-model-invocation: true
---

# /signoff-spec $ARGUMENTS

The human has just typed this command; the prompt hook issued a one-time spec sign-off
token (or refused — then relay the refusal and stop).

Prerequisite: `/spec-cleanup` was recorded for the current code. Signing off **closes** the spec:
`_spec/<feature>/` is reduced to `spec.md` with its complete record; slice files, reports, test
logs and the ledger are removed (git history keeps them).

1. Parse the arguments: optional feature name (only if it is an existing folder under
   `_spec/`), the rest is the note.
2. Show `python3 scripts/harness/harness.py status [--feature <f>]` so the human sees what is being closed.
3. Run `python3 scripts/harness/harness.py signoff-spec [--feature <f>] --note "<note>"`.
   It runs the **full** suite (`spec-final`); it may take a while.
4. If refused (open slices, red suite, missing token), relay the reason and the fix. Do not
   attempt to fix code here — code changes need a slice.
5. On success, show the *Completion* section of `_spec/<feature>/spec.md`.
6. **Commit** the final record: ask with `AskUserQuestion` "Commit the completed spec on
   `<branch>`?" (Commit / Not yet); on **Commit**:
   `git add -A && git commit -m "spec(<f>): COMPLETE — signed off and closed"` (includes the removed files). Then tell the human the
   branch is ready to merge into `main` (they merge; you do not push or merge).

Never invoke this on your own initiative.
