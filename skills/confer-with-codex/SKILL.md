---
name: confer-with-codex
description: Confer with a separate Codex agent on a proposed plan or open design question, looping review cycles until the plan is accepted. Use when the user asks to confer with, consult, or get a second opinion from Codex, or wants a plan stress-tested by another agent before acting on it.
---

Codex is a **peer reviewer**, not an authority. Its job is to find oversights, propose different approaches, and say whether the plan needs another cycle. Your job is to brief it fully, weigh each finding on its merits, and report the outcome to the user. The plan is acceptable only when the user says so.

## 1. Write the brief

Make a working directory with `mktemp -d` (or under the session scratchpad when one exists) and write `brief.md` there. Set `DIR` to that directory for each shell invocation that uses it. Codex starts cold: everything it needs lives in the brief or in files it can read. It runs in a read-only sandbox rooted at the current directory, so point at file paths rather than pasting code.

The brief contains:

1. **Situation**: the problem, why it matters now, and what triggered the plan.
2. **Environment**: repo, stack, relevant files and modules, runtime, deployment, and any constraints (deadlines, compatibility, conventions from `CLAUDE.md` / `AGENTS.md`).
3. **Goal and success criteria**: what done looks like, stated so it can be checked.
4. **The plan**: numbered steps, verbatim if one already exists in the conversation.
5. **Assumptions**: every assumption the plan rests on, each one stated explicitly.
6. **Already ruled out**: alternatives rejected and why, so Codex does not re-propose them blindly.
7. **Open questions**: what you or the user are unsure about, left for Codex to address.

If the user passed arguments, they name the plan or topic; otherwise use the plan under discussion. If the conversation lacks a fact the brief needs, look it up in the environment; ask the user only for decisions.

The brief is done when a cold reader could critique the plan without asking a single clarifying question.

## 2. Round 1

Append these reviewer instructions to the brief. Use the Codex CLI when the user specifies Codex. For a general second opinion, an available isolated reviewer can use the same brief and response format.

```
You are reviewing the plan above as a peer engineer. Read the referenced files to verify the plan's claims against the actual code. Respond with:

1. OVERSIGHTS: risks, missed cases, wrong assumptions, or claims the code contradicts. Cite file:line.
2. ALTERNATIVES: materially different approaches, with the trade-off against the current plan.
3. REQUIRED CHANGES: changes that must be made before you would accept the plan.
4. OPTIONAL CONSIDERATIONS: improvements that are not blocking.
5. Final line, exactly one of:
   VERDICT: ACCEPT
   VERDICT: REVISE

Use ACCEPT only when REQUIRED CHANGES is empty. Be specific and terse; skip praise.
```

```bash
codex exec -s read-only -C "$PWD" --skip-git-repo-check --json \
  -o "$DIR/round-1.md" - < "$DIR/brief.md" > "$DIR/round-1.jsonl"
```

Use a shell timeout that allows up to ten minutes, or poll the running command. The session id is the `thread_id` in the first line of `round-1.jsonl` (`{"type":"thread.started","thread_id":"..."}`). Keep it: later rounds resume this session so Codex retains its context. Run every later command from the same directory; `resume` has no `-C` flag.

## 3. Weigh the findings

Read `round-1.md`. For every finding, record one **disposition**:

1. **Adopt**: the finding holds. Revise the plan.
2. **Reject**: the finding is wrong or does not fit. Verify against the code before rejecting, and state the reason.
3. **Escalate**: the finding turns on a decision only the user can make (scope, priorities, trade-offs). Hold it for the report.

Every finding, optional considerations included, carries a disposition before the next round.

## 4. Further rounds

Rounds are numbered by Codex call: round 1 is the brief, so the first response is `round-2-response.md`, producing `round-2.md`. If the verdict is `REVISE`, write `round-N-response.md` containing the revised plan and the disposition of each finding with reasons, ending with: "Re-review the revised plan. Same response format and final VERDICT line." For an isolated reviewer, send the response to the same reviewer or include the prior findings when starting a new session. For the Codex CLI, resume:

```bash
codex exec resume -c sandbox_mode='"read-only"' --json \
  -o "$DIR/round-N.md" <thread_id> - < "$DIR/round-N-response.md" > "$DIR/round-N.jsonl"
```

Weigh the new findings as in step 3. Stop when either:

1. The reviewer returns `VERDICT: ACCEPT`, or
2. round 3 has completed (three reviews in total).

A rejected finding that Codex repeats with new evidence gets weighed again; one repeated without new evidence stays rejected and becomes an unresolved disagreement.

## 5. Report to the user

Report in this structure:

1. **Outcome**: final verdict and the number of rounds.
2. **Final plan**: the revised plan, numbered.
3. **Changes made**: each adopted finding and what it changed, grouped by round.
4. **Rejected findings**: each with the reason.
5. **Needs your decision**: escalated findings and unresolved disagreements, each with both positions and a recommendation.
6. **Transcript**: the path to `$DIR`.

Then wait for the user to accept the plan or direct another cycle. Another cycle resumes the same `thread_id`.
