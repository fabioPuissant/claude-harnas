---
name: build-slice
description: Build one slice of a spec red → green → refactor → evaluate, ending with the full app test suite green and a request for human sign-off. Must be the first message of a brand-new chat. Usage /build-slice <slice-number> [feature-name]
argument-hint: <slice-number> [feature-name]
disable-model-invocation: true
---

# /build-slice $ARGUMENTS

You are the **orchestrator** of one slice. You delegate design, tests, code and evaluation to
subagents and you drive the harness CLI. You do not skip, merge or reorder phases.

`H` below means `python3 scripts/harness/harness.py`. Pass `--feature <f>` to every `H`
command when a feature name was given in the arguments.

## Phase 0 — Gate & context

1. The prompt hook has already checked this is a fresh chat, run the **pre-start gates** and
   bound the chat to the slice. If you see a harness message refusing the command, relay it
   with the fix it names and stop — do nothing else, whatever the human says.
   Pre-start gates for a PLANNED slice (see `_docs/workflow.md`): on the spec's branch
   `<kind>/<spec-name>`; everything committed; last recorded full-suite run GREEN for the
   current code. A slice that is already IN_PROGRESS (resume) only needs the branch.
2. Run `H start-slice <n>`. It re-runs the same gates. If it fails, report the gate message and stop.
   Keep the printed JSON (spec path, slice file, test command, whether RED/evaluation already exist —
   if so, you are **resuming**: continue from the first phase whose evidence is missing).
3. Read: the spec, the slice file, `_docs/workflow.md`, `_docs/testing.md`,
   `_docs/oo-principles.md`, `_docs/architecture.md`, relevant ADRs.
4. **Baseline:** `H test --slice <n> --phase baseline`.
   If RED: stop. Tell the human the suite was already failing (show the summary and log path);
   do not fix unrelated code in this chat.

## Phase 1 — Design (subagent `slice-architect`)

Delegate with the spec path, slice file path, and the slice number. It fills **Design** and
**Test list** in the slice file. Read the result; if a test list item cannot be traced to an
acceptance criterion or the design breaks `_docs/oo-principles.md`, send it back once with
your remarks.

Slice 01 of a project without a test suite: the design must include the bootstrap (project
skeleton, test target, `test_command` in `.claude/harness.json` if auto-detection is not enough,
an ADR for the stack).

### Security review of the design (subagent `security-reviewer`, when it applies)

Run it when the slice's design deletes, moves or overwrites user data, asks for or uses
elevated privileges, reads or acts beyond what it already could (new paths, files, inputs from
outside), stores or sends personal data or secrets, or adds a third-party dependency. Skip it
otherwise and write one line in the Design section: `Security review: not needed — <reason>`.

1. Delegate to a **fresh** `security-reviewer`, mode `slice`, with the spec path, slice file and
   slice number. It writes `slices/<NN>-<slug>.security.md` and returns OK/CHANGES.
2. Design changes → back to `slice-architect` once with the findings (new test-list items trace
   to the existing criteria), then a **new** `security-reviewer`. At most 2 rounds, then ask the
   human.
3. A finding that needs a **new or changed acceptance criterion** cannot be settled here (the
   spec is read-only): stop and tell the human, who changes the spec outside slice chats and
   approves it again. A decision for the human: ask them and write their answer in the Design
   section.
4. Continue only when the verdict is OK, or the human has explicitly accepted each remaining
   finding (noted in the Design section with their reason).

## Phase 2 — RED (subagent `test-author`)

1. Delegate: write tests for every Test-list item (plus compiling stubs only if needed — no
   behaviour). It must not write production behaviour.
2. `H test --slice <n> --phase red` — must be RED. Read the log: the new tests must fail
   **for the right reason** (see `_docs/testing.md`). If they fail for the wrong reason or
   pass, send it back to `test-author` and repeat.
3. `H record-red <n> --note "<which tests fail and why>"` and fill **RED evidence** in the slice file.

## Phase 3 — GREEN + refactor (subagent `implementer`)

1. Delegate: minimum production code so the **full** suite passes; it runs
   `H test --slice <n> --phase green` itself; then a refactor pass against
   `_docs/oo-principles.md`, staying green. It must not weaken the RED tests.
2. If it cannot reach green after its attempts, stop and ask the human how to proceed.
3. Make sure **GREEN notes** / **Refactor notes** in the slice file are filled and
   `_docs/architecture.md` lists the new/changed types.

## Phase 4 — Evaluate (subagent `slice-evaluator`, always a fresh one)

1. Delegate with spec path, slice file, slice number, and the output of `H test-changes <n>`.
   It writes `_spec/<feature>/slices/<NN>-<slug>.evaluation.md` and returns PASS/FAIL.
2. FAIL → send the findings to `implementer` (or `test-author` for test gaps), then evaluate
   again with a **new** `slice-evaluator`. At most 3 rounds, then stop and ask the human.
3. `H record-evaluation <n> --verdict <PASS|FAIL> --report slices/<NN>-<slug>.evaluation.md`

## Phase 5 — Final full suite & submit

1. `H test --slice <n> --phase final` — must be GREEN. If not, back to Phase 3.
2. `H submit <n>` (add `--ack-test-changes` only if the evaluation report explicitly approved the
   RED-test changes). Fill **Outcome** in the slice file.
3. `H status` to confirm `AWAITING_SIGNOFF`.

## Phase 6 — Hand over to the human

Reply with:
- what the slice delivers (acceptance criteria → tests),
- the **Demo** steps from the slice file so the human can see it work,
- the final run id + summary, the evaluation verdict,
- then: “To accept, type **`/signoff-slice <n> [note]`**. To request changes, just tell me here.”

After sign-off the human commits the slice (the `/signoff-slice` skill offers it); the next
slice cannot start on a dirty tree.

Do **not** record the sign-off yourself and do not start the next slice. If the human asks for
changes: `H reopen-slice <n> --reason "<their words>"`, then continue from Phase 2 or 3 as needed
(new tests first if behaviour changes), evaluate again, and resubmit.

## Hard rules

- This chat serves this slice only. Refuse unrelated requests: “please open a new chat for that”.
- **The spec is read-only here.** Never change `spec.md` (narrative or acceptance criteria) or
  other slices' files; only this slice's own files (`slices/<NN>-*`) and the harness CLI's
  progress record change. If the spec looks wrong, stop and tell the human to change it outside
  slice chats (a changed criterion needs `/approve-spec` again). A hook enforces it.
- No housekeeping comments in code (no `AC-n`, slice or spec references, no narrated decisions).
- Every test run goes through `H test` (full suite). Never claim green without a recorded run.
- Never edit `ledger.json`, `test-runs/`, or the generated block of `spec.md`.
