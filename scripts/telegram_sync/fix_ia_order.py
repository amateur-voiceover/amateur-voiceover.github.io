"""One-off (2026-12-16): put the chapters uploaded by the sync into the
order of the hand-made items, and add Скотт's missing chapter 2.

archive.org's player lists an item's files by name; the sync named them
"00559 …", which sorted before "01-…". Renames go through an S3 copy and a
delete of the old name.
"""
import asyncio
import os
import sys
import time
from urllib.parse import quote

import internetarchive
import requests

KEYS = (os.environ["IA_ACCESS_KEY"], os.environ["IA_SECRET_KEY"])
AUTH = {"authorization": f"LOW {KEYS[0]}:{KEYS[1]}"}

A = "dv-astashin-journey"
S = "dv-scott-art-of-not-being-governed"
SP = "Джеймс_Скотт_Искусство_быть_неподвластным_—_"
RENAMES = [
    (A, f"{n} Путешествие по местам лишения {g} {c}.mp3",
     f"{c}-Иван_Асташин_Путешествие_по_местам_лишения_глава_{c}.mp3",
     {"title": f"Путешествие по местам лишения глава {c}", "creator": "Иван Асташин", "track": str(c)})
    for n, g, c in [("00559", "Глава", 10), ("00560", "Глава", 11), ("00562", "глава", 12),
                    ("00564", "Глава", 13), ("00565", "Глава", 14)]
] + [
    (S, f"{n} Искусство быть неподвластным. {old}.mp3", f"{SP}{new}.mp3",
     {"title": f"Искусство быть неподвластным — {new.replace('_', ' ')}", "creator": "Джеймс Скотт",
      "track": t})
    for n, old, new, t in [("00549", "Глава 3, ч.1", "Глава_3_Часть_1", "05"),
                           ("00550", "Глава 3, ч.2", "Глава_3_Часть_2", "06"),
                           ("00555", "Глава 4, часть 1", "Глава_4_Часть_1", "07"),
                           ("00556", "Глава 4, часть 2", "Глава_4_Часть_2", "08")]
]
CH2 = (537, f"{SP}Глава_2.mp3",
       {"title": "Искусство быть неподвластным — Глава 2", "creator": "Джеймс Скотт", "track": "04"})


def names(ident):
    return {f["name"] for f in internetarchive.get_item(ident).files}


def set_meta(ident, name, meta):
    for _ in range(10):
        r = internetarchive.modify_metadata(ident, metadata=meta, target=f"files/{name}",
                                            access_key=KEYS[0], secret_key=KEYS[1])
        if r.status_code == 200 or "no changes" in r.text:
            print("  metadata", name, r.status_code)
            return
        print("  metadata retry", r.status_code, r.text[:200])
        time.sleep(30)


def rename(ident, src, dest, meta):
    have = names(ident)
    if src in have:
        url = f"https://s3.us.archive.org/{ident}/{quote(dest)}"
        h = {**AUTH, "x-amz-copy-source": f"/{ident}/{quote(src)}",
             "x-amz-metadata-directive": "COPY", "x-archive-keep-old-version": "0"}
        r = requests.put(url, headers=h, timeout=120)
        print("copy", src, "->", dest, r.status_code, r.text[:200])
        r.raise_for_status()
        r = requests.delete(f"https://s3.us.archive.org/{ident}/{quote(src)}",
                            headers={**AUTH, "x-archive-cascade-delete": "1"}, timeout=120)
        print("delete", src, r.status_code, r.text[:200])
        r.raise_for_status()
    else:
        print("already renamed:", dest, dest in have)
    pending.append((ident, dest, meta))


async def add_ch2():
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    msg_id, dest, meta = CH2
    if dest in names(S):
        print("chapter 2 already there")
    else:
        client = TelegramClient(StringSession(), int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
        await client.start(bot_token=os.environ["TG_BOT_TOKEN"])
        async with client:
            msg = await client.get_messages("dilettante_voiceover", ids=msg_id)
            f = msg and msg.file
            print("post", msg_id, f and f.mime_type, f and f.title, f and f.performer, f and f.size)
            if not f or "audio" not in (f.mime_type or "") or "2" not in (f.title or ""):
                print("post 537 is not chapter 2 audio; skipping it")
                return
            path = await client.download_media(msg, file="/tmp/ch2.mp3")
        for r in internetarchive.upload(S, files={dest: path}, checksum=True, retries=10,
                                        retries_sleep=30, access_key=KEYS[0], secret_key=KEYS[1]):
            r.raise_for_status()
        print("uploaded", dest)
    pending.append((S, dest, meta))


pending = []
for args in RENAMES:
    rename(*args)
asyncio.run(add_ch2())
print("waiting for archive.org to finish the copies")
time.sleep(240)
for ident, name, meta in pending:
    set_meta(ident, name, meta)
for ident in (A, S):
    print(ident, sorted(n for n in names(ident) if n.endswith(".mp3")))
