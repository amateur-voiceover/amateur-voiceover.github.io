"""Pick up new audio posts from the Telegram channel.

For each new post with audio it uploads the files to Internet Archive and
updates the site's data files. The GitHub workflow then opens a pull request.

Environment:
  TG_API_ID, TG_API_HASH               app credentials from my.telegram.org
  TG_BOT_TOKEN                         a bot that is an admin of the channel, or
  TG_SESSION                           a Telegram account session (see login.py)
  IA_ACCESS_KEY, IA_SECRET_KEY         Internet Archive S3 keys
  TG_CHANNEL                           channel username (default dilettante_voiceover)
  MIN_AGE_HOURS                        leave posts younger than this for the next run (default 2)
"""
import argparse
import json
import asyncio
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from site_update import SiteData, ia_download_url, name_in_existing_item  # noqa: E402


def audio_of(msg):
    """Audio info for a message with an audio file, else None."""
    f = msg.file
    if not f or not (f.mime_type or "").startswith("audio/"):
        return None
    if getattr(msg, "voice", None):
        return None
    title = f.title
    if not title:
        title = os.path.splitext(f.name or "")[0] or None
    return {
        "msg_id": msg.id,
        "title": title,
        "performer": f.performer,
        "duration": int(f.duration or 0),
        "size": int(f.size or 0),
        "ext": (f.ext or ".mp3").lower(),
    }


async def new_messages(client, channel, after_id, bot):
    """Messages after after_id, oldest first.

    Bots may not read channel history, but they may fetch messages by id,
    so a bot walks the ids upward until it finds a stretch with no messages.
    """
    if not bot:
        async for msg in client.iter_messages(channel, min_id=after_id, reverse=True):
            yield msg
        return
    batch, next_id, empty = 50, after_id + 1, 0
    while empty < 3:  # 150 ids in a row without a message: we're past the end
        ids = list(range(next_id, next_id + batch))
        found = [m for m in await client.get_messages(channel, ids=ids) if m]
        empty = 0 if found else empty + 1
        for msg in found:
            yield msg
        next_id += batch


async def read_posts(client, channel, after_id, min_age, bot=False):
    """New posts, oldest first. A post is one message or one album."""
    cutoff = datetime.now(timezone.utc) - min_age
    posts, current, current_group = [], None, None
    async for msg in new_messages(client, channel, after_id, bot):
        if msg.date > cutoff:
            break  # too fresh: the album may still be growing or being edited
        gid = msg.grouped_id
        if current is None or gid is None or gid != current_group:
            current = {"msgs": [], "caption": "", "date": msg.date.isoformat()}
            posts.append(current)
            current_group = gid
        current["msgs"].append(msg)
        if msg.message:
            current["caption"] = (current["caption"] + "\n" + msg.message).strip()
    # Drop a trailing album that might continue past the cutoff.
    if posts and current_group is not None and len(posts[-1]["msgs"]) < 10:
        last = posts[-1]["msgs"][-1]
        nxt = await client.get_messages(channel, ids=last.id + 1)
        if nxt and nxt.grouped_id == current_group:
            posts.pop()
    return posts


def _ia_keys(keys):
    # Without keys the `ia configure` login on this computer is used.
    return dict(access_key=keys[0], secret_key=keys[1]) if all(keys) else {}


def place_in_existing_item(up, site, keys):
    """Give the file a name that sorts after the item's own files (the
    archive.org player orders by name), and point the episode at it."""
    import internetarchive
    if up["new_item"]:
        return
    item = internetarchive.get_item(up["ia_id"], **({"config": {"s3": {
        "access": keys[0], "secret": keys[1]}}} if all(keys) else {}))
    if not item.exists:
        return
    originals = [f for f in item.files if f.get("source") == "original"]
    names = [f["name"] for f in originals]
    title = (up.get("file_metadata") or {}).get("title")
    earlier = [f["name"] for f in originals if f["name"] == up["filename"]
               or (title and f.get("title") == title and f["name"].lower().endswith(".mp3"))]
    name = earlier[0] if earlier else name_in_existing_item(names, up["filename"], up.get("name_title"),
                                 up.get("author"), up.get("part"))
    mp3s = sorted(n for n in names if n.lower().endswith(".mp3"))
    if not earlier:  # (a file uploaded earlier keeps its place)
        up["track"] = f"{len(mp3s) + 1:02d}"
    if not earlier and mp3s and name <= mp3s[-1]:
        site.report.append(f"  - проверить порядок файлов в https://archive.org/details/{up['ia_id']}"
                           f" (новый файл «{name}» может встать не в конец)")
    if name != up["filename"]:
        up["filename"] = name
        for e in site.episodes["episodes"]:
            if e.get("guid") == up.get("guid"):
                e["audio_url"] = ia_download_url(up["ia_id"], name)


