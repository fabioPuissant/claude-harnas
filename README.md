# claude-harness

A reusable **Claude Code harness** for spec-driven development:

- **one spec per feature or bugfix**, on its own branch (`feature/<name>`, `bugfix/<name>`),
- built **slice by slice**, each slice in a fresh chat, **red → green → refactor**,
- checked by an independent evaluator subagent, with the **full test suite green** at the end,
- **acceptance criteria approved by a human** before the first slice, and a **human sign-off** for every slice and every spec,
- a **cleanup** of AI housekeeping comments before a spec closes; a closed spec keeps only its `spec.md` with the full record,
- **pre-start gates**: no spec or slice starts off-branch, with uncommitted changes, or after a red test run,
- a shared **project context** (`/init-project`) and skills that grow as you work (`/new-skill`, `/adopt-skill`).

The rules are enforced by hooks and a small stdlib-only Python CLI, not just by instructions.

## New here? Read these

| You want to… | Read |
|---|---|
| **Use** the harness day to day: start a feature, build slices, sign off, why you got blocked | [User guide](payload/managed/_docs/harness-guide.md) — installed in every project as `_docs/harness-guide.md` |
| Understand the lifecycle, states and gates in depth | [Workflow](payload/managed/_docs/workflow.md) |
| Look up the CLI, config and hooks | [Harness reference](payload/managed/_docs/harness.md) |
| See what changed in each version | [Release notes](CHANGELOG.md) |
| **Install** or upgrade it in a repository | the sections below |

## Install into a repository

Requirements: macOS or Linux, `git`, `python3` 3.9+, Claude Code.

```bash
git clone git@github.com:fabioPuissant/claude-harnas.git claude-harness
```

### With Claude (recommended)

```bash
cd claude-harness && claude
```

Then type **`/install-harness path/to/your-repo`** (or just ask Claude to install the harness
there). Claude explains what will change, shows the release notes when upgrading, settles files
that conflict with you one by one, installs, and offers the commit. Same command for upgrades.

### By hand

```bash
./claude-harness/install path/to/your-repo
```

That works for a **new, empty folder** as well as an **existing repository**. Then, in the repo:

1. `git init -b main` if it is not a git repository yet.
2. Commit the harness on `main`: specs and slices refuse to start with uncommitted changes.
3. Open Claude Code in the repo and run **`/init-project`** to describe the product.
4. Start the first feature: `python3 scripts/harness/harness.py branch feature <name>`, then `/new-spec feature <name>`.

Then follow the [user guide](payload/managed/_docs/harness-guide.md) (installed as `_docs/harness-guide.md`).

### Options

| Command | Does |
|---|---|
| `./install <repo>` | Install, or upgrade an existing install |
| `./install <repo> --dry-run` | Show what would change, write nothing |
| `./install <repo> --name "My App"` | Project name for a newly created `CLAUDE.md` / `README.md` (default: folder name) |
| `./install <repo> --take <path>` | Replace only this harness file you changed (backup made); repeatable |
| `./install <repo> --json` | Print the plan / result as JSON (also for `status`) |
| `./install <repo> --force` | Also replace harness files you changed (each is backed up to `<file>.bak`) |
| `./install status <repo>` | Installed version, pending changes and the release notes since that version |
| `./install version` | Kit version and its release notes |

Exit codes: `0` done, `2` bad target, `3` done but some files need your attention (see the report),
`4` the kit's payload is not a released version (nothing installed).

What changed in each version: [`CHANGELOG.md`](CHANGELOG.md) — installed in projects as
`_docs/harness-release-notes.md`; upgrades print the notes since the installed version.

## What it does to your repository

| Kind | Files | On install | On upgrade |
|---|---|---|---|
| **Managed** | `.claude/skills/*`, `.claude/agents/*`, `.claude/hooks/`, `scripts/harness/`, `_spec/_templates/`, harness docs in `_docs/` | created | refreshed, **unless you changed them** (then kept and reported; `--force` replaces with a backup) |
| **Seed** | `.claude/harness.json`, `_docs/architecture.md`, ADRs 0001–0002 | created if missing | never touched (yours) |
| **Merged** | `CLAUDE.md`, `README.md`, `.gitignore`, `.claude/settings.json` | kit block / hooks added | kit block / hooks replaced; **your content kept** |
| **Yours** | `_spec/<specs>`, `_docs/project.md`, your code, other skills | not touched | not touched |

- `CLAUDE.md` and `README.md` get a block between `CLAUDE-HARNESS` markers. Write your own rules
  outside it.
- `.claude/settings.json`: your keys, permissions and hooks stay; harness hooks are recognised by
  `.claude/hooks/hook_runner.py` and replaced, never duplicated.
- Existing files with the same path as a managed file (e.g. your own `/triage` skill) are **not
  overwritten**: they are reported, and the run exits with code 3.
- What was installed, and its checksums, is recorded in `.claude/harness-manifest.json` (commit it).

## Upgrade a repository

From 1.4.0 on, inside the repository: open Claude Code there, between slices with everything
committed, and type **`/upgrade-harness`** — it finds or clones this kit, updates it to the
latest release and runs the steps below with you. From this kit, `/install-harness <repo>` does
the same. By hand:

```bash
git -C claude-harness pull
```

```bash
./claude-harness/install path/to/your-repo --dry-run
```

```bash
./claude-harness/install path/to/your-repo
```

Commit the result on `main` (or a `chore/` branch merged via PR).

## Developing the harness

This repo is the **source of truth** for the harness. Projects only hold installed copies.

| Path | Contents |
|---|---|
| `payload/managed/` | Harness files exactly as installed (skills, agents, hooks, `scripts/harness`, docs) |
| `payload/seed/` | Project-owned starting points (`{{PROJECT_NAME}}` is replaced) |
| `payload/merge/` | Fragments merged into `CLAUDE.md`, `README.md`, `.gitignore`, `.claude/settings.json` |
| `kit/` | The installer (`harness_kit.py`, `kit_lib/`) |
| `tests/` | Installer tests |
| `VERSION` | Kit version (MAJOR.MINOR.PATCH), written to each project's manifest |
| `CHANGELOG.md` | Release notes, newest first |
| `release.lock` | Released version + payload digest (written by `./install release`) |

**Every change is a release** (see [`CLAUDE.md`](CLAUDE.md)): change → bump `VERSION` → release
notes in `CHANGELOG.md` → `./install release` → tests green → commit `release: <version>` → tag
`v<version>` → upgrade projects. `./install check` tells whether the payload is released; the
kit tests fail and the installer refuses while it is not.

```bash
python3 -m unittest discover -s tests
```

```bash
python3 -m unittest discover -s payload/managed/scripts/harness/tests
```

Improving the harness while working in a project? Changes there are local. Bring them back
here (into `payload/`), release a new version, and upgrade. A locally changed managed file is
reported as "needs your attention" until the project takes the new version (`--force`).
