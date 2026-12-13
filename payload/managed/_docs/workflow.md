# Workflow — spec-driven, sliced, red → green

## Vocabulary

| Term | Meaning |
|---|---|
| **Feature** | One user-facing capability. Exactly one spec per feature. |
| **Bugfix** | One defect, fixed with a reproducing regression test. Exactly one spec per bugfix. |
| **Kind** | `feature` or `bugfix` — fixed at `init-spec`, decides the branch. |
| **Spec branch** | `feature/<spec-name>` or `bugfix/<spec-name>`. The spec and all its slices live there. |
| **Spec** | `_spec/<feature>/spec.md` — problem, scope, acceptance criteria, OO domain model, slices, and the generated Harness record. |
| **Slice** | A thin, vertical, demonstrable increment of a spec, numbered `01, 02, …`, built in order. |
| **Ledger** | `_spec/<feature>/ledger.json` — machine record of states, test runs and sign-offs; rendered into `spec.md`. |
| **Full suite** | The app's whole test command (`.claude/harness.json` → `test_command`, or auto-detected). Never a subset. |

## 0. Project context — `/init-project`

`_docs/project.md` is the shared answer to "what is this product?" (purpose, users, goals,
non-goals, principles, constraints, glossary). `CLAUDE.md` imports it, so every chat of every
contributor starts from it. It holds no features. A session in a repo without it (or with an
unfinished draft) is told to run `/init-project`; `/new-spec` refuses to plan without it.
Changes go through `/init-project` and, with several contributors, a reviewed pull request.

## 1. Evaluate a request — `/triage <request>`

The `request-analyst` subagent classifies the request:

- **new feature** → `feature` spec: `harness.py branch feature <name>`, then `/new-spec feature <name>`
- **bug** → `bugfix` spec: `harness.py branch bugfix <name>`, then `/new-spec bugfix <name>`
- **change to a spec that is not COMPLETE** → add a slice to that spec (`spec-planner`)
- **change to a COMPLETE feature / bug in it** → a new spec (e.g. `user-login-sso`) — completed specs are never reopened
- **question / docs only** → answered directly, no code

No app code is written during triage.

## Pre-start gates — before ANY spec or slice starts

Nothing starts unless all three hold. There is no override flag and Claude never works around
a blocked start, whatever it is told.

| Gate | Rule | Checked for |
|---|---|---|
| **Branch** | Checkout is on the spec's branch `<kind>/<spec-name>` | new spec, continuing a spec, `add-slice`, every slice start / resume |
| **Clean** | `git status` shows nothing: no staged, unstaged or untracked (non-ignored) change | new spec, new branch, starting a PLANNED slice |
| **Green record** | The most recent full-suite run recorded in **any** spec's ledger (the last spec or slice that ran) is GREEN **and** its fingerprint equals the current code | new spec, new branch, starting a PLANNED slice |

- Enforced twice: by the `UserPromptSubmit` hook when the human types `/new-spec` or
  `/build-slice` (the prompt is blocked before Claude sees it), and by the CLI
  (`init-spec`, `add-slice`, `start-slice`, `branch`).
- Resuming an IN_PROGRESS slice only checks the branch (work in progress is expected).
- The one tolerated uncommitted change at `start-slice` is the spec's own `ledger.json` /
  `spec.md`, which the hook has just written to bind the chat (after checking a fully clean tree).
- The first spec of a project has no recorded run yet; the green-record gate passes then.
- If the green record is for different code (e.g. after merging `main`), prove the current code
  with `harness.py test --feature <spec> --phase adhoc`, commit, retry.
- Check without changing anything: `harness.py preflight spec <kind> <name>` /
  `harness.py preflight slice <n>`.

### Git rhythm

```
main (clean, green) ──harness.py branch <kind> <name>──▶ <kind>/<name>
   /new-spec … approve → commit
   /build-slice 1 … /signoff-slice 1 → commit
   /build-slice 2 … /signoff-slice 2 → commit
   /spec-cleanup → commit
   /signoff-spec → spec closed → commit ──human merges──▶ main
```

