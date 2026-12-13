# Architecture (living document)

Updated by every slice (the slice-evaluator checks it). Describe what **is**, not plans.
What the product is: see [project.md](project.md).

## Stack

_Not decided yet. Decided by the first spec; slice 01 bootstraps the project and its test
suite and records the choice in an ADR under `_docs/decisions/` and the `test_command` in
`.claude/harness.json`._

## Layers

| Layer | Responsibility | May depend on |
|---|---|---|
| Domain | Pure rules and value objects | — |
| Application | Use cases orchestrating the domain | Domain |
| Infrastructure | Adapters: file system, OS APIs, persistence, network | Domain, Application (implements its protocols) |
| UI | Presentation | Application |
| Composition root | Wires the object graph | all |

## Types

| Type | Layer | Responsibility | Added in |
|---|---|---|---|

## Key collaborations

_None yet._
