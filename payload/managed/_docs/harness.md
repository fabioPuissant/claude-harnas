# Harness — technical reference

The harness is a small object-oriented Python package (stdlib only) in
`scripts/harness/harness_lib/`, driven by skills, subagents and hooks.

## Files

| Path | Purpose |
|---|---|
| `CLAUDE.md` | Rules loaded into every chat (the harness block between `CLAUDE-HARNESS` markers is managed by the kit) |
| `.claude/harness-manifest.json` | Which files the claude-harness kit installed, their version, checksums and the kit's git remote (used by upgrades and `/upgrade-harness`) |
| `.claude/skills/*/SKILL.md` | `/init-project`, `/triage`, `/new-spec`, `/build-slice`, `/spec-status`, `/approve-spec`, `/signoff-slice`, `/spec-cleanup`, `/signoff-spec`, `/upgrade-harness`, `/new-skill`, `/adopt-skill`, `/grill-me`, `grilling` (interview method used by `/new-spec`, `/init-project`, `/new-skill`) |
| `~/.claude/skills/<name>/` | Personal skills (per person, every repo, not shared); source for `/adopt-skill` |
| `_docs/project.md` | Project context, imported by `CLAUDE.md`; written by `/init-project` (template in its skill folder) |
| `.claude/agents/*.md` | `request-analyst`, `spec-planner`, `security-reviewer`, `slice-architect`, `test-author`, `implementer`, `slice-evaluator`, `comment-cleaner` |
| `.claude/hooks/hook_runner.py` | Adapter: hook JSON ⇄ `SessionBriefing` / `PromptGate` / `EditGate` |
| `.claude/settings.json` | Registers the hooks and allows the harness CLI |
| `.claude/harness.json` | Config (see below) |
| `.claude/harness-state/` | Runtime state (one-time sign-off tokens); git-ignored |
| `scripts/harness/harness.py` | CLI entry point |
| `scripts/harness/tests/` | Tests of the harness itself |

## Classes

| Class | Responsibility |
|---|---|
| `Ledger`, `Slice`, `TestRun`, `Signoff`, `RedEvidence`, `Evaluation` | Domain model / aggregate |
| `SpecKind` | `feature` / `bugfix`; derives the spec branch `<kind>/<spec-name>` |
| `VersionControl` (protocol), `GitRepository` | Current branch, uncommitted paths, create branch |
| `StartPreflight`, `PreflightReport`, `LastTestRecord` | Pre-start gates: branch, clean tree, green last record |
| `SkillName`, `Frontmatter`, `Skill`, `SkillLibrary`, `SkillAdoption` | Personal skills, their validation and token-gated adoption into the harness |
| `ProjectContext`, `SessionBriefing` | Is `_docs/project.md` present, final and imported? SessionStart reminder |
| `CompletionCheck` | Is the spec complete? Why not? |
| `SpecRepository`, `Spec`, `TemplateLibrary` | Persistence of `_spec/<feature>/` |
| `SpecRenderer`, `StateBlock` | Generated *Harness record* inside `spec.md` |
| `SpecWorkflow`, `SliceWorkflow` | State machines and all gates |
| `TestRunner`, `TestRunService` | Run the full suite, store logs, record runs |
| `SourceTree`, `SourceFingerprint` | Prove "green for this exact code"; snapshot RED tests |
| `SignoffTokenStore` | One-time tokens issued only when a human types a sign-off command |
| `PromptGate`, `EditGate`, `TranscriptInspector` | Hook policies |
| `Harness` | Composition root |
| `CommandLine` | CLI |

## CLI

