#!/usr/bin/env bash
# Symlink every skill and agent in this repo into Claude Code and Codex.
set -euo pipefail
repo="$(cd "$(dirname "$0")" && pwd)"

link() {
    local source="$1" target="$2"
    mkdir -p "$(dirname "$target")"
    if [ -e "$target" ] && [ ! -L "$target" ]; then
        echo "skip $target: exists and is not a symlink; move it away and rerun"
        return
    fi
    ln -sfn "$source" "$target"
    echo "linked $target"
}

for skill in "$repo"/skills/*/; do
    name="$(basename "$skill")"
    link "${skill%/}" "$HOME/.agents/skills/$name"
    link "${skill%/}" "$HOME/.claude/skills/$name"
done
for agent in "$repo"/agents/*.md; do
    link "$agent" "$HOME/.claude/agents/$(basename "$agent")"
done
