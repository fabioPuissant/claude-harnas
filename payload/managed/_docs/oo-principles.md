# Object-oriented principles (checked by the slice-evaluator)

The app is written in an **object-oriented** style. Every slice's design and code is
reviewed against this list.

## Structure

1. **Behaviour lives in objects.** Business rules belong to classes/structs with a clear
   responsibility — not in free functions, global state, view code or scripts.
2. **Single responsibility.** One reason to change per type. If a type name needs "And"
   or "Manager/Helper/Util" to describe it, split it.
3. **Encapsulation.** State is private; expose behaviour ("tell, don't ask"). No public
   mutable fields. Invariants are enforced in constructors.
4. **Value objects** for domain concepts (e.g. `ByteCount`, `VolumePath`) instead of raw
   primitives. They are immutable and compare by value.
5. **Composition over inheritance.** Inheritance only for true "is-a" with substitutability
   (Liskov). Prefer protocols/interfaces + composition.

## Dependencies

6. **Depend on abstractions.** Collaborators that touch the outside world (file system,
   clock, processes, UI, persistence) are hidden behind protocols/interfaces.
7. **Dependency injection** through initialisers. No singletons or service locators in
   domain code. Object graphs are wired in one **composition root**.
8. **Layering:** `Domain` (pure rules) ← `Application` (use cases) ← `Infrastructure`
   (adapters: file system, OS APIs) and `UI`. Domain never imports infrastructure or UI.

## Seams for testing

9. Every external effect has a protocol with a production adapter and a test fake.
10. Time, randomness, environment and file-system roots are injected.

## Size & clarity

11. Small methods (≈ ≤ 20 lines), small types (≈ ≤ 200 lines). Intention-revealing names.
12. No duplicated knowledge. Errors are modelled (typed errors / result types), not
    swallowed.

## Evaluator checklist (copy into each evaluation report)

- [ ] New behaviour lives in types with a single responsibility
- [ ] State encapsulated; invariants enforced
- [ ] External effects behind protocols, injected
- [ ] Domain layer free of UI / infrastructure imports
- [ ] Value objects used for domain primitives where it helps
- [ ] No inheritance without substitutability
- [ ] Names reveal intent; methods/types are small
- [ ] `_docs/architecture.md` updated with new types/relationships
