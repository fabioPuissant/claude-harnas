# Testing rules — red → green → refactor

## The cycle per slice

1. **Test list** — the `slice-architect` turns the slice's acceptance criteria into a list of behaviours (`T1…Tn`) in the slice file.
2. **RED** — the `test-author` writes tests for the whole list. They are run **with the full suite** (`harness.py test --slice N --phase red`) and must fail.
3. **Record RED** — `harness.py record-red N --note "..."`; the note says which tests fail and why.
4. **GREEN** — the `implementer` writes the minimum production code until the full suite passes (`--phase green`).
5. **Refactor** — clean up (OO principles, naming, duplication) while staying green.
6. **Final** — `--phase final` full run must be green for the exact code being submitted.

## What counts as a valid RED

- ✅ An assertion fails because the behaviour does not exist yet.
- ✅ In compiled languages: the test references types/methods that do not exist yet. Preferred: the test-author adds **compiling stubs** (signatures that throw / return a neutral value) so the failure is an assertion, not a build error. Stubs contain no behaviour.
- ❌ Failures from typos, wrong imports, broken fixtures, or an unrelated test.
- ❌ A RED run where the new tests pass — the tests prove nothing; strengthen them.

## What tests must look like

- Test **behaviour through public interfaces**, not private details.
- One behaviour per test; name it as a sentence: `test_scan_reports_size_of_nested_folders`.
- Arrange / Act / Assert, no logic (loops, ifs) in tests.
- Fast and deterministic: no real network, clock or user home directory. Use injected fakes (protocols) — see `oo-principles.md` → *Seams*.
- File-system behaviour is tested against a temporary directory created per test.
- Every acceptance criterion of the slice is covered by at least one test.

## Never

- Weaken, skip, delete or `xfail` a RED test to get to green. If a RED test is wrong, the implementer stops and reports; the evaluator must approve the change and `submit --ack-test-changes` is required.
- Run only a subset and call it green. The harness always runs the full suite.
- Mark a slice done without a green full-suite run recorded for the current code.
