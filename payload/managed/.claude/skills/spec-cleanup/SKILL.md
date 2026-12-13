---
name: spec-cleanup
description: Finish of a spec, after its last slice is signed off and before /signoff-spec — removes the housekeeping comments an AI left in the code this spec added (acceptance-criteria ids, slice/spec references, narrated decisions such as "AC_15 - user must authenticate - using library xyz because of abc"), proves the full suite is still green and records it. Usage /spec-cleanup [spec-name]
argument-hint: [spec-name]
---

# /spec-cleanup $ARGUMENTS

`H` means `python3 scripts/harness/harness.py`; add `--feature <f>` when a spec name was given.

## 0. Gate

The prompt hook checked that every slice is DONE and signed off, the checkout is on the spec
branch, everything is committed and the last test record is green — and bound this chat to the
cleanup. If it refused, relay the message and stop.

This chat may change **comments in app code** and write `_spec/<f>/cleanup.md`. It never changes
the spec file, tests' behaviour or production behaviour.

Run `H start-cleanup` and keep its JSON (base branch, spec folder, test command).

## 1. Find the comments this spec added

`git diff --unified=0 $(git merge-base <base_branch> HEAD)...HEAD -- . ':(exclude)_spec' ':(exclude)_docs' ':(exclude).claude' ':(exclude)scripts/harness'`

Only lines **added on this branch** are in scope; older code is not touched.

## 2. Remove them (subagent `comment-cleaner`)

Delegate with the diff command and these rules. It removes every added comment that is
housekeeping, and keeps only:
- license / copyright headers,
- API documentation comments that describe a public contract (what, inputs, outputs, errors),
- tool directives (`noqa`, `type: ignore`, `swiftlint:disable`, `eslint-disable`, `#pragma`,
  `// MARK:` section markers).

Housekeeping, always removed: references to acceptance criteria (`AC-15`, `AC_15`), slices,
specs, tickets or the harness; RED/GREEN/refactor notes; narrated decisions and rationale
("using library xyz because of …" — rationale belongs in an ADR or the spec); comments that
restate the code; commented-out code; TODOs without an owner. If a removed rationale matters,
it is listed in the report for an ADR — never kept in code.

## 3. Prove nothing else changed

1. `git diff` of this chat must only remove or shorten comment lines. Anything else → revert it.
2. `H test --phase cleanup` — must be GREEN. If red, revert the offending change and re-run.

## 4. Record

1. Write `_spec/<f>/cleanup.md`: files touched, number of comments removed per file, any
   rationale worth an ADR (with the original text), anything deliberately kept and why.
2. `H record-cleanup --report cleanup.md`.
3. Show `git status --short`; ask with `AskUserQuestion`: "Commit the cleanup?" (Commit / Not yet).
   On **Commit**: `git add -A && git commit -m "chore(<f>): remove housekeeping comments"`.
4. Tell the human: review the diff if they like, then type **`/signoff-spec`** to close the spec.

## Hard rules

- Never touch `_spec/<f>/spec.md`, tests' assertions or production logic.
- Never add comments.
