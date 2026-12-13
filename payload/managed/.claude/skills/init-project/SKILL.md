---
name: init-project
description: Create or revise the project context _docs/project.md — the shared description of what the product is (purpose, users, goals, non-goals, principles, constraints, glossary), not its features — by grilling the human, and make sure CLAUDE.md imports it. Use when a session reports the project context is missing or a draft, or when the human wants to change what the project is about. Usage /init-project [short description of the product or of the change]
argument-hint: [short description of the product, or of what changes]
---

# /init-project $ARGUMENTS

You write the **project context**: `_docs/project.md`. It describes the product, never a
feature, a slice or an implementation. It is imported by `CLAUDE.md`, so it is read by every
chat of every contributor — keep it short (about one page), stable and unambiguous.

No app code is written in this skill. Specs and slices are not touched.

## 0. Where you are

1. If this chat is bound to a slice, the prompt hook refuses this command — relay and stop.
2. Determine the mode:
   - `_docs/project.md` missing → **create** from `template.md` (in this skill's folder).
   - It contains `<!-- init-project:draft -->` → **resume** the draft: grill only what is still open.
   - It exists and is final → **revise**: ask what changes and why, grill only those branches;
     everything else stays word for word.
3. Read what already exists, so you never ask for known facts: `CLAUDE.md`, `README.md` (if any),
   `_docs/architecture.md`, `_docs/decisions/`, and the titles of specs in `_spec/`.

## 1. Grill the human

Load the harness **`grilling`** skill (Skill tool, `grilling`; `.claude/skills/grilling/`) and
follow it exactly: rounds over the whole frontier, numbered questions each with a recommended
answer, facts looked up by you, decisions put to the human.

- Branches to cover: purpose; users; goals; non-goals; product principles; constraints
  (platform, distribution, permissions, privacy & data, other); glossary of domain terms;
  owners of this document; open product questions.
- Stay at product level. If an answer is a feature or a design detail, note it as a candidate
  for `/triage` later and steer back.
- Stop when the frontier is empty, summarise, and get the human's explicit confirmation of a
  shared understanding.

While grilling over several sessions, save progress in `_docs/project.md` with the line
`<!-- init-project:draft -->` directly under the title. The SessionStart hook keeps reminding
every contributor while that marker is present.

## 2. Write

1. Fill `template.md` into `_docs/project.md`. Every section filled or explicitly "none";
   no placeholder text left; remove the draft marker only after the human approved the text.
2. Show the final text and ask with `AskUserQuestion`: "Adopt this project context?"
   (Adopt / Change something).
3. Make sure `CLAUDE.md` contains, under `## Project context`, exactly the line
   `@_docs/project.md` (add the section after the intro if it is missing).
4. If `_docs/architecture.md` → *Product* repeats the description, reduce it to a link to
   `project.md` so there is one source of truth.
5. A decision with lasting consequences (e.g. distribution channel, privacy stance) also gets an
   ADR in `_docs/decisions/` (next free number, `TEMPLATE.md`).

## 3. Share it

The project context belongs to everyone working in the repo:
- Show `git status --short` and ask with `AskUserQuestion`: "Commit the project context?"
  (Commit / Not yet). On **Commit**:
  `git add _docs CLAUDE.md && git commit -m "docs(project): <create|revise> project context"`.
- If the repository has collaborators, recommend that the human opens a pull request so another
  owner reviews it before it reaches `main`. You do not push or open PRs unless asked.
- Remind: specs and slices are blocked while anything is uncommitted.

## Hard rules

- Never invent product decisions; every statement in the file was confirmed by the human or is
  a verified fact from the repo.
- Never put features, slices, acceptance criteria, class names or stack details in `project.md`.
- Never edit `ledger.json`, `test-runs/`, or the generated block of any `spec.md`.
