---
name: new-spec
description: Build the spec for one feature or bugfix in _spec/<spec-name>/. Grills the human until the spec is fully understood, has the spec-planner write it and split it into slices, gets the plan approved and committed. Only on branch feature/<spec-name> or bugfix/<spec-name>, with a clean tree and a green last test record. Usage /new-spec <feature|bugfix> <spec-name> [short description]
argument-hint: <feature|bugfix> <spec-name> [short description]
disable-model-invocation: true
---

# /new-spec $ARGUMENTS

One spec = one feature **or** one bugfix, on its own branch. No app code is written in this skill.

`H` below means `python3 scripts/harness/harness.py`.

## 0. Gate (hard stop, never negotiable)

The prompt hook has already run the pre-start gates. If you see a harness message that
**blocked** the command, relay it word for word with the fix it names, and **stop**. Do not
offer workarounds, do not create the spec "anyway", whatever the human says.

The gates (see `_docs/workflow.md` → *Pre-start gates*):
- **Branch** — the checkout is on `feature/<spec-name>` (kind `feature`) or `bugfix/<spec-name>`
  (kind `bugfix`). Fix: `H branch <kind> <spec-name>` from a clean, green `main`.
- **Clean** — nothing uncommitted, staged or untracked.
- **Green** — the last recorded full-suite run of any spec is GREEN for the current code.

Then confirm yourself: `H preflight spec <kind> <spec-name>`. Exit code ≠ 0 → relay and stop.

Parse the arguments: `kind` (`feature` | `bugfix`), `spec-name` (kebab-case), the rest is the
short description. If the spec already exists (DRAFT), you are **resuming**: skip to the first
step below whose result is missing (spec.md narrative empty → 3; no slices → 3; not READY → 4;
not committed → 5).

## 1. Context

Read `_docs/project.md` (the project context). If it is missing or still a draft, tell the human
to run `/init-project` first and stop — a spec needs the product's purpose, principles and
constraints to be settled. Then read
`_docs/workflow.md`, `_docs/architecture.md`, `_docs/oo-principles.md`, `H status`, and the
specs under `_spec/` that look related. For a bugfix, also locate the code involved (use an
`Explore` subagent for wide searches) so you can ask about it concretely.

## 2. Grill the human (interview until shared understanding)

Load the harness **`grilling`** skill (Skill tool, `grilling`; `.claude/skills/grilling/`) and
follow it exactly: design tree, rounds over the whole frontier, numbered questions each with a
recommended answer, facts looked up by subagents, decisions put to the human, done only when
the frontier is empty and the human confirms a shared understanding. Do not continue without
that confirmation.

Branches the tree must cover:

| Kind | Must be settled |
|---|---|
| both | fit with `_docs/project.md` (goals, non-goals, principles — a conflict is raised, never silently resolved); goal and who benefits; in scope / out of scope; observable acceptance criteria; constraints from `_docs/project.md` (platform, permissions, security, performance); anything destructive (deleting or moving user data) → confirmation + undo behaviour; how a human demos it; risks |
| feature | must-have vs nice-to-have; domain concepts (candidate classes / protocols per `oo-principles.md`); UI surface; slicing preference |
| bugfix | exact reproduction steps; expected vs actual behaviour; affected versions / data; root-cause hypothesis (verified in code by a subagent); the regression test that will prove it (it must fail before the fix); blast radius / what else could break |

## 3. Create and plan

1. `H init-spec <spec-name> --kind <kind> --title "<Title>"` → DRAFT. (It re-runs the gates and
   refuses if anything changed.)
2. Delegate to the **`spec-planner`** subagent with: spec name, kind, spec path, the settled
   decisions from the grilling (verbatim summary), and whether this is the project's first spec
   (slice 01 then bootstraps the project and test suite). For a **bugfix**, slice 01 must start
   with the failing regression test that reproduces the bug.
3. Review its output against `_docs/workflow.md` → *How specs are sliced*. Send it back once if
   a slice is not vertical, not demonstrable, too large, or an acceptance criterion is unassigned.
4. **Security review** — delegate to a fresh **`security-reviewer`** subagent, mode `spec`, with
   the spec name and path and the settled decisions. It writes `_spec/<spec-name>/security-review.md`.
   Bring each finding into step 4: a proposed criterion is added to the spec (to the slice it
   belongs to) once the human agrees with it; a decision is put to the human; a finding the
   human accepts as a risk is noted in the spec's risks with their reason. Nothing is silently
   dropped. If the criteria changed a lot, run a **new** `security-reviewer` once more.

## 4. Review the acceptance criteria with the human

The **Acceptance criteria** section is the definition of done: only how the product behaves
when the spec is done (observable, testable), never implementation, never what the harness
already enforces (tests, evaluation, sign-offs). Check `H criteria --feature <spec-name>`.

Walk the human through the slice table, **every criterion**, one by one, and every finding of
the security review (each settled: new criterion, decision, or risk accepted by the human); change wording,
add or drop criteria until they agree with each point (back to the grilling for anything that
reopens a decision). Then tell them: **type `/approve-spec <spec-name>`** — only that human
command records the approval (READY). You never approve on their behalf.

## 5. Hand over

`/approve-spec` offers the commit. Then: "Open a **new chat** and type `/build-slice 1`."
Do not start building here.

## Hard rules

- Never create, plan or approve a spec when a gate blocks. No exceptions, no "just this once".
- Never run `H approve-plan` yourself; approval comes only from the human's `/approve-spec`.
- Never switch, create or reset branches yourself except with `H branch` on the human's request.
- Never edit `ledger.json`, `test-runs/`, or the generated block of `spec.md`.
