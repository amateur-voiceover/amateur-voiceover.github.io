#!/usr/bin/env bash
# Upload the audio of posts that are on the site but not yet on Internet Archive,
# from your own computer instead of GitHub (archive.org trusts it more).
# Run from the repository folder:   bash scripts/telegram_sync/upload_local.sh
#
# Uses your `ia configure` login for Internet Archive. Telegram values are the
# same as the GitHub secrets; it asks for any that are not set.
# Changes no site files. Afterwards set `ia_paused: false` in
# _data/telegram_sync.yml: the next sync finds the files already uploaded and
# adds the players and podcast episodes.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
git pull --ff-only -q || echo "(could not update from GitHub; using the local copy)"

for v in TG_API_ID TG_API_HASH TG_BOT_TOKEN; do
  if [ -z "${!v:-}" ]; then
    read -r -s -p "$v: " val; echo
    export "$v=$val"
  fi
done

VENV="${TMPDIR:-/tmp}/dv-telegram-sync-venv"
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q -r scripts/telegram_sync/requirements.txt
MIN_AGE_HOURS=0 "$VENV/bin/python" scripts/telegram_sync/sync.py --root . --upload-only
