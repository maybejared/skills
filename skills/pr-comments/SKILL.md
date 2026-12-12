---
name: pr-comments
description: "Triage and address review comments on the current branch's PR."
---

Use this skill when the user explicitly requests it. Work through the review feedback on the open PR for the current branch. The goal is a PR that gets better without growing: fix what matters, at the right depth, and leave the rest with a stated reason.

This skill is local only. Read from GitHub; never post replies, resolve threads, push, or commit.

## 1. Gather

From the repo root, run `scripts/fetch-pr-comments.sh` using its path relative to this skill directory. It returns the PR metadata, size, reviews, conversation comments, and inline review threads as JSON, with bot markup and duplicated fix prompts stripped. If no PR exists for the branch or `gh` is not authenticated, stop and say so.

Review bodies are a source of items, not just a summary. Bots such as CodeRabbit put nitpicks and comments on lines outside the diff there, never in threads. Bot walkthrough and summary comments in the conversation carry no actionables; skip them.

Then load the PR's own scope: `git diff <base>...HEAD --stat` and the PR body. Scope is judged against this diff, not against the codebase.

Done when every thread, review body, and conversation comment is loaded and the diff scope is known.

## 2. Triage

Read each thread as a whole discussion, not just its first comment. Later replies often retract, narrow, or settle the original point. Skip threads that are resolved, or outdated and no longer apply to the current code. On a re-run, also check the working tree: an item already fixed by uncommitted changes is marked `done`, not triaged again. Treat bot reviewers (CodeRabbit, linters) as suggestions to verify against the code, not as reviewer intent.

Open the referenced code for every remaining item before judging it. A comment is only as right as the code it points at. When a claim is cheap to prove (a compile error, a failing input, a reachable code path), prove it: run the build or a quick check. Record the **evidence** for each item: `confirmed` (reproduced), `read` (confirmed by reading code), or `unverified`. An `unverified` item cannot be a `blocker`.

Classify each item on four axes:

1. **Kind**: actionable change, question, discussion, or praise. Questions get an answer, not a code change, unless the answer reveals a defect.
2. **Severity**: `blocker` (correctness, security, data loss, broken contract), `should-fix` (real cost to readability or maintenance), or `nit` (taste, style, naming the formatter does not enforce). Re-derive severity from impact; a reviewer's or bot's label is input, not the answer. A race whose only effect corrects itself on the next request is a nit, whatever it is labelled. Decide **worth it**: does the fix's value exceed its diff cost and review churn? Most nits are not, unless trivial and inside lines this PR already touches.
3. **Scope**: `in-diff` (lines this PR changed), `adjacent` (same files, untouched lines), or `cross-cutting` (other modules, shared APIs, repo-wide patterns). Adjacent and cross-cutting fixes are **scope bleed**: they enlarge the PR and its review burden. Default them to a follow-up unless the PR is incorrect without them.
4. **Depth**: is the comment pointing at a **symptom** or the **root cause**? Ask why the problem exists. Signals of a symptom:
   1. Several threads cluster on the same function, type, or flow.
   2. The suggested fix adds a guard, special case, flag, or retry around a value that should not be wrong in the first place.
   3. The fix would be repeated at every call site.
   4. The reviewer's suggestion works but fights the existing design.

   When a symptom is found, name the root cause. Then decide: the root-cause fix belongs in this PR if it stays in-diff; otherwise apply the smallest correct fix now and record the root cause as a follow-up. A **bandaid** is a fix that silences the comment while leaving the cause in place; never propose one without naming it as such.

Assign each item a verdict: `address`, `answer`, `defer` (follow-up), `decline` (with reason), or `done` (already fixed locally).

Done when every item has all four axes and a verdict, and every `symptom` names its root cause.

## 3. Report

Print the triage as a table, highest severity first:

```
| # | Where | Reviewer | Summary | Severity | Scope | Depth | Evidence | Verdict | Reason |
```

Below the table:

1. **Root causes**: each one found, the threads it explains, and whether it is fixed here or deferred.
2. **Answers**: a draft response for each `answer` item.
3. **Deferred**: one line per follow-up, phrased as an issue title.
4. **Declined**: the reason for each, phrased so the user can paste it as a reply.

## 4. Plan

If nothing is `address`, stop after the report.

Otherwise draft a plan for the `address` items. For each, state the change, the files touched, and the test that will reproduce it. Group items that share a root cause into one change. Choose the simplest change that removes the cause: no new abstractions, options, or error handling the comment did not call for. Flag any planned change that leaves the PR's current diff scope.

Wait for the user to approve or edit the plan. The user may move items between verdicts.

## 5. Address

Implement the approved plan test-first. For each defect, write the test that reproduces it and watch it go **red**, then fix until it goes green. A new test that passes before the fix did not reproduce the defect: report it as a regression guard and recheck the claim.

After the changes, run the project's formatter, linter, type checker, and tests as documented in its manifest and CI config. If the project has its own verification skills that cover the touched area (launching the service, checking path policy), run them too.

When a check fails, find out whether this work caused it: run the same check on `HEAD` in a temporary worktree (`git worktree add <tmp> HEAD`, then `git worktree remove <tmp>`) and compare. Use a worktree, not `git stash`; popping a stash drops staged renames. Fix only failures this work introduced. Failures that already exist on the PR are reported, not fixed, since fixing them is scope bleed.

Done when every approved item is implemented, all checks have run, and the final report maps each item number to: fixed (with file:line and the test that covers it), or not fixed (with why). Report check results as they are, separating new failures from failures already on the PR. Leave changes uncommitted.