```
python3 scripts/harness/harness.py branch feature|bugfix <name>          # clean + green → new branch
python3 scripts/harness/harness.py preflight spec feature|bugfix <name>   # check gates, change nothing
python3 scripts/harness/harness.py preflight slice <n> [--feature f]
python3 scripts/harness/harness.py init-spec <name> --kind feature|bugfix --title "..."
python3 scripts/harness/harness.py add-slice <feature> --title "..."
python3 scripts/harness/harness.py criteria [--feature f]                # acceptance criteria + approval state
python3 scripts/harness/harness.py approve-plan <feature> [--note ...]   # needs human token from /approve-spec
python3 scripts/harness/harness.py start-slice <n> [--feature f]
python3 scripts/harness/harness.py test --slice <n> --phase baseline|red|green|final [--feature f]
python3 scripts/harness/harness.py test --phase cleanup|spec-final|adhoc [--feature f]
python3 scripts/harness/harness.py start-cleanup [--feature f]          # normally via /spec-cleanup
python3 scripts/harness/harness.py record-cleanup --report cleanup.md [--feature f]
python3 scripts/harness/harness.py record-red <n> --note "..."
python3 scripts/harness/harness.py test-changes <n>
python3 scripts/harness/harness.py record-evaluation <n> --verdict PASS|FAIL --report slices/NN-x.evaluation.md
python3 scripts/harness/harness.py submit <n> [--ack-test-changes]
python3 scripts/harness/harness.py reopen-slice <n> --reason "..."
python3 scripts/harness/harness.py signoff-slice <n> [--note ...]     # needs human token
python3 scripts/harness/harness.py signoff-spec [--feature f] [--note ...]  # needs human token; closes the spec folder
python3 scripts/harness/harness.py status [--feature f] [--json]
python3 scripts/harness/harness.py personal-skills               # your ~/.claude/skills vs the harness
python3 scripts/harness/harness.py check-skill <name>             # is a personal skill adoptable?
python3 scripts/harness/harness.py adopt-skill <name> [--remove-personal]   # needs human token from /adopt-skill
python3 scripts/harness/harness.py next | render | whoami --session <id>
```

Exit codes: `0` ok/green, `1` test run red, `2` a workflow gate refused the step.

## Config — `.claude/harness.json`

| Key | Default | Meaning |
|---|---|---|
| `test_command` | auto-detect (`Package.swift` → `swift test`, `package.json` → `npm test`, `pyproject.toml` → `pytest`, …) | The full app test suite |
| `test_timeout_seconds` | 1800 | |
| `test_globs` | `Tests/*`, `*Tests.swift`, `test_*.py`, … | Which files are tests (RED snapshot) |
| `harness_paths` | `_spec`, `_docs`, `.claude`, `scripts/harness`, `CLAUDE.md`, … | Not app code: editable outside slice chats, excluded from fingerprint |
| `fingerprint_exclude` | `.git`, `.build`, `DerivedData`, … | Build output ignored by the fingerprint |

For an Xcode project set it explicitly, e.g.
`"test_command": "xcodebuild test -scheme MyApp -destination 'platform=macOS' -quiet"`.

## Hooks

- **SessionStart → `SessionBriefing`**
  - If `_docs/project.md` is missing, still has the `<!-- init-project:draft -->` marker, or is not imported by `CLAUDE.md` (`@_docs/project.md`), the chat gets context telling Claude to point the human to `/init-project`. Never blocks.
- **UserPromptSubmit → `PromptGate`**
  - `/new-spec <kind> <name>`: refused unless the pre-start gates pass (new spec: branch `<kind>/<name>`, clean tree, green last record; existing DRAFT spec: branch only).
  - `/build-slice n`: refused unless the chat has no earlier messages (other than the same `/build-slice n`), the chat is not bound to a different slice, and the pre-start gates pass; then binds the chat's session id to the slice.
  - In a slice-bound chat, `/new-spec`, `/triage`, `/approve-spec`, `/spec-cleanup`, `/signoff-spec`, `/init-project`, `/new-skill`, `/adopt-skill` are refused.
  - `/approve-spec [spec]`: refused unless the acceptance criteria are complete (each has wording and an existing slice) and not already approved as they read; then issues a one-time approval token.
  - `/spec-cleanup [spec]`: refused unless every slice is DONE and signed off and the pre-start gates pass; then binds the chat to the cleanup.
  - `/signoff-slice n`, `/signoff-spec`: issue a one-time token (2 h) with the OS user's name.
  - `/adopt-skill <name>`: refused unless `~/.claude/skills/<name>/SKILL.md` is valid (front matter `name` = folder, `description`); then issues a one-time adoption token.
- **PreToolUse → `EditGate`**
  - Denies writes to `ledger.json`, `test-runs/`, `.claude/harness-state/`, and any change to the generated block of `spec.md`.
  - Denies edits to app code (anything outside `harness_paths`) unless the chat is bound to an IN_PROGRESS slice or to an unfinished spec cleanup.
  - In a slice chat, denies every write under `_spec/` except the slice's own `slices/<NN>-*` files (spec.md included, also via Bash). In the cleanup chat, only `_spec/<f>/cleanup*` may be written.
  - Escape hatch for the human (not for Claude): start Claude with `HARNESS_ALLOW_UNBOUND_EDITS=1`.
- Hooks **fail open** on internal errors (printed to stderr) so a harness bug never locks you out. Git problems are not internal errors: no repository, no branch or a failing `git status` **block** the start.
- `HARNESS_ALLOW_UNBOUND_EDITS` does **not** bypass the pre-start gates; nothing does.

## Testing the harness

```
python3 -m unittest discover -s scripts/harness/tests -v
```
