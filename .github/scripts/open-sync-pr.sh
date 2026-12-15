#!/usr/bin/env bash
# Commit changes on $BRANCH, push, and open (or update) its pull request.
# Args: branch, PR title, report file (body text), commit message.
set -euo pipefail
BRANCH="$1"; TITLE="$2"; REPORT="$3"; MESSAGE="$4"
REPO="$GITHUB_REPOSITORY"

if [ ! -s "$REPORT" ]; then
  echo "Nothing new to publish."
  exit 0
fi

git add -A -- . ':!telegram_sync_report.md'
if git diff --cached --quiet; then
  echo "No changes."
  exit 0
fi
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit -q -m "$MESSAGE"
git push -f origin "HEAD:refs/heads/$BRANCH"

REPORT_TEXT=""
[ -f "$REPORT" ] && REPORT_TEXT="$(cat "$REPORT")"
RUN_URL="$GITHUB_SERVER_URL/$REPO/actions/runs/$GITHUB_RUN_ID"

PR=$(gh api "repos/$REPO/pulls?state=open&head=${GITHUB_REPOSITORY_OWNER}:$BRANCH" --jq '.[0].number // empty')
if [ -z "$PR" ]; then
  BODY="$(printf '%s\n\n%s\n\n_[Запуск](%s)_\n' \
    'Новые записи из Telegram. Аудио уже загружено на Internet Archive; после мержа они появятся на сайте и в подкасте. Проверь угаданные типы, теги и авторов, поправь прямо в этой ветке и мержи.' \
    "$REPORT_TEXT" "$RUN_URL")"
  gh api "repos/$REPO/pulls" -f title="$TITLE" -f head="$BRANCH" -f base=main -f body="$BODY" --jq .html_url
else
  OLD="$(gh api "repos/$REPO/pulls/$PR" --jq .body)"
  BODY="$(printf '%s\n\n%s\n\n_[Запуск](%s)_\n' "$OLD" "$REPORT_TEXT" "$RUN_URL")"
  gh api -X PATCH "repos/$REPO/pulls/$PR" -f body="$BODY" --jq .html_url
fi
