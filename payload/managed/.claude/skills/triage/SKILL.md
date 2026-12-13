---
name: triage
description: Evaluate any incoming request (feature idea, change, bug, question) and route it into the spec-driven workflow — new spec, new slice in an open spec, or a direct answer. Use whenever the user asks for a change to the app outside a slice chat.
argument-hint: <request in plain words>
---

# /triage $ARGUMENTS

You evaluate the request; you do **not** write app code here.

1. Run `python3 scripts/harness/harness.py status` and read `_docs/architecture.md`.
2. Delegate to the **`request-analyst`** subagent with the request text and the status output.
   It returns: classification, affected spec (if any), proposed feature name, draft acceptance
   criteria, risks, open questions, and a recommendation.
3. Present the recommendation to the human in a few lines and ask only the open questions that
   change the route.
4. Route (after the human agrees):
   - **New feature** → `feature` spec. **Bug** → `bugfix` spec. Tell them the exact two steps:
     1. `python3 scripts/harness/harness.py branch <feature|bugfix> <spec-name>` (from a clean,
        green `main`; it refuses otherwise),
     2. then type `/new-spec <feature|bugfix> <spec-name> [short description]`.
     Never run the spec-building steps yourself here: `/new-spec` is human-typed so its
     pre-start gates (branch, clean tree, green record) always run.
   - **Change to an open spec (DRAFT/READY/IN_PROGRESS)** → on that spec's branch
     (`<kind>/<spec-name>`; `add-slice` refuses elsewhere) delegate to `spec-planner` to add the
     acceptance criteria and a new slice: `python3 scripts/harness/harness.py add-slice <f> --title "..."`.
     Changed or added criteria must be approved again by the human (`/approve-spec <f>`) before
     the next slice starts. Never from a slice chat: slice chats cannot change the spec.
   - **Change/bug in a COMPLETE spec** → new spec (`feature` or `bugfix`; completed specs are never reopened).
   - **Question / docs only** → answer; update `_docs/` if useful.
5. Close with the exact next command the human should type.
