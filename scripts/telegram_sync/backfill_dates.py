"""Fill in the publication date of recordings that don't have one yet.

The date is taken from the recording's Telegram post (the `url` field), so
the «Новое на сайте» block on the home page can show the newest recordings.
Recordings that already have a date are left alone. Run once from
Actions → Backfill recording dates; new recordings get their date from sync.py.

Environment: the same Telegram variables as sync.py
(TG_API_ID, TG_API_HASH, and TG_BOT_TOKEN or TG_SESSION, TG_CHANNEL).
"""
import argparse
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from site_update import dump_yaml, load_yaml  # noqa: E402


def post_ids(recs, channel):
    """{recording id: Telegram post id} for recordings without a date."""
    pattern = re.compile(rf"^https://t\.me/{re.escape(channel)}/(\d+)")
    ids = {}
    for rec in recs:
        if rec.get("date"):
            continue
        m = pattern.match(rec.get("url") or "")
        if m:
            ids[rec["id"]] = int(m.group(1))
    return ids


def apply_dates(recs, dates):
    """Set `date` (a datetime.date) right after `url`. Returns the changed ids."""
    changed = []
    for i, rec in enumerate(recs):
        day = dates.get(rec["id"])
        if not day or rec.get("date"):
            continue
        new = {}
        for k, v in rec.items():
            new[k] = v
            if k == "url":
                new["date"] = day
        new.setdefault("date", day)
        recs[i] = new
        changed.append(rec["id"])
    return changed


async def fetch_dates(ids, channel):
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    bot_token = os.environ.get("TG_BOT_TOKEN")
    client = TelegramClient(StringSession(os.environ.get("TG_SESSION") or ""),
                            int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    await client.start(bot_token=bot_token) if bot_token else await client.connect()
    dates = {}
    async with client:
        items = list(ids.items())
        for start in range(0, len(items), 100):
            chunk = items[start:start + 100]
            msgs = await client.get_messages(channel, ids=[pid for _, pid in chunk])
            for (rid, pid), msg in zip(chunk, msgs):
                if msg:
                    dates[rid] = msg.date.date()
                else:
                    print(f"{rid}: post #{pid} not found")
    return dates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--report", default="telegram_sync_report.md")
    args = ap.parse_args()

    channel = os.environ.get("TG_CHANNEL", "dilettante_voiceover")
    path = os.path.join(args.root, "_data", "recordings.yml")
    data = load_yaml(path)
    recs = data["recordings"]
    ids = post_ids(recs, channel)
    print(f"{len(ids)} recording(s) without a date have a Telegram post")
    dates = asyncio.run(fetch_dates(ids, channel))
    changed = apply_dates(recs, dates)
    dump_yaml(path, data)

    missing = [r["id"] for r in recs if not r.get("date")]
    lines = [f"Добавлены даты публикации из Telegram для {len(changed)} записей."]
    if missing:
        lines.append("")
        lines.append(f"Без даты остались ({len(missing)}): у них нет ссылки на пост, "
                     "или пост не найден. Дату можно вписать вручную полем `date: ГГГГ-ММ-ДД`.")
        lines += [f"- `{rid}`" for rid in missing]
    with open(args.report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
