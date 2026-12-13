---
name: new-skill
description: Turn a recurring way of working into a personal (user-level) skill in ~/.claude/skills/ — but first check whether an existing skill, agent or harness command already does it and, if so, explain how to use it. Personal skills never enter the harness unless the human types /adopt-skill. Usage /new-skill <what you want to be able to do>
argument-hint: <what you want to be able to do, in plain words>
---

# /new-skill $ARGUMENTS

You help the human grow their toolbox **as they go**. Two outcomes are possible:
**(A) it already exists** → teach how to use it, or **(B) it does not** → write a **personal**
skill in `~/.claude/skills/<name>/`. You never put anything into the harness
(`.claude/skills/` of this repo) — only the human does, with `/adopt-skill`.

## 1. Look for what already exists (always first)

The human often does not know what is available. Search, in this order:

1. Harness skills: `.claude/skills/*/SKILL.md` (name, description, usage).
2. Harness subagents: `.claude/agents/*.md`.
3. Harness CLI: `python3 scripts/harness/harness.py --help` (and `<command> --help`).
4. Personal skills: `python3 scripts/harness/harness.py personal-skills`.
5. Other skills available in this session (the skill list you were given, plugin skills such
   as `anthropic-skills:skill-creator`) and built-in Claude Code features.

Do not look into other repositories unless the human explicitly says the need spans them.

Then:
- **Fully covered** → show the exact command(s) to type, one concrete example with their
  situation filled in, and any precondition (branch, clean tree, fresh chat…). Stop there unless
  the human still wants a skill of their own.
- **Partly covered** → say what exists and what is missing; propose a personal skill that
  extends or calls it (a personal skill with the same name as a harness skill **shadows** it
  for this human — say so before choosing such a name).
- **Not covered** → continue.

## 2. Pin down the skill (short grilling)

Use the harness **`grilling`** skill (keep it short); stop when nothing below is open:

- **Name** (kebab-case, verb-first, e.g. `release-notes`) and **trigger**: only the human
  (`disable-model-invocation: true` — for anything with side effects or that stands for a human
  decision) or also Claude on its own when relevant.
- **Inputs** (`argument-hint`), **steps**, **outputs** (files, messages, commits).
- **Scope**: generic (works in any repo) or harness-aware (uses `scripts/harness/harness.py`;
  then it must check that the harness exists and stop politely otherwise).
- **Harness fit** — even as a personal skill it runs inside this harness. It may never bypass
  the pre-start gates, write `ledger.json` / `test-runs/` / the generated block of `spec.md`,
  record or pre-fill a human sign-off or adoption, change app code outside a slice chat, or start
  a slice outside `/build-slice`.

## 3. Write the personal skill

Create `~/.claude/skills/<name>/SKILL.md` (supporting files next to it):

- Front matter: `name: <name>` (must equal the folder), a `description` that says what it does
  **and when to use it** (that sentence is how Claude finds it), `argument-hint`,
  `disable-model-invocation` if human-only.
- Body: numbered steps, exact commands, hard rules at the end. Keep it short.
- If the human wants it, follow `anthropic-skills:skill-creator`'s guidance (description
  wording, test prompts); the result still goes into `~/.claude/skills/<name>/`.

Check it: `python3 scripts/harness/harness.py check-skill <name>`; fix until valid.

## 4. Hand over

Tell the human:
- it is a **personal** skill: available in their **new** chats in every repo, invisible to
  other contributors, not part of the harness;
- how to call it (`/<name> …`);
- if they like it and want it shared in this repo, they type **`/adopt-skill <name>`**
  themselves. Never suggest that you adopt it.

## Hard rules

- Never write into this repo's `.claude/skills/`; never run `harness.py adopt-skill`.
- Never overwrite an existing personal skill without the human's explicit yes.
- Never create a skill that weakens a harness gate or acts as the human.
