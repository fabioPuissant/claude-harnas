---
name: spec-status
description: Show the state of all specs (or one) — slices, test runs, sign-offs, what is missing for completion, and the next action. Read-only. Usage /spec-status [feature-name]
argument-hint: [feature-name]
---

# /spec-status $ARGUMENTS

Read-only. Do not change anything.

1. Run `python3 scripts/harness/harness.py status` (add `--feature <f>` if one was given).
2. Summarise per spec: status, each slice's state, last full-suite result, sign-offs, and
   what is still missing for completion.
3. End with the single next action for the human, e.g.
   - “Open a NEW chat and type `/build-slice 3`”
   - “Slice 02 awaits your review: `/signoff-slice 2`”
   - “Acceptance criteria not approved (or changed): review them, then `/approve-spec <f>`”
   - “All slices done: `/spec-cleanup`, then `/signoff-spec`”
   - “Spec is DRAFT: continue it with `/new-spec <kind> <f>` on branch `<kind>/<f>`”
   - “Uncommitted changes block the next start: commit them first”
4. Also show `git branch --show-current` and `git status --short`, and for the next action run
   `python3 scripts/harness/harness.py preflight slice <n>` (or `preflight spec <kind> <name>`) so
   the human sees up front whether branch, clean tree and green record allow it.
