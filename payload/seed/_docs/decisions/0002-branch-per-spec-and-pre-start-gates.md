# ADR 0002 — One branch per spec, pre-start gates

- Status: accepted
- Date: 2026-12-13

## Context

Specs are either new features or bugfixes. Work on several specs, or uncommitted leftovers and
red suites carried from one piece of work into the next, make it impossible to tell which
change broke what and to review a spec as one unit.

## Decision

- Every spec has a kind, `feature` or `bugfix`, fixed when it is created.
- A spec and all its slices live on exactly one branch: `feature/<spec-name>` or
  `bugfix/<spec-name>`. The spec is created only on that (new) branch.
- Before a spec or a slice starts, three gates must pass:
  1. the checkout is on the spec's branch,
  2. everything is committed,
  3. the last recorded full-suite run (of any spec: the last spec or slice that ran) is GREEN
     for exactly the current code.
- The gates are enforced by the `UserPromptSubmit` hook on `/new-spec` and `/build-slice` and
  again by the CLI (`init-spec`, `add-slice`, `start-slice`, `branch`). There is no bypass.
- `/new-spec <feature|bugfix> <spec-name>` creates a spec only under these gates and interviews the human with the grilling method.

## Consequences

- Each slice ends with a commit, each spec with a mergeable branch.
- A red or unproven suite stops all new work until it is fixed.
- After merging other work into a branch, the current code must be proven green with an
  `adhoc` run (and committed) before the next start.
