# skills

Agent skills for Claude Code and Codex. Each skill is a folder under `skills/` with a `SKILL.md`; nothing here depends on another skill repository.

| Skill | What it does |
| --- | --- |
| `review-pr` | Reviews a pull request with proof: keeps only bugs a test proves against the base, checks fixes against the suite, and drops standards or spec findings whose quotes do not match. |
| `commit-changes` | Groups working-tree changes into small, logically related commits under your own git identity. |
| `confer-with-codex` | Loops a plan or design question through a separate Codex agent until it is accepted. |
| `pr-comments` | Triages and addresses review comments on the current branch's pull request. |
| `conflict` | Resolves merge, rebase, cherry-pick, revert or stash conflicts by reconstructing each side's intent. |
| `deslop` | Cuts narrating comments, trusted-path guards, type escapes and speculative structure from a branch's diff. Uses `agents/deslop.md`. |

## Install

```sh
git clone git@github.com:maybejared/skills.git ~/repos/skills
~/repos/skills/install.sh
```

`install.sh` symlinks each skill into `~/.agents/skills` (Codex) and `~/.claude/skills` (Claude Code), and each agent into `~/.claude/agents`. It never replaces a real folder; move one away and rerun. Pulling the repo updates every linked skill.

## Requirements

1. `review-pr`: `python3`, `git`, `gh`, and the `claude` or `codex` CLI. Per-repo test settings live outside this repo in `~/.config/review-pr/repos/` or a repo's own `.agents/review/`; see its `SKILL.md`.
2. `pr-comments`: `gh`.
3. `confer-with-codex`: the `codex` CLI.

## Tests

```sh
python3 -I -m unittest discover -s skills/review-pr/tests
```
