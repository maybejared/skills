---
name: review-pr
description: Review a GitHub pull request with proof. Finds bugs and keeps only those a test proves (fails on the PR, judged against the base by a script), optionally fixes them under a checked patch, and adds Standards and Spec findings that must cite docs or code word for word. Self-contained: needs only python3, git, gh, and the claude or codex CLI. Use when asked to review a PR, prove bugs in a PR, or run review evaluations on open PRs. Works from Claude Code or Codex.
---

# Review PR

`review.py` runs the whole review. The agent invoking this skill runs the script, reads the report, and presents it. Scripts, not models, decide what stands:

1. A bug stands when its test fails on the PR head and the gate in `gates.py` accepts the head and base runs.
2. A fix stands when the proof passes, the suite has no new failures, and no protected path changed.
3. A standards or spec finding stands when its quotes are found in the cited files or the PR text.

## Run

From inside the repository:

```sh
python3 -I <this skill's folder>/review.py run <pr> --agent claude   # or --agent codex
```

1. `--no-fix` skips the fix stage. `--model` and `--effort` pass through to the CLI.
2. The report is printed as a path: `<worktrees>/review-<pr>-run/<agent>/report.md`; worktrees are `review-<pr>-<agent>-{base,head,fix}`, with `report.json` and per-stage logs beside it. Worktrees live in `$REVIEW_WORKTREES`, default `~/repos/worktrees/<repo>`.
3. A run takes many minutes: each proof runs the repo's tests 4 times. Run it in the background.
4. `review.py clean <pr>` removes the review worktrees and run files.
5. `review.py run --head <ref> [--base main]` reviews a local ref with no PR, for evaluations with planted bugs; title and body come from the ref's commit.

## Post

Only when the user asks to post: `review.py post <pr> --dry-run` shows the payload; without `--dry-run` it posts one COMMENT review. It never approves, requests changes or pushes.

## Repository adapter

The script needs to know how a repo runs its tests. Lookup order:

1. `<repo>/.agents/review/adapter.json`.
2. `~/.config/review-pr/repos/<owner>-<repo>.json` (or `$REVIEW_PR_HOME/repos/`), used only with `"approved": true`.
3. Neither: run `review.py setup`; it drafts the cached adapter with `"approved": false`. Show it to the user; they approve it.

The adapter's `suite` and `single` commands must write JUnit XML matching `results` and rerun tests every time. Files not under a suite's `paths` yield "unprovable" findings.

## Repository overrides

A repo with bespoke needs adds files under `<repo>/.agents/review/`; each replaces the global one, and anything absent falls back:

1. `stages/<find|prove|fix|standards>.md`: stage prompt. Placeholders are `{{name}}`, as in `stages/`.
2. `gates.py`: defines `proof_rule` and/or `fix_rule` with the signatures in `gates.py` here.

The report's Sources section lists which files were used.

## Tests

```sh
python3 -I -m unittest discover -s <this skill's folder>/tests
```
