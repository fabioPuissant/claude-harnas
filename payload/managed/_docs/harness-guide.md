# Working with the harness

This repository is built with **Claude Code** and a **harness**: a set of skills, subagents,
hooks and a small CLI that make every change go the same way —
**one spec per feature or bugfix, on its own branch, built slice by slice, red → green,
with a human sign-off for every slice and for the spec.** The harness enforces the rules; you
cannot (and Claude will not) skip them.

This is the user guide. The reference is in [`_docs/`](README.md).

---

## 1. Before you start

- macOS or Linux, `git`, `python3` (3.9+), Claude Code (desktop app or CLI) opened **in this folder**.
- Work from a clean, up-to-date `main`:
  ```bash
  git switch main && git pull
  ```
- First time in a fresh repository? Run **`/init-project`** once, so every chat knows what the
  product is. A new chat reminds you as long as `_docs/project.md` is missing.

## 2. The workflow at a glance

```
/init-project                     once per project: what the product is
      │
/triage <request>                 optional: "is this a feature, a bug, a change, a question?"
      │
harness.py branch <kind> <name>   new branch feature/<name> or bugfix/<name>
      │
/new-spec <kind> <name>           grilling interview → spec + slices + acceptance criteria
      │
/approve-spec                     you approve every acceptance criterion → commit
      │
┌─ NEW chat ─ /build-slice 1      design → failing tests → code → evaluation → full suite green
│  you test the demo
│  /signoff-slice 1               you accept → commit
└─ repeat for every slice (each in a NEW chat)
      │
/spec-cleanup                     removes the AI's housekeeping comments, suite green → commit
      │
/signoff-spec                     final full test run + your sign-off → COMPLETE → folder closed → commit
      │
merge <kind>/<name> into main     (pull request with collaborators)
```

`harness.py` is short for `python3 scripts/harness/harness.py`.

## 3. Step by step

### 3.1 Start a feature or bugfix

1. Unsure what kind of work it is? Type `/triage <describe it>`. You get a classification, a
   proposed name and the exact next commands.
2. Create the branch from a clean, green `main`:
   ```bash
   python3 scripts/harness/harness.py branch feature user-login
   ```
   Use `bugfix` instead of `feature` for a bug.
3. Type **`/new-spec feature user-login [short description]`**.
   - Claude **grills** you in rounds of numbered questions, each with a recommended answer.
     Answer "yes" to accept, or give your own answer. It looks facts up itself and only asks
     you for decisions.
   - A `spec-planner` writes `_spec/user-login/spec.md` and splits it into slices.
   - A `security-reviewer` looks at the plan for what could go wrong (lost or exposed data,
     too many rights, unsafe defaults) and proposes criteria or decisions. You settle each one:
     add the criterion, decide, or accept the risk with a reason.
   - Claude walks you through the slices and **every acceptance criterion** — the definition
     of done: how the product behaves when finished, not tests or reviews (those are always
     required anyway). Change them until you agree with each one.
   - You type **`/approve-spec user-login`**, then commit (Claude asks). No slice starts before
     this; if a criterion changes later, you approve again before the next slice.

### 3.2 Build a slice

1. Open a **new chat**. The first and only thing you type is **`/build-slice 1`**.
   That chat now belongs to slice 01. Use it for nothing else. It cannot change the spec:
   only its own slice file and the harness's progress record.
2. Claude orchestrates subagents: architect → security reviewer (only when the design deletes
   data, uses extra rights or reaches further) → test author (tests must **fail** first) →
   implementer (makes the **whole** suite pass, then refactors) → an independent evaluator.
3. It ends with the slice `AWAITING_SIGNOFF`, a summary and **demo steps**. Try them.
4. Happy? Type **`/signoff-slice 1 [note]`**, then let Claude commit.
   Not happy? Say what to change in the same chat; the slice is reopened and rebuilt.
5. Next slice: **new chat**, `/build-slice 2`.

An unfinished slice is resumed in another new chat with the same `/build-slice <n>`.

### 3.3 Close the spec

1. When every slice is signed off, open a new chat and type **`/spec-cleanup`**. It removes
   the comments the AI left for itself in the code this branch added (`# AC_15 - … - using
   library xyz because of …`, slice references, narrated decisions), runs the full suite and
   records it. Review the diff if you like; commit.
2. Type **`/signoff-spec [note]`**. The harness runs the full test suite one last time and
   records your sign-off. The spec is **closed**: `_spec/<name>/` keeps only `spec.md` with the
   whole record; slice files, reports, logs and the ledger are deleted (git history has them).
   Commit, then merge the branch into `main`.

### 3.4 See where things stand

`/spec-status` shows every spec and slice, what is missing, and the single next action.

## 4. Why was I blocked?

A spec or slice starts only when **all three** pre-start gates pass. Nothing overrides them.

| Message says | Meaning | Fix |
|---|---|---|
| `Must be on branch 'feature/x'` | You are on another branch | `harness.py branch feature x` (new spec) or `git switch feature/x` |
| `Uncommitted changes: …` | Something is not committed | Commit it (or `git stash`) |
| `last recorded full-suite run … is RED` | The last test run of any spec failed | Finish or fix that work until it is green |
| `… taken on different code` | Code changed since the last green run (e.g. after a merge) | `harness.py test --feature <spec> --phase adhoc`, then commit |
| `A slice must be built in a brand-new chat` | `/build-slice` was not the first message | Open a new chat |
| `Earlier slice(s) … are not DONE` | Slices are built in order | Finish and sign off the earlier slice |
| `'…' is app code` (when Claude edits) | App code changes only inside a slice chat | Use `/triage` → spec → `/build-slice` |

Check before you start, without changing anything:

```bash
python3 scripts/harness/harness.py preflight spec feature user-login
```

