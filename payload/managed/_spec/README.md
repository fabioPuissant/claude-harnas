# _spec — one folder per feature

```
_spec/
  _templates/            spec.md and slice.md templates (used by the harness)
  <feature-name>/
    spec.md              the spec: narrative (human + spec-planner) + generated Harness record
    ledger.json          machine record — written ONLY by scripts/harness/harness.py
    slices/
      01-<slug>.md       slice plan, design, test list, RED evidence, notes
      01-<slug>.security.md     security-reviewer report on the slice design (when needed)
      01-<slug>.evaluation.md   slice-evaluator report
    security-review.md   security-reviewer report on the spec plan (from /new-spec)
    test-runs/
      <run-id>.log       full output of every full-suite run
```

Lifecycle and rules: see [`../_docs/workflow.md`](../_docs/workflow.md).

Start with `/triage <request>`, or directly:

```
python3 scripts/harness/harness.py branch <feature|bugfix> <spec-name>   # clean, green main → new branch
/new-spec <feature|bugfix> <spec-name> [short description]
```
