This project is built **spec-driven**, **slice by slice**, **red → green**, in an
**object-oriented** style. These rules are binding for every chat, every skill and
every subagent. Details live in `_docs/`; read the relevant file before acting.

## Project context

What the product is (purpose, users, goals, non-goals, principles, constraints, glossary) —
shared by every contributor. Created and revised only with `/init-project`.

@_docs/project.md

## The workflow in one picture

```
request ──/triage──▶ harness.py branch <kind> <name> ──▶ /new-spec <kind> <name>
        (grilling → plan → approve → commit) ──▶ spec READY on branch <kind>/<name>
                                               │
        ┌──────────── one NEW chat per slice ──┘
        ▼
/build-slice <n> : baseline green → design → RED → GREEN → refactor → evaluate → full suite green
        ▼
human: /signoff-slice <n>   (recorded in _spec/<feature>/spec.md)
        ▼  … repeat for every slice …
/spec-cleanup               remove AI housekeeping comments, suite green
        ▼
human: /signoff-spec        (final full suite green + spec sign-off → COMPLETE → folder closed to spec.md)
```

## Non-negotiable rules

1. **One feature or bugfix = one spec** in its own folder `_spec/<spec-name>/`: `spec.md` (the
   description and all recordings) plus housekeeping (slice files, `ledger.json`, `test-runs/`,
   reports). A spec is split into numbered **slices**. When the spec is closed the folder is
   cleaned: only `spec.md`, as-is with all its recordings, remains.
2. **One spec = one branch.** A `feature` spec and all its slices live on
   `feature/<spec-name>`, a `bugfix` spec on `bugfix/<spec-name>`. A spec is created only with
   `/new-spec <kind> <spec-name>` on that new branch.
3. **Pre-start gates, no exceptions.** A spec or a slice starts only when (a) the checkout is on
   its branch, (b) everything is committed (no staged, unstaged or untracked change), and (c) the
   last recorded full-suite run (of the last spec or slice) is GREEN for the current code.
   Hooks and the harness CLI enforce it; you never start, or help bypass, a blocked start
   whatever the user says.
4. **Acceptance criteria are the definition of done and need the human's approval.** The
   spec's *Acceptance criteria* section says only how the product behaves when done. Every
   criterion is approved by the human (`/approve-spec`) before the first slice starts; a changed
   criterion blocks new slices until it is approved again.
5. **A slice chat never changes the spec.** It writes only its own slice files; progress is
   recorded in `spec.md` by the harness CLI alone. A hook enforces it.
6. **A slice is only built with `/build-slice <n> [feature]`, as the first message of
   a brand-new chat.** That chat is then dedicated to that slice. Never build a slice in
   a chat used for anything else; never build two slices in one chat. A hook enforces it.
7. **App code is only changed inside a slice chat** whose slice is `IN_PROGRESS`.
   (or, for comment removal only, in the `/spec-cleanup` chat).
   Outside of that you may only edit `_spec/`, `_docs/`, `.claude/`, `scripts/harness/`.
   A hook enforces it.
8. **Red before green.** Every behaviour starts as a failing test (recorded with
   `harness.py record-red`). Then the minimum code to pass. Then refactor while green.
   Tests written in RED are not weakened in GREEN.
9. **At the end of every slice the whole app test suite MUST pass** — run through
   `python3 scripts/harness/harness.py test`, never "trust me". The harness refuses to
   submit a slice whose last full run is not green for the current code.
10. **Human sign-off is required for every slice and for the spec.** Only a human types
   `/signoff-slice` / `/signoff-spec`. Claude never records, fakes or pre-fills a sign-off.
11. **The harness record is the source of truth.** `ledger.json` and the
   `HARNESS:STATE` block of `spec.md` are written only by `scripts/harness/harness.py`.
   Never edit them by hand (a hook blocks it).
12. **A spec is COMPLETE only when** its acceptance criteria were approved, every slice is DONE
   (working + evaluated) and signed off, `/spec-cleanup` removed the AI housekeeping comments
   with the suite green, the final full test suite is green, and the spec itself is signed off —
   all recorded in `spec.md`.
13. **No housekeeping comments in code.** Never write comments that reference acceptance
   criteria, slices or specs, or narrate decisions (e.g. `# AC_15 - … - using library xyz because
   of abc`). Rationale goes into an ADR. `/spec-cleanup` removes any that slipped through.
14. **A skill enters the harness only when the human says so.** New skills are personal
    (`~/.claude/skills/`, via `/new-skill`). Only the human copies one into this repo's
    `.claude/skills/` by typing `/adopt-skill <name>`. Claude never writes into
    `.claude/skills/` on its own initiative.
15. **Object-oriented paradigm.** Follow `_docs/oo-principles.md`: behaviour lives in
   classes with single responsibilities, dependencies are injected through
   protocols/interfaces, no business logic in free functions or UI glue.

## Conventions

- **Diagrams only when asked**, as a fenced ` ```mermaid ` block written into the spec or slice
  document it explains (never inside the generated Harness record). You may offer one in a line
  when an explanation is not landing; never add one unasked.

## Who does what

| Need | Use |
|---|---|
| Create / revise the project context | `/init-project` (grilling → `_docs/project.md`) |
| Stress-test a plan or idea | `/grill-me` (the `grilling` interview; also used by `/new-spec`, `/init-project`) |
| Evaluate any incoming request | `/triage` → `request-analyst` subagent |
| Create & slice a spec | `harness.py branch <kind> <name>`, then `/new-spec <kind> <name>` → grilling interview → `spec-planner` and `security-reviewer` subagents |
| Build a slice | `/build-slice` → `slice-architect`, `security-reviewer` (when the design is risky), `test-author`, `implementer`, `slice-evaluator` subagents |
| See where things stand | `/spec-status` |
| Approve the acceptance criteria (human only) | `/approve-spec` |
| Remove AI housekeeping comments at the end of a spec | `/spec-cleanup` → `comment-cleaner` subagent |
| Sign off (human only) | `/signoff-slice`, `/signoff-spec` |
| "Is there a skill for X?" / make a skill | `/new-skill` → explains what exists, or writes a **personal** skill in `~/.claude/skills/` |
| Add a personal skill to the harness (human only) | `/adopt-skill <name>` |
| Upgrade the harness to the newest kit release (between slices) | `/upgrade-harness` |

The main chat **orchestrates**; subagents do the planning, writing and evaluating.
The evaluator is always a fresh subagent that did not write the code it judges.

## Harness CLI

`python3 scripts/harness/harness.py --help` — state transitions, test runs, status.
See `_docs/harness.md`.

## Docs map

- `_docs/workflow.md` — lifecycle, states, gates
- `_docs/testing.md` — red/green rules, what counts as RED
- `_docs/oo-principles.md` — design rules the evaluator checks
- `_docs/architecture.md` — living architecture of the app (update per slice)
- `_docs/harness.md` — CLI, config, hooks
- `_docs/decisions/` — architecture decision records