## 2. Write and slice a spec — `/new-spec <feature|bugfix> <spec-name>`

0. Human: `harness.py branch <kind> <name>` (refuses unless clean + green; creates and switches).
1. The human types `/new-spec <kind> <name>`; the hook runs the pre-start gates.
2. **Grilling interview**: rounds of numbered questions with recommended answers, worked down a
   design tree until nothing is open; facts are looked up by subagents, decisions are the human's.
   Bugfix specs settle reproduction, expected vs actual, root cause and the regression test.
3. `harness.py init-spec <name> --kind <kind>` creates the folder (status **DRAFT**).
4. The `spec-planner` subagent writes sections 1–7 and creates slices with `harness.py add-slice`.
5. A fresh `security-reviewer` subagent reviews the plan (`security-review.md`): what could go
   wrong, ranked, each with a proposed acceptance criterion, design change or decision.
6. The human reviews the slices, **every acceptance criterion** and every security finding
   (new criterion, decision, or risk accepted with a reason), then types `/approve-spec`
   → **READY** (recorded with a digest of the criteria).
7. The spec is committed — slice 01 cannot start on a dirty tree.

### How specs are sliced

- Slice 01 of a **bugfix** spec starts with the failing regression test that reproduces the bug.
- Slice 01 of the first spec **bootstraps** the project: package/app skeleton, test target, one trivial passing test, and the `test_command`.
- Each slice is **vertical** (touches every layer it needs), **demonstrable** (a human can see it work) and **small** (≈ ½–1 day; 3–8 tests).
- Each acceptance criterion is delivered by exactly one slice. Slices depend only on earlier slices.
- Prefer: walking skeleton → core domain behaviour → edge cases/errors → UI polish → performance.

## 3. Build a slice — `/build-slice <n> [feature]` in a NEW chat

```
gate: fresh chat + pre-start gates ─▶ start-slice ─▶ baseline full suite GREEN
   ─▶ design (slice-architect) [─▶ security review (security-reviewer)] ─▶ RED (test-author) ─▶ record-red
   ─▶ GREEN (implementer) ─▶ refactor (implementer) ─▶ evaluate (slice-evaluator)
   ─▶ final full suite GREEN ─▶ submit ─▶ AWAITING_SIGNOFF ─▶ human /signoff-slice
```

- **Fresh chat**: `/build-slice` must be the first thing typed in a new chat; the chat is then bound to that slice (recorded in the ledger). Other workflow commands are refused in that chat. Resuming an unfinished slice is done in another new chat with the same `/build-slice <n>`.
- **Order**: slice *n* starts only when slices *1…n-1* are DONE.
- **Baseline**: the full suite must be green before anything changes. If it is red, stop and tell the human.
- **Security review**: when the design deletes or moves user data, uses elevated privileges, reaches further, handles personal data or secrets, or adds a dependency, a fresh `security-reviewer` reviews the design before any test is written (`slices/<NN>-<slug>.security.md`). Findings go back to the design; one that needs a new acceptance criterion stops the slice until the human changes and re-approves the spec. Otherwise the Design section says why no review was needed.
- **RED**: the new tests are run with the full suite and must fail, for the right reason. `record-red` snapshots the test files.
- **GREEN**: minimum code to pass the whole suite. RED tests are not weakened; any change to them shows up in `test-changes` and must be justified by the evaluator.
- **Evaluate**: an independent `slice-evaluator` subagent checks acceptance criteria, test quality, OO principles and the docs. Verdict PASS/FAIL is recorded.
- **Submit**: allowed only with RED recorded, evaluation PASS, and the latest full-suite run GREEN **for the current code** (source fingerprint match).

## 4. Human sign-off — `/signoff-slice <n> [note]`

Only a human can type it (the skill cannot be invoked by Claude, and the prompt hook issues a one-time token). The harness checks the code is still exactly the code that was tested green, then records **who / when / note** in `spec.md` → slice **DONE**. Then the slice is **committed** (the skill asks) — the next slice is blocked until it is.

