---
name: approve-spec
description: HUMAN ONLY. Approves the acceptance criteria (definition of done) of a spec, point by point, so its first slice may start — or re-approves them after they changed. Usage /approve-spec [spec-name] [note]
argument-hint: [spec-name] [note]
disable-model-invocation: true
---

# /approve-spec $ARGUMENTS

The human has just typed this command: that is their approval. The prompt hook checked the
criteria are complete and issued a one-time approval token (or refused — then relay the refusal
with its fix and stop).

1. Show every criterion exactly as it will be approved:
   `python3 scripts/harness/harness.py criteria [--feature <f>]` (id, slice, wording).
2. Ask with `AskUserQuestion`: "Approve these N acceptance criteria as the definition of done?"
   (Approve all / Change something). On **Change something**: stop; the human edits the spec
   (outside any slice chat) and types `/approve-spec` again.
3. On **Approve all**: `python3 scripts/harness/harness.py approve-plan <f> --note "<note>"`.
   It records who approved which criteria and a digest of their wording; any later change to the
   criteria blocks new slices until they are approved again.
4. Show `git status --short` and ask with `AskUserQuestion`: "Commit the approved spec?"
   (Commit / Not yet). On **Commit**:
   `git add _spec/<f> && git commit -m "spec(<f>): acceptance criteria approved"`.
   Slices refuse to start on a dirty tree.
5. Tell the human the next step: a **new chat** with `/build-slice <next>`.

Never invoke this on your own initiative and never run `approve-plan` without this command.
