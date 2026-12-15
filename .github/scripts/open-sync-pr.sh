#!/usr/bin/env bash
# Commit changes on $BRANCH, push, and open (or update) its pull request.
# Args: branch, PR title, report file (body text), commit message,
# and optionally the opening line of a new PR's body.
#
# The commit is made through the GitHub API rather than `git push`, because
# commits created that way with the workflow token are signed by GitHub, and
# the main branch only accepts signed commits.
set -euo pipefail
BRANCH="$1"; TITLE="$2"; REPORT="$3"; MESSAGE="$4"
INTRO="${5:-Новые записи из Telegram. Аудио уже загружено на Internet Archive; после мержа они появятся на сайте и в подкасте. Проверь угаданные типы, теги и авторов, поправь прямо в этой ветке и мержи.}"
REPO="$GITHUB_REPOSITORY"

if [ ! -s "$REPORT" ]; then
  echo "Nothing new to publish."
  exit 0
fi

# The report file is in .gitignore, so a plain add leaves it out. (Excluding it
# with a ':!' pathspec makes git exit 1 because the path is ignored.)
git add -A -- .
if git diff --cached --quiet; then
  echo "No changes."
  exit 0
fi

PARENT=$(git rev-parse HEAD)
BASE_TREE=$(gh api "repos/$REPO/git/commits/$PARENT" --jq .tree.sha)

# One tree entry per changed file: a new blob, or null for a deleted file.
entries="[]"
while IFS= read -r -d '' status && IFS= read -r -d '' path; do
  if [ "$status" = "D" ]; then
    entry=$(jq -n --arg p "$path" '{path:$p, mode:"100644", type:"blob", sha:null}')
  else
    blob=$(base64 -w0 "$path" | jq -Rs '{content:., encoding:"base64"}' \
      | gh api "repos/$REPO/git/blobs" --input - --jq .sha)
    mode=$(git ls-files -s -- "$path" | cut -d' ' -f1)
    entry=$(jq -n --arg p "$path" --arg s "$blob" --arg m "$mode" '{path:$p, mode:$m, type:"blob", sha:$s}')
  fi
  entries=$(jq --argjson e "$entry" '. + [$e]' <<<"$entries")
done < <(git diff --cached --name-status -z --no-renames)

TREE=$(jq -n --arg b "$BASE_TREE" --argjson t "$entries" '{base_tree:$b, tree:$t}' \
  | gh api "repos/$REPO/git/trees" --input - --jq .sha)
COMMIT=$(jq -n --arg m "$MESSAGE" --arg t "$TREE" --arg p "$PARENT" '{message:$m, tree:$t, parents:[$p]}' \
  | gh api "repos/$REPO/git/commits" --input - --jq .sha)

if gh api "repos/$REPO/git/ref/heads/$BRANCH" >/dev/null 2>&1; then
  gh api -X PATCH "repos/$REPO/git/refs/heads/$BRANCH" -f sha="$COMMIT" -F force=true >/dev/null
else
  gh api "repos/$REPO/git/refs" -f ref="refs/heads/$BRANCH" -f sha="$COMMIT" >/dev/null
fi
echo "Committed $COMMIT to $BRANCH"

REPORT_TEXT="$(cat "$REPORT")"
RUN_URL="$GITHUB_SERVER_URL/$REPO/actions/runs/$GITHUB_RUN_ID"

PR=$(gh api "repos/$REPO/pulls?state=open&head=${GITHUB_REPOSITORY_OWNER}:$BRANCH" --jq '.[0].number // empty')
if [ -z "$PR" ]; then
  BODY="$(printf '%s\n\n%s\n\n_[Запуск](%s)_\n' \
    "$INTRO" \
    "$REPORT_TEXT" "$RUN_URL")"
  gh api "repos/$REPO/pulls" -f title="$TITLE" -f head="$BRANCH" -f base=main -f body="$BODY" --jq .html_url
else
  OLD="$(gh api "repos/$REPO/pulls/$PR" --jq .body)"
  BODY="$(printf '%s\n\n%s\n\n_[Запуск](%s)_\n' "$OLD" "$REPORT_TEXT" "$RUN_URL")"
  gh api -X PATCH "repos/$REPO/pulls/$PR" -f body="$BODY" --jq .html_url
fi
