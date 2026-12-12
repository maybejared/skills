---
name: commit-changes
description: "Group authorized working-tree changes into small, logically related commits, each with a one-sentence subject and an optional body, committed under the user's own git identity with no co-author trailers. Use whenever the user asks to commit their changes, commit everything, split or group changes into commits, clean up the working tree into commits, or says 'commit this' / 'make commits' / 'commit what I have', even if they do not mention grouping."
---

# Commit Changes

Commit only the changes the user authorizes. Group them into small, focused commits. If a merge is in progress, verify its resolution and commit it as a single merge once authorized.

## Authorship

Commits are the user's work, made through their account. Run plain `git commit` so git uses the configured `user.name` and `user.email`.

1. Never add a `Co-Authored-By:` trailer, a "Generated with" line, or any other attribution.
2. Never pass `--author`, `-c user.name`, `-c user.email`, or set `GIT_AUTHOR_*` / `GIT_COMMITTER_*`.
3. Never pass `--no-verify`. If a hook fails, fix the cause or stop and report it.

## Workflow

1. Inspect state.
   1. `git status --porcelain=v1 -uall` for modified, deleted, renamed, and untracked files.
   2. `git diff` and `git diff --cached` for content. Read untracked files directly.
   3. `git log --format=%s -20` to learn the repo's message style.
   4. `git branch --show-current`. If on the default branch (`main`/`master`), stop and ask before committing.
2. Exclude risky files. Do not commit `.env*`, credentials, private keys, `.claude/settings.local.json`, build output, or large binaries that look accidental. List anything skipped in the final report.
3. Group changes. One commit per logical concern: a feature, a fix, a refactor, a config change, a dependency bump, formatting-only changes, docs. Guidelines:
   1. Keep a change and its tests in the same commit.
   2. Keep formatting or whitespace-only edits separate from behavior changes.
   3. Put lockfile changes with the manifest change that caused them.
   4. If one file holds unrelated hunks, split it with `git apply --cached` on a patch containing only the relevant hunks (or use patch staging if your interface supports it). If hunks are too entangled to split cleanly, keep the file in the most fitting commit.
   5. Order commits so each one builds on the previous (e.g., new module before the code that imports it).
4. Inspect the index and unstage only authorized paths that need regrouping. If unrelated staged changes prevent a focused commit, ask how to proceed. Then for each group:
   1. Stage only that group's paths or hunks.
   2. Check `git diff --cached --stat` matches the intent.
   3. Commit with `git commit -m "<subject>"`, adding a second `-m "<body>"` when a body is warranted.
5. Verify. `git status` must show only excluded or out-of-scope changes. `git log --format='%h %an <%ae>%n%B' -<N>` must show the user's identity and no trailers.

## Message format

Subject: one sentence, imperative mood, no trailing period, no trailers. Describe what the commit changes, not how. Match the repo's existing style (prefixes such as `feat:` only if the log already uses them). Aim for under 72 characters.

Body: optional. Add one only when the why is not evident from the subject and diff: a decision, trade-off, rejected alternative, or non-obvious constraint. Separate it from the subject with a blank line, wrap at 72 characters, and keep it to a few sentences. Omit it for self-explanatory changes.

Examples:
1. `Add retry logic to network client`
2. `Fix off-by-one in ring buffer wraparound`
3. `Rename session store module to sessions`
4. `Reformat parser with project formatter`

Example with a body:
```
Split conversion models into ink, geometry, page and conversion packages

FrontmatterTarget keeps its own notePath and baseSourceHash because a
Base row can edit the frontmatter of a different note.
```

## Report

After committing, output a numbered list of commits (short hash and subject) and any skipped files with the reason. Do not push.
