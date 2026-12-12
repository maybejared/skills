#!/usr/bin/env bash
# Dump review threads, reviews, and conversation comments for the current branch's PR.
set -euo pipefail

pr=$(gh pr view --json number --jq .number)
repo=$(gh repo view --json owner,name --jq '.owner.login + " " + .name')
read -r owner name <<<"$repo"

gh api graphql -F owner="$owner" -F name="$name" -F pr="$pr" -f query='
query($owner: String!, $name: String!, $pr: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $pr) {
      number title url baseRefName headRefName body
      additions deletions changedFiles
      reviews(first: 100) {
        nodes { author { login } state body submittedAt }
      }
      comments(first: 100) {
        nodes { author { login } body createdAt url }
      }
      reviewThreads(first: 100) {
        nodes {
          id isResolved isOutdated path line originalLine
          comments(first: 50) {
            nodes { author { login } body diffHunk createdAt url }
          }
        }
      }
    }
  }
}' --jq 'def clean: gsub("<!--[\\s\\S]*?-->"; "")
    | gsub("<picture>[\\s\\S]*?</picture>|<img[^>]*>"; "")
    | gsub("<details>\\s*<summary>[^<]*(Prompt|Committable suggestion)[^<]*</summary>[\\s\\S]*?</details>"; "")
    | gsub("</?(dl|dd|br|blockquote|h6|sub)[^>]*>"; "")
    | gsub("\\n\\s*\\n(\\s*\\n)+"; "\n\n");
  .data.repository.pullRequest | {
  number, title, url, base: .baseRefName, head: .headRefName, body: (.body | clean),
  size: {additions, deletions, changedFiles},
  reviews: [.reviews.nodes[] | select(.body != "") | {author: .author.login, state, body: (.body | clean)}],
  conversation: [.comments.nodes[] | {author: .author.login, body: (.body | clean), url}],
  threads: [.reviewThreads.nodes[] | {
    id, resolved: .isResolved, outdated: .isOutdated, path, line: (.line // .originalLine),
    diffHunk: .comments.nodes[0].diffHunk,
    comments: [.comments.nodes[] | {author: .author.login, body: (.body | clean), url}]
  }]
}'
