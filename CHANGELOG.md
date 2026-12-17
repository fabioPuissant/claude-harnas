# claude-harness release notes

Every change to the harness is a release with a version (`VERSION`, MAJOR.MINOR.PATCH) and an
entry here, newest first. Installed projects get this file as `_docs/harness-release-notes.md`;
`./install status <repo>` and every upgrade print the notes since the installed version.

- **MAJOR** — a change that needs action in projects or breaks open specs.
- **MINOR** — new rules, skills or commands; open specs keep working after the steps under
  *Upgrade notes*.
- **PATCH** — fixes and wording.

## [1.4.0] — 2026-12-17

### Added
- **`/upgrade-harness`** in every project: between slices, with a clean tree, it finds your kit
  clone (argument, `~/.claude/claude-harness.json`, or asks — and can clone it from the
  recorded address), brings it to the latest release tag, shows the release notes and upgrade
  notes, settles conflicting files with you, installs, runs the harness self-test, checks the
  next slice can still start and offers the commit. Refused in slice chats.
- The install manifest records the kit's git remote (`source`); `./install status --json` names
  the kit (`kit.root`, `kit.source`).

### Upgrade notes
- This release is the last one to install from the kit side (`/install-harness <repo>` or
  `./install <repo>`). From now on `/upgrade-harness` in the project does it.

## [1.3.0] — 2026-12-13

### Added
- **`security-reviewer` subagent** — an independent review of a planned design for what could
  go wrong (assets and worst outcomes, untrusted inputs, destructive actions, privileges, data
  and privacy, failure defaults, dependencies, ways around the product's own rules), with
  findings ranked High / Medium / Low and each turned into a proposed acceptance criterion,
  design change or decision for the human. It never changes the spec, design or code.
- `/new-spec` runs it on the plan before the criteria review (`_spec/<spec>/security-review.md`);
  every finding is settled with the human — new criterion, decision, or risk accepted with a
  reason — before `/approve-spec`.
- `/build-slice` runs it after the slice design when the slice deletes or moves user data, uses
  elevated privileges, reaches further, handles personal data or secrets, or adds a dependency
  (`slices/<NN>-<slug>.security.md`); otherwise the Design section says why it was not needed.
  A finding that needs a new criterion stops the slice until the spec is changed and approved
  again.
- The slice template has a **Security review** section; the `slice-evaluator` checks that each
  finding was addressed and tested or accepted by the human.

### Upgrade notes
- Nothing to do. Open specs keep working; slices started after the upgrade use the new step.
  Specs approved before 1.3.0 have no `security-review.md`; run `/new-spec`'s review by asking
  for it outside a slice chat if you want one.

## [1.2.0] — 2026-12-13

### Added
- **Install with Claude.** Open Claude Code in a clone of this kit and type
  `/install-harness <path-to-repo>` (or ask "install the harness into …"). Claude checks the
  target and git, explains the plan, shows release notes and upgrade steps, settles conflicting
  files with you one by one (take the harness version, keep yours, or merge), installs, and
  offers `git init` and the commit. `./install` stays the only tool that writes the files.
- Installer options for tools and the skill: `--json` (plan as JSON: versions, git state,
  conflicts with the kit's source file, release notes since the installed version) on
  `./install <repo>` and `./install status <repo>`, and `--take <path>` (repeatable) to replace
  only the named locally changed harness files, each backed up to `<file>.bak`.

### Changed
- A release now locks the installer (`kit/`, `install`) and the kit's own `.claude/` as well as
  the payload: changing any of them without a new version fails `./install check`.

### Upgrade notes
- Nothing to do in projects; the upgrade only refreshes `_docs/harness-release-notes.md`.

## [1.1.1] — 2026-12-13

### Changed
- Kit `README.md`: new **"New here? Read these"** section linking the user guide, the workflow,
  the harness reference and these release notes, so someone browsing the kit finds how to use
  the harness, not only how to install it. The feature list mentions acceptance-criteria
  approval, the spec cleanup and closing a spec.

### Upgrade notes
- Nothing to do in projects; the upgrade only refreshes `_docs/harness-release-notes.md`.

## [1.1.0] — 2026-12-13

### Added
- **Acceptance criteria approved by the human.** The *Acceptance criteria* section of a spec is
  its definition of done: only how the product behaves when done, never what the harness
  enforces anyway (tests, evaluation, sign-offs). New human-only `/approve-spec` approves every
  criterion; the approval (who, when, which criteria, a digest of their wording) is recorded in
  `spec.md`. No slice starts without it, and a criterion changed afterwards blocks new slices
  until the human approves again. New CLI command `criteria`.
- **`/spec-cleanup`**, after the last slice: the new `comment-cleaner` subagent removes the
  housekeeping comments an AI left in the code the branch added (acceptance-criteria ids,
  slice/spec references, narrated decisions such as `# AC_15 - … - using library xyz because of
  abc`), the full suite runs green (`cleanup` phase) and the cleanup is recorded.
  `/signoff-spec` requires it for the current code. New CLI commands `start-cleanup`,
  `record-cleanup`; config key `base_branch` (default `main`).
- **Closing a spec.** `/signoff-spec` reduces `_spec/<spec>/` to `spec.md` with its complete,
  self-contained record (no links to removed files); slice files, reports, test logs and
  `ledger.json` are deleted (git history keeps them). Closed specs still reserve their name and
  their final green run still counts as the last test record.
- **Versions and release notes.** `CHANGELOG.md` (installed as
  `_docs/harness-release-notes.md`), `release.lock` and the kit commands `./install check`,
  `./install release`, `./install version`. The installer refuses a payload that is not released.

### Changed
- **A slice chat never changes the spec.** It may write only its own `slices/<NN>-*` files;
  `spec.md` changes there only through the harness CLI (edits and Bash writes are blocked).
- `/new-spec` no longer approves the plan itself; it walks the human through every criterion and
  hands over to `/approve-spec`.
- Agents (`implementer`, `test-author`, `slice-evaluator`, `spec-planner`) and `CLAUDE.md` forbid
  housekeeping comments up front; the evaluator reports them as findings.
- `CLAUDE.md` rules renumbered (1–15).

### Upgrade notes
- Open specs that are already READY or IN_PROGRESS have no recorded approval: the human reviews
  the criteria and types `/approve-spec <spec>` before the next slice.
- Specs about to be signed off need `/spec-cleanup` first.

## [1.0.0] — 2026-12-12

### Added
- First release of the kit: `./install <repo>` installs or upgrades the harness in a new or
  existing repository (managed / seed / merged files, manifest with checksums, never overwrites
  local changes without `--force`).
- Spec-driven workflow: one spec per feature or bugfix on `feature/<name>` / `bugfix/<name>`,
  slices built red → green in dedicated chats, independent evaluation, full suite green, human
  sign-off per slice and spec.
- Pre-start gates (branch, clean tree, green last record), `/init-project`, `/new-spec` with the
  grilling interview, `/new-skill` + `/adopt-skill` for personal skills.