```bash
python3 scripts/harness/harness.py preflight slice 2
```

## 5. Commands

| You type | What it does | Who |
|---|---|---|
| `/init-project [description]` | Create or revise `_docs/project.md` (the shared product context) | anyone, reviewed |
| `/triage <request>` | Classify a request and route it | anyone |
| `/grill-me` | Relentless interview to sharpen a plan or design (the `grilling` method `/new-spec` uses) | anyone |
| `/new-spec <feature\|bugfix> <name>` | Interview → spec → slices → approval → commit | anyone, on the spec branch |
| `/build-slice <n> [spec]` | Build one slice (first message of a new chat) | anyone |
| `/signoff-slice <n> [note]` | Accept a slice | **human only** |
| `/approve-spec [spec] [note]` | Approve every acceptance criterion (again after a change) | **human only** |
| `/spec-cleanup [spec]` | Remove AI housekeeping comments at the end of a spec | anyone |
| `/signoff-spec [spec] [note]` | Complete and close a spec | **human only** |
| `/spec-status [spec]` | Status and next action | anyone |
| `/new-skill <what you want to do>` | Tells you which existing skill/command already does it, or makes a **personal** skill | anyone |
| `/adopt-skill <name> [note]` | Copy one of your personal skills into the harness | **human only** |

Useful CLI commands (`python3 scripts/harness/harness.py …`): `status`, `next`, `preflight`,
`branch`, `personal-skills`, `--help`.

## 6. Working together

- **One spec = one branch = one owner at a time.** Two people on the same spec get merge
  conflicts in its `ledger.json`.
- **Commit after every slice sign-off.** The next slice is blocked until you do.
- **Merge through pull requests** so someone else sees the spec and slices.
- **Sign-offs are recorded with your OS user name.** Work under your own account.
- **Shared vs. personal:** `CLAUDE.md`, `.claude/settings.json`, skills, agents and hooks are
  shared through git. Personal instructions go in `CLAUDE.local.md` or
  `.claude/settings.local.json` (both git-ignored), or in your `~/.claude/`.
- **Changing the product context** (`_docs/project.md`): `/init-project`, then a reviewed PR.

## 7. Growing the harness

- Missing a skill? Type `/new-skill <what you want to be able to do>`. Often something already
  exists, and Claude shows you how to use it. Otherwise it writes a **personal skill** in
  `~/.claude/skills/<name>/`: yours only, available in your new chats in every repo, not part of
  the harness. (Personal skills made any other way, e.g. with `skill-creator`, count too.)
- See yours: `python3 scripts/harness/harness.py personal-skills`.
- Like one and want the team to have it? Type **`/adopt-skill <name>`**. Only you can: Claude
  never adds a skill to the harness on its own. It copies the skill into `.claude/skills/`,
  asks whether to remove your personal copy (otherwise your copy keeps taking precedence for
  you), and offers to commit.
- Changes to the harness code (`scripts/harness/`, hooks, gates) are done outside slice chats,
  tested with
  ```bash
  python3 -m unittest discover -s scripts/harness/tests
  ```
  and reviewed like any other change. Record the reasoning in an ADR in `_docs/decisions/`.

### Diagrams

Ask for one when it helps a review ("add a mermaid diagram of the slice flow to the spec").
Claude writes it as a mermaid code block in the spec or slice document; it does not add
diagrams unasked.

## 8. Where things live

| Path | Contents |
|---|---|
| `CLAUDE.md` | Rules loaded into every chat (imports `_docs/project.md`) |
| `_docs/project.md` | What the product is |
| `_docs/workflow.md` | The full workflow, states and gates |
| `_docs/architecture.md` | How the app is built now (updated every slice) |
| `_docs/testing.md`, `_docs/oo-principles.md` | Test and design rules |
| `_docs/harness.md` | Harness CLI, config, hooks (reference) |
| `_docs/decisions/` | Architecture decision records |
| `_spec/<name>/` | One spec: `spec.md`, slices, test-run logs, `ledger.json` (never edit by hand) |
| `.claude/` | Harness skills, subagents, hooks, settings, `harness.json` (test command) |
| `~/.claude/skills/` | Your personal skills (not shared) |
| `scripts/harness/` | The harness itself |

## 9. Troubleshooting

- **The hooks seem to do nothing.** Open Claude Code in the repository root; the hooks use
  `$CLAUDE_PROJECT_DIR`. Errors in the harness itself are printed and let you through (fail
  open), but git and gate problems always block.
- **No test command.** Slice 01 of the first spec bootstraps the project and sets
  `test_command` in `.claude/harness.json` (auto-detected for Swift packages, npm, pytest, cargo, go).
- **Emergency edit of app code outside a slice** (you, not Claude): start Claude Code with
  `HARNESS_ALLOW_UNBOUND_EDITS=1`. It does not bypass the pre-start gates or sign-offs.

## 10. Upgrading the harness

The harness was installed with the **claude-harness** kit. Between slices (no slice in progress,
everything committed), open a new chat here and type **`/upgrade-harness`**. Claude finds your
clone of the kit (or clones it from the address recorded at install, after asking), brings it
to its latest release, shows what changed and what you need to do, settles files you changed
with you one by one, installs, checks the harness still works and offers the commit. Your kit
clone's path is remembered in `~/.claude/claude-harness.json`.

By hand, the same thing:

```bash
git -C <path-to>/claude-harness pull && <path-to>/claude-harness/install <path-to-this-repo>
```

Files you changed yourself are never overwritten (the installer lists them); your specs,
`_docs/project.md`, `_docs/architecture.md` and decisions are never touched.

The installed version is in `.claude/harness-manifest.json`; what changed in each version is
in [`harness-release-notes.md`](harness-release-notes.md).
