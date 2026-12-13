# ADR 0001 — Spec-driven, sliced, red/green harness

- Status: accepted
- Date: 2026-12-13

## Context

The app is built with AI agents. We want predictable increments, proof that each
increment works, and a human in control of what is accepted.

## Decision

- One spec per feature in `_spec/<feature>/`, split into ordered slices.
- Each slice is built in its own fresh chat via `/build-slice`, red → green → refactor,
  evaluated by an independent subagent, and ends with the full suite green.
- Each slice and each spec needs a recorded human sign-off.
- State is kept in `ledger.json` and rendered into `spec.md`; only the harness CLI writes it.
- Rules are enforced by hooks and by state-machine gates, not only by instructions.
- Code is object-oriented (`_docs/oo-principles.md`).

## Consequences

- More ceremony per change; in return every accepted increment has test evidence and a sign-off.
- Small ad-hoc fixes also go through a (small) spec/slice.
- The human must start a new chat per slice and type the sign-off commands.
