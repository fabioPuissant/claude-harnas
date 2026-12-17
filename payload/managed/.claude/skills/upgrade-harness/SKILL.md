---
name: upgrade-harness
description: Upgrade the claude-harness in this repository to the newest kit release — finds (or clones) the kit, brings it up to its latest release, shows the release notes and upgrade steps, settles conflicting files with the human, installs, checks the harness still works and offers the commit. Only between slices, with a clean tree. Use when the human asks to update or upgrade the harness. Usage /upgrade-harness [path-to-kit-clone]
argument-hint: [path-to-kit-clone]
---

# /upgrade-harness $ARGUMENTS

You upgrade the harness **of this repository** from the claude-harness kit. The kit's
`./install` is the only tool that writes harness files; you find the kit, explain, decide with
the human, and run it.

`H` = `python3 scripts/harness/harness.py` (in this repository). `K` = `<kit>/install` (in the
kit clone, once found). This repository is the **target**: its root is `git rev-parse --show-toplevel`.

## 0. Is now a good moment? (hard stop otherwise)

1. A harness message refused `/upgrade-harness` in this chat (a slice chat) → relay it and stop.
2. `H status`: if any slice is `IN_PROGRESS` or `AWAITING_SIGNOFF`, or a spec cleanup is
   running, stop: "Upgrade between slices: finish and sign off slice <n> and commit it, then run
   `/upgrade-harness` in a new chat." The upgrade must not land inside a slice's commit.
3. `git status --short` must be empty. If not, stop and ask the human to commit or stash first
   so the upgrade gets its own commit.
4. Say which branch the upgrade will be committed on (`git branch --show-current`); on a spec
   branch it travels with that spec into `main`. Continue only if the human agrees.

## 1. Find the kit

Read `.claude/harness-manifest.json`: `version` (installed now) and `source` (the kit's git
remote, if recorded). Then find a local clone, first that exists:

1. The path in the arguments.
2. `~/.claude/claude-harness.json` → `{"kit": "<path>"}` (personal, one clone for all projects).
3. Ask the human (`AskUserQuestion`, free text allowed): the path of their kit clone, **or**
   clone it from `source` into a folder they name (`git clone <source> <folder>`; ask before
   cloning). No `source` and no clone → ask for the kit's repository URL.

Check it is the kit: `<kit>/install` and `<kit>/VERSION` exist. If both `source` and
`git -C <kit> remote get-url origin` are known and differ, show both and ask before going on.
Save the path to `~/.claude/claude-harness.json` (tell the human; it is only on this Mac).

## 2. Bring the kit to its latest release

1. `git -C <kit> status --porcelain` not empty → the kit clone has local changes; stop and tell
   the human (kit changes are made and released in the kit, not here).
2. `git -C <kit> fetch --tags origin`. Latest release = `git -C <kit> tag -l 'v*' --sort=-v:refname | head -1`.
3. The clone's `VERSION` is older than that tag → ask "Update the kit clone to <tag>?". On yes:
   on branch `main`, `git -C <kit> pull --ff-only`; on any other branch or a detached tag,
   `git -C <kit> checkout <tag>`. Never reset or discard anything in the kit.
4. `K check` must pass (the clone is a released version). If not, stop and show why.
5. Installed `version` = kit `VERSION` → "The harness is up to date (<version>)." and stop,
   unless `K status <target> --json` still lists changes; then show them and ask whether to
   re-apply.

## 3. Upgrade

Follow **steps 1–3** of the kit's own installer skill, `<kit>/.claude/skills/install-harness/SKILL.md`,
with this repository as the target: show the plan from `K status <target> --json` (counts,
conflicts, the **release notes since the installed version**, quoting every *Upgrade notes*
section verbatim), decide each conflict with the human (take the harness version with
`--take`, keep theirs, or merge), ask once, then run `K <target> --json [--take <path> …]`.
Its *Never* rules apply here too.

## 4. Check and commit

1. Harness self-test: `python3 -m unittest discover -s scripts/harness/tests -q` must pass.
   If it fails, show the failure, do not commit, and tell the human the upgrade can be undone
   with `git restore --staged --worktree . && git clean -fd -- .claude scripts/harness _docs _spec/_templates`
   (ask before running it).
2. If a spec is open, `H next` and `H preflight` for its next slice: report whether the next
   slice can still start. A gate that now fails is explained, never bypassed.
3. Show `git status --short`, ask "Commit the upgrade?" (Commit / Not yet). On Commit:
   `git add -A && git commit -m "chore: upgrade claude-harness to <version>"`. Never push.
4. Tell the human what changed for them (new or changed skills and rules, in a few lines) and
   the **Upgrade notes** actions still to do. New rules apply in chats started from now on.

## Never

- Upgrade inside a slice chat, during a slice, or on a dirty tree.
- Write harness files except through `K`; never `--force`; never edit `ledger.json`,
  `test-runs/`, the generated block of `spec.md`, `_docs/project.md` or app code.
- Change, reset or push the kit clone beyond the fetch / pull / checkout in step 2.
