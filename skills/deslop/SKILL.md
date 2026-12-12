---
name: deslop
description: Cut slop (narrating comments, guards on trusted paths, type escapes, speculative structure, churn) from a branch's diff before commit or PR. Use when asked to deslop or clean up a diff, and before opening a PR.
---

# Deslop

A fresh `deslop` agent edits the diff, so the reviewer is never the author.

1. **Scope.** The default is everything the branch changed against its base, committed or not:

   ```sh
   git fetch -q origin
   base="$(git rev-parse --abbrev-ref origin/HEAD 2>/dev/null || echo origin/main)"
   git diff "$(git merge-base "$base" HEAD)"
   ```

   Use a narrower command when the user names files, commits, or a base branch. An empty diff ends the skill with "nothing to deslop".
2. **Checkpoint.** If the working tree is dirty, make a `WIP` commit, so `git diff` after step 3 shows only the agent's edits.
3. **Dispatch.** Spawn the `deslop` agent (`~/.claude/agents/deslop.md`) with the repo path and the scope command, written with the resolved merge-base commit. When the session has no `deslop` agent type, spawn a general-purpose agent whose brief opens with "Read ~/.claude/agents/deslop.md and follow it as your instructions." Done when its report arrives.
4. **Review.** Read `git diff` of the agent's edits. Revert any edit that changes behaviour or reaches outside the scope.
5. **Verify.** Run the project's formatter, linter, type checker, and tests, plus any verification its `CLAUDE.md` / `AGENTS.md` requires for the areas the diff touches. Done when they pass on the cleaned tree.
6. **Report.** Lines changed (`git diff --shortstat`), the agent's **Workarounds**, **Bugs** and **Seen outside scope** lists, and the check output. Leave the edits uncommitted for the user.
