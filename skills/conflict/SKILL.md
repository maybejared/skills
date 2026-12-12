---
name: conflict
description: Resolve git conflicts from a merge, rebase, cherry-pick, revert, or stash apply by reconstructing each side's intent; asks the user when intent conflicts or is unclear. Use for /conflict, "merge conflict", "rebase conflict", or unmerged (UU/AA/DU) paths in git status.
---

# Conflict

Resolve each conflict hunk from the **intent** of both sides, never by picking a side wholesale. A hunk is resolved only when the result keeps every intent that still applies, or the user has chosen between intents that cannot coexist.

## 1. Orient

```sh
git status
git ls-files -u | cut -f2 | sort -u
for op in MERGE_HEAD REBASE_HEAD CHERRY_PICK_HEAD REVERT_HEAD rebase-merge rebase-apply; do
  p="$(git rev-parse --git-path "$op")"; [ -e "$p" ] && echo "$op"
done
```

Done when the operation and the full list of conflicted paths are known. No operation in progress and no unmerged paths ends the skill with "no conflict".

Side naming depends on the operation:

| Operation | `ours` / stage 2 | `theirs` / stage 3 |
| --- | --- | --- |
| merge | current branch | branch being merged (`MERGE_HEAD`) |
| rebase | upstream being rebased onto | commit being replayed (`REBASE_HEAD`) |
| cherry-pick, revert | current branch | picked or reverted commit |
| stash apply/pop | current tree | stash |

## 2. Gather intent

For every conflicted path:

1. Read the three versions: `git show :1:<path>` (base), `:2:<path>` (ours), `:3:<path>` (theirs). A missing stage means that side added or deleted the file.
2. Read the history that produced each side: `git log --format='%h %s%n%b' <base>..<side> -- <path>`, where `<base>` is `git merge-base HEAD <other>`. For a rebase, `<other>` is `REBASE_HEAD`.
3. Follow references in those commits (ticket ids, PR numbers) when the message alone does not explain the change. Read callers and tests touched by the same commits.

Done when each hunk has a one-line intent for each side, sourced from a commit, ticket, or the code itself.

## 3. Classify each hunk

1. **Compatible**: both intents can hold at once (independent additions, one side reformats while the other edits, one side renames while the other changes the body). Combine them.
2. **Superseded**: one side moved, renamed, or restructured code the other side edited. Re-apply the editing side's intent onto the new structure.
3. **Regenerable**: lockfiles, generated code, build output. Take either side, then regenerate with the project's own command (manifest, `justfile`, `Makefile`, `CLAUDE.md`).
4. **Contested**: the intents contradict (different behaviour for the same case, modify vs delete, two values for one constant), or an intent could not be sourced in step 2. Ask.

Ask with `AskUserQuestion`, one question per contested hunk, batched up to four at a time. Each question states the path, both versions in a few lines, each side's sourced intent, and a recommended option first when the evidence favours one. Binary files are always contested.

## 4. Resolve

1. Edit each file to its resolution. Remove every marker.
2. Hunt **semantic conflicts**: code that merged cleanly but breaks once combined (a call to a function the other side renamed, a new use of a removed field). Search for every symbol either side renamed, removed, or re-signatured.
3. Check:

   ```sh
   git diff --check
   git grep -nE '^(<<<<<<<|=======|>>>>>>>|\|\|\|\|\|\|\|)( |$)' -- <paths>
   ```

4. Run the project's formatter, build, and tests for the touched areas, plus any verification its `CLAUDE.md` / `AGENTS.md` requires.
5. `git add` each resolved path.

Done when `git ls-files -u` is empty and the checks pass. Report failures as they are; a failure caused by the resolution sends the hunk back to step 3.

## 5. Report

Per hunk: path, classification, resolution, and the sourced intent behind it. Then the check output, and any semantic conflicts fixed outside the marked hunks.

Leave the operation paused. Name the continue command (`git merge --continue`, `git rebase --continue`, `git cherry-pick --continue`, `git revert --continue`) and run it only when the user asks. A rebase that stops again on a later commit restarts this skill at step 1.
