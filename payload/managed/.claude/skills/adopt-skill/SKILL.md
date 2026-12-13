---
name: adopt-skill
description: HUMAN ONLY. Adds one of the human's personal skills (~/.claude/skills/<name>/) to the harness (.claude/skills/<name>/), so it is shared through git. Usage /adopt-skill <skill-name> [note]
argument-hint: <skill-name> [note]
disable-model-invocation: true
---

# /adopt-skill $ARGUMENTS

The human has just typed this command: that is their decision to add the skill to the harness.
The prompt hook validated the personal skill and issued a one-time adoption token (or refused —
then relay the refusal and stop).

1. Read `~/.claude/skills/<name>/` and give a short review: what it does, and anything that
   conflicts with the harness rules in `CLAUDE.md` (bypassing pre-start gates, writing the
   harness record, acting as the human, editing app code outside a slice chat), or that only
   works on this person's machine (absolute paths, personal tools). If there is a conflict, ask
   with `AskUserQuestion`: "Adopt anyway?" (Adopt / Stop). Otherwise continue.
2. If a harness skill with that name exists, say it will be **replaced** (git keeps the old one).
3. Ask with `AskUserQuestion` what happens to the personal copy:
   - **Remove personal copy** (recommended) — the harness version is then the one you use here;
     a personal skill with the same name would otherwise take precedence over it for you.
   - **Keep personal copy** — keep using your own version everywhere, including here.
4. Run exactly: `python3 scripts/harness/harness.py adopt-skill <name> [--remove-personal]`.
   If refused, relay the reason and the fix. Do not work around it.
5. Documentation: add the skill to the skills row of `_docs/harness.md`, and to the command
   table in `README.md` and *Who does what* in `CLAUDE.md` if humans type it. Anything else it
   needs (hook forbidden list, new CLI command) is harness code: list it for the human as a
   separate change; do not do it here unasked.
6. Show `git status --short` and ask with `AskUserQuestion`: "Commit skill `<name>`?"
   (Commit / Not yet). On **Commit**:
   `git add .claude/skills/<name> _docs README.md CLAUDE.md && git commit -m "skill(<name>): adopt into harness"`.
   With collaborators, recommend a pull request so another person reviews it too.
7. Tell the human the skill is available in **new** chats.

Never invoke this on your own initiative.