If the human wants changes instead: say so in the slice chat; Claude runs `harness.py reopen-slice <n> --reason "..."`, fixes, re-evaluates, resubmits.

## 5. Clean up — `/spec-cleanup`

After the last slice is signed off, in a new chat. The chat is bound to the cleanup: it may
remove comments from app code, nothing else. The `comment-cleaner` subagent removes every
housekeeping comment the branch added (acceptance-criteria ids, slice/spec references, narrated
decisions and rationale, restated code). The full suite runs green (`cleanup` phase) and the
cleanup is recorded with its report.

## 6. Complete and close the spec — `/signoff-spec [note]`

Human only, ideally in a new chat. The harness checks the acceptance criteria were approved,
every slice is DONE and signed off and the cleanup is recorded for the current code, runs the
**full suite one last time** (`spec-final`), and only if green records the spec sign-off →
**COMPLETE**.

Then the spec is **closed**: `_spec/<spec-name>/` keeps only `spec.md`, with its full record
(approval, slices, test runs, cleanup, sign-offs) as-is; slice files, reports, test logs and
`ledger.json` are removed (git history keeps them). The harness still reads the closed record:
the name stays taken and the final green run counts as the last test record.
Commit; the human then merges `<kind>/<spec-name>` into `main`.

## The spec folder

| While open | After close |
|---|---|
| `spec.md` — description + Harness record | `spec.md` — unchanged description + final record |
| `ledger.json`, `slices/`, `test-runs/`, `cleanup.md` — housekeeping | removed |

## Acceptance criteria = definition of done

The *Acceptance criteria* section says only how the product behaves when the spec is done
(observable, testable). What the harness enforces anyway (tests, evaluation, sign-offs) is not
repeated there. The human approves **every** criterion with `/approve-spec` before slice 01;
the approval stores a digest of their wording, and any change blocks new slices until the human
approves again.

## Slice chats never change the spec

A chat bound to a slice may write only its own slice files (`slices/<NN>-*`). `spec.md` — its
narrative, its criteria and its Harness record — changes only through the harness CLI there.
Changing the spec is done outside slice chats (then `/approve-spec` again if criteria changed).

## State machines

```
Spec:   DRAFT ──/approve-spec──▶ READY ──start-slice──▶ IN_PROGRESS ──/spec-cleanup, /signoff-spec──▶ COMPLETE (closed)
Slice:  PLANNED ──start──▶ IN_PROGRESS ──submit──▶ AWAITING_SIGNOFF ──signoff──▶ DONE
                                 ▲                         │
                                 └──────reopen─────────────┘
```

## Enforcement summary

| Rule | Enforced by |
|---|---|
| Slice only in a fresh, dedicated chat | `UserPromptSubmit` hook (`PromptGate`) |
| Spec / slice only on `<kind>/<spec-name>` | `StartPreflight` via `PromptGate` + `init-spec` / `add-slice` / `start-slice` |
| Everything committed before a spec / slice starts | `StartPreflight` (git status) |
| Last recorded full-suite run GREEN for current code before a start | `StartPreflight` + `LastTestRecord` |
| App code only changes inside an IN_PROGRESS slice chat (or the cleanup chat) | `PreToolUse` hook (`EditGate`) |
| Slice chats never change the spec | `EditGate._spec_scope` |
| Acceptance criteria approved by the human, unchanged since | `/approve-spec` token + `ApprovalCheck` at start-slice |
| AI housekeeping comments removed before close | `/spec-cleanup` + `SpecWorkflow.record_cleanup` + `CompletionCheck` |
| Closed spec = only `spec.md` | `SpecArchiver` at `/signoff-spec` |
| Ledger / Harness record never hand-edited | `PreToolUse` hook (`EditGate`) |
| Red before green, full suite green at the end | `SliceWorkflow.record_red / submit` |
| Human sign-off | user-only skills + one-time token (`SignoffTokenStore`) |
| Spec completeness | `CompletionCheck` + `SpecWorkflow.signoff` |