def ia_upload(up, path, keys):
    import internetarchive
    # checksum=True skips files already in the item, so re-runs are cheap.
    # Creating an item is tried once: archive.org answers 503 to suspected
    # spam too, and retrying that looks even more like spam.
    kwargs = dict(checksum=True, verbose=True, **_ia_keys(keys))
    if up["new_item"]:
        kwargs["metadata"] = up["metadata"]
    else:
        kwargs.update(retries=10, retries_sleep=30)
    responses = internetarchive.upload(up["ia_id"], files={up["filename"]: path}, **kwargs)
    for r in responses:
        r.raise_for_status()
    meta = dict(up.get("file_metadata") or {})
    if up.get("track"):
        meta["track"] = up["track"]
    if meta:
        FILE_METADATA.append((up["ia_id"], up["filename"], meta))


# Title, author and track per uploaded file, set at the end of the run:
# archive.org only accepts them once the upload task has put the file in place.
FILE_METADATA = []


def set_file_metadata(keys, tries=20, wait=30):
    import internetarchive
    for ident, name, meta in FILE_METADATA:
        for _ in range(tries):
            try:
                r = internetarchive.modify_metadata(ident, metadata=meta, target=f"files/{name}",
                                                    **_ia_keys(keys))
                if r.status_code == 200 or "no changes" in r.text:
                    break
                print(f"File metadata for {name} not accepted yet: {r.status_code}")
            except Exception as exc:
                print(f"File metadata for {name}: {exc}")
            time.sleep(wait)
        else:  # the audio is in; the labels are cosmetic
            print(f"Gave up setting file metadata on {ident}/{name}")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--report", default="telegram_sync_report.md")
    ap.add_argument("--upload-only", action="store_true",
                    help="upload the audio of posts synced while Internet Archive was paused, "
                         "and change no site files (for running on your own computer)")
    ap.add_argument("--dry-run", action="store_true",
                    help="read Telegram and show what would change, without downloading or uploading")
    args = ap.parse_args()

    from telethon import TelegramClient
    from telethon.sessions import StringSession

    channel = os.environ.get("TG_CHANNEL", "dilettante_voiceover")
    min_age = timedelta(hours=float(os.environ.get("MIN_AGE_HOURS", "2")))
    site = SiteData(args.root, channel)
    after_id = int(site.state.get("last_message_id") or 0)
    # ia_paused: true in _data/telegram_sync.yml syncs the site only (for when
    # Internet Archive refuses uploads). Once it is set back to false, the next
    # run goes over the posts synced meanwhile again and uploads their audio.
    # ia_paused: new_items uploads only into Internet Archive items that already
    # exist (archive.org may refuse new items) and re-checks the paused posts
    # on every run; already uploaded files are skipped without downloading.
    paused = site.state.get("ia_paused")
    skip_new_items = paused == "new_items" and not args.upload_only
    skip_ia = paused is True and not args.upload_only
    if skip_new_items:
        site.state.setdefault("ia_backfill_from", after_id)
        after_id = min(after_id, int(site.state["ia_backfill_from"]))
        print(f"Internet Archive: existing items only, re-checking from #{after_id}")
    elif args.upload_only:
        after_id = min(after_id, int(site.state.get("ia_backfill_from", after_id)))
        print(f"Upload only, from #{after_id}; site files stay unchanged")
    elif skip_ia:
        site.state.setdefault("ia_backfill_from", after_id)
        print("Internet Archive paused: syncing the site only")
    elif site.state.get("ia_backfill_from") is not None:
        after_id = min(after_id, int(site.state.pop("ia_backfill_from")))
        print(f"Uploading audio of posts synced while Internet Archive was paused, from #{after_id}")
    keys = (os.environ.get("IA_ACCESS_KEY"), os.environ.get("IA_SECRET_KEY"))
    if not args.dry_run and not skip_ia and not args.upload_only and not all(keys):
        # (skip_new_items still uploads, so it needs the keys too)
        sys.exit("IA_ACCESS_KEY and IA_SECRET_KEY are required")

    bot_token = os.environ.get("TG_BOT_TOKEN")
    client = TelegramClient(StringSession(os.environ.get("TG_SESSION") or ""),
                            int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    await client.start(bot_token=bot_token) if bot_token else await client.connect()
    if not bot_token and not await client.is_user_authorized():
        sys.exit("TG_SESSION is not a valid login; set TG_BOT_TOKEN or redo login.py")
    async with client:
        posts = await read_posts(client, channel, after_id, min_age, bot=bool(bot_token))
        print(f"{len(posts)} new post(s) after #{after_id}")
        with tempfile.TemporaryDirectory() as tmp:
            last_synced = int(site.state.get("last_message_id") or 0)
            for post in posts:
                if args.upload_only and post["msgs"][0].id > last_synced:
                    break  # not on the site yet: the regular sync handles it
                by_id = {m.id: m for m in post["msgs"]}
                audios = [a for a in (audio_of(m) for m in post["msgs"]) if a]
                if args.dry_run:
                    for m in post["msgs"]:
                        f = m.file
                        print("RAW", json.dumps({
                            "id": m.id, "group": m.grouped_id, "mime": f and f.mime_type,
                            "title": f and f.title, "performer": f and f.performer,
                            "name": f and f.name, "caption": (m.message or "")[:200],
                        }, ensure_ascii=False))
                if audios:
                    post_data = {"date": post["date"], "caption": post["caption"], "audios": audios}
                    uploads = site.plan_post(post_data, skip_ia=skip_ia, skip_new_items=skip_new_items)
                    for up in uploads:
                        msg = by_id[up["msg_id"]]
                        print(f"#{msg.id} -> {up['ia_id']}/{up['filename']}")
                        if args.dry_run:
                            continue
                        place_in_existing_item(up, site, keys)
                        print(f"   as {up['filename']}")
                        path = await client.download_media(msg, file=os.path.join(tmp, f"{msg.id}{(msg.file.ext or '.mp3')}"))
                        ia_upload(up, path, keys)
                        os.remove(path)
                        if up["cover"] and msg.document and msg.document.thumbs:
                            thumb = await client.download_media(msg, file=os.path.join(tmp, "cover.jpg"), thumb=-1)
                            if thumb:
                                ia_upload({**up, "filename": "cover.jpg", "new_item": False,
                                           "file_metadata": None, "track": None}, thumb, keys)
                                os.remove(thumb)
                # Advance after each post, so a failure later keeps finished work.
                site.state["last_message_id"] = max(post["msgs"][-1].id, int(site.state.get("last_message_id") or 0))
                if not args.dry_run and not args.upload_only:
                    site.save()

    if FILE_METADATA and not args.dry_run:
        set_file_metadata(keys)

    if site.report and skip_new_items:
        site.report.insert(0, "_Internet Archive: загружаются только главы в уже существующие элементы "
                              "(`ia_paused: new_items`). Новые записи пока только со ссылками на Telegram._\n")
    if site.report and skip_ia:
        site.report.insert(0, "_Internet Archive на паузе (`ia_paused` в `_data/telegram_sync.yml`): "
                              "в этих записях пока только ссылки на Telegram, без плеера и подкаста. "
                              "Аудио загрузится, когда паузу снимут._\n")
    if site.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write("\n".join(site.report) + "\n")
    print("\n".join(site.report) or "Nothing new.")


if __name__ == "__main__":
    asyncio.run(main())
