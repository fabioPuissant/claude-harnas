---
name: install-harness
description: Install the claude-harness into a repository, or upgrade it there — explains the plan, asks before writing, resolves conflicts file by file, shows release notes and upgrade steps, offers the commit. Use when someone in this kit repo asks to install, set up, add or upgrade the harness in a project folder. Usage /install-harness <path-to-repo> [project name]
argument-hint: <path-to-repo> [project name]
---

# /install-harness $ARGUMENTS

You install the harness **from this kit** into the repository the human names. `./install` is the
only tool that writes harness files; you explain, decide with the human, and run it.

`K` = `./install` in this kit's root. Every `K` command below gets `--json` so you read a plan,
not prose.

## 0. Target

1. The target is the path in the arguments. If there is none, ask for it (`AskUserQuestion` is
   fine with free text). Expand `~`. Never pick or search for a target yourself — only the
   folder the human named.
2. If the folder does not exist: ask whether to create it as a new, empty project (`mkdir -p`).
3. `K check` must pass. If not, this kit checkout is not a released version: tell the human to
   `git pull` / check out a release tag, and stop.

## 1. Look before writing

Run `K status <target> --json` (add `--name "<project name>"` if given). From the JSON, tell
the human in a few lines:

- **New install or upgrade** (`installed_version` → `kit_version`); same version → say it is up
  to date and list only what would still change.
- **Git**: `git.repository` false → the harness needs git; offer `git init -b main` (step 4).
  Repository with uncommitted changes (`git -C <target> status --short`) → recommend committing
  or stashing first so the harness lands in its own commit; continue only if they agree.
- **What happens**, grouped by `counts`: created, updated, merged into their `CLAUDE.md` /
  `README.md` / `.gitignore` / `.claude/settings.json` (their own content is kept), removed
  (no longer part of the kit), kept (project-owned).
- **Conflicts** (`conflicts`): harness files that exist in the target with different content —
  either changed locally since install or the project's own file at a harness path.
- **Release notes** (`release_notes`, upgrades only): summarise each version and quote its
  **Upgrade notes** verbatim — those are actions for the project.

## 2. Decide conflicts, one by one

For each conflict: `diff -u <target>/<path> <kit_source>` and explain the difference in one or
two sentences (what theirs does that the kit's does not, and vice versa). Then ask with
`AskUserQuestion`:

- **Take the harness version** — theirs is saved as `<path>.bak` (`--take <path>`).
- **Keep mine** — stays as it is and keeps being reported on later upgrades.
- **Merge** — only if both sides have something worth keeping: after the install, you edit the
  file to combine them and show the diff. Mention that a merged file counts as "changed
  locally" on later upgrades; the lasting fix is to bring the improvement into the kit itself
  (a new kit release).

Up to four conflicts fit in one `AskUserQuestion` call; ask in batches.

## 3. Install

Ask once with `AskUserQuestion`: "Install claude-harness <version> into <target>?" summarising
counts and the conflict choices (Install / Not now). Then:

`K <target> --json [--name "<name>"] [--take <path> …]`

Exit 0: done. Exit 3: conflicts the human chose to keep remain — expected. Any other exit:
show the error and stop. Then do the merges chosen in step 2 and show their diff.

## 4. Git and handover

1. Not a repository: offer `git init -b main` (ask).
2. Show `git -C <target> status --short`, ask "Commit the harness?" (Commit / Not yet). On
   Commit: `git -C <target> add -A && git -C <target> commit -m "chore: install claude-harness <version>"`
   (`upgrade claude-harness to <version>` for upgrades). Never push.
3. Tell the human the next steps, in order:
   - New install: open Claude Code **in the target repository** and run `/init-project`, then
     `python3 scripts/harness/harness.py branch feature <name>` and `/new-spec feature <name>`.
   - Upgrade: the **Upgrade notes** actions from step 1, done in the target repository.
   - The user guide is `_docs/harness-guide.md` in the target.

## Never

- Write into the target except through `K`, the merges the human chose, and git commands they
  approved. Never edit `_spec/`, `_docs/project.md` or app code of the target.
- Use `--force` (all files) — conflicts are decided one by one with `--take`.
- Install from a kit that fails `K check`, or touch any repository other than the one named.
