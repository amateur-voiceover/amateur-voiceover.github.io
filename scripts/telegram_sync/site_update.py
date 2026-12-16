"""Apply new Telegram posts to the site's data files.

Works on plain dicts so it can be tested without Telegram or Internet Archive.
A post looks like:

    {
      "date": "2026-12-15T09:12:00+00:00",
      "caption": "...",
      "audios": [
        {"msg_id": 540, "title": "Иван Иллич – Освобождение от школ — введение",
         "performer": None, "duration": 274, "size": 11114905, "ext": ".mp3"},
      ],
    }
"""
import datetime
import os
import re
from urllib.parse import quote

import yaml

from parse import (clean_caption, find_author_id, find_recording, hashtags,
                   make_id, normalize, quoted_title, split_audio_title,
                   split_known_work)

DEFAULT_SOURCE = "Прочие источники"
_STARTS_BOOK = re.compile(r"\b(начали|начинаем|начнём|начнем)\b[^.!?\n]{0,40}\b(озвуч|читать|запис)", re.IGNORECASE)


def load_yaml(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


class _NoAliasDumper(yaml.SafeDumper):
    """Never write &id001 / *id001 anchors for lists shared between entries."""
    def ignore_aliases(self, data):
        return True


def dump_yaml(path, data):
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, Dumper=_NoAliasDumper, allow_unicode=True, sort_keys=False, width=80)


def ia_filename(msg_id, title, ext):
    safe = re.sub(r"[^\w\s\-.,()]+", "", title or "", flags=re.UNICODE)
    safe = re.sub(r"\s+", " ", safe).strip(" .")[:120] or "audio"
    return f"{msg_id:05d} {safe}{ext or '.mp3'}"


def ia_download_url(ia_id, filename):
    return f"https://archive.org/download/{ia_id}/{quote(filename)}"


class SiteData:
    def __init__(self, root, channel):
        self.root = root
        self.channel = channel
        d = lambda name: os.path.join(root, "_data", name)
        self.paths = {
            "recordings": d("recordings.yml"),
            "authors": d("authors.yml"),
            "topics": d("topics.yml"),
            "hashtags": d("telegram_hashtags.yml"),
            "episodes": d("episodes.yml"),
            "state": d("telegram_sync.yml"),
        }
        self.recordings = load_yaml(self.paths["recordings"])
        self.authors = (load_yaml(self.paths["authors"]) or {}).get("authors", [])
        self.topic_ids = {t["id"] for t in load_yaml(self.paths["topics"])["topics"]}
        self.hashtag_map = (load_yaml(self.paths["hashtags"], {}) or {}).get("hashtags", {}) or {}
        self.episodes = load_yaml(self.paths["episodes"], {"episodes": []}) or {"episodes": []}
        self.episodes.setdefault("episodes", [])
        self.state = load_yaml(self.paths["state"], {}) or {}
        self.new_pages = []
        self.report = []  # lines for the pull request body

    @property
    def recs(self):
        return self.recordings["recordings"]

    def post_url(self, msg_id):
        return f"https://t.me/{self.channel}/{msg_id}"

    def topics_for(self, caption):
        topics, unknown = [], []
        for tag in hashtags(caption):
            tid = self.hashtag_map.get(tag)
            if tid is None and tag.replace("_", "-") in self.topic_ids:
                tid = tag.replace("_", "-")
            if tid:
                if tid not in topics:
                    topics.append(tid)
            else:
                unknown.append("#" + tag)
        return topics, unknown

    def plan_post(self, post, skip_ia=False, skip_new_items=False):
        """Update the in-memory data for one post.

        With skip_ia the site gets the entry and its Telegram links only: no
        Internet Archive item, no podcast episode. A later run without skip_ia
        over the same posts adds those. skip_new_items does the same only for
        works that have no Internet Archive item yet, and still uploads new
        chapters into existing items.

        Returns uploads: dicts with msg_id, ia_id, filename, new_item,
        metadata, and cover (True when the item needs the audio thumbnail
        as its cover).
        """
        caption = post.get("caption") or ""
        description = clean_caption(caption)
        topics, unknown_tags = self.topics_for(caption)
        uploads = []

        # Several audio files in one post may belong to one work or to several.
        groups = {}
        for audio in post["audios"]:
            author, work, part = split_audio_title(audio.get("title"), audio.get("performer"))
            if work and not part:
                work, part = split_known_work(work, caption)
            if not work:
                # Only a chapter name, such as "1. Предисловие": name the work
                # after the caption's quoted title and flag it for a check.
                work = quoted_title(caption) or f"Без названия (пост {post['audios'][0]['msg_id']})"
                audio["work_guessed"] = True
            key = (normalize(author), normalize(work))
            groups.setdefault(key, {"author": author, "work": work, "items": []})
            groups[key]["items"].append((audio, part))

        post_changed = False
        for g in groups.values():
            changed = False
            author, work, items = g["author"], g["work"], g["items"]
            first_url = self.post_url(items[0][0]["msg_id"])
            rec = find_recording(self.recs, author, work,
                                 [self.post_url(a["msg_id"]) for a, _ in items])
            checks = []
            group_skip = skip_ia or (skip_new_items and not (rec and rec.get("ia_id")))

            if rec is None:
                rid = make_id(author, work, {r["id"] for r in self.recs})
                author_id = find_author_id(self.authors, author)
                has_parts = any(part for _, part in items)
                # A post that starts a book ("мы начали озвучивать…") is a book in
                # progress; other multi-part posts are excerpts from a book.
                in_progress = has_parts and bool(_STARTS_BOOK.search(caption))
                rec = {
                    "id": rid,
                    "title": work,
                    "author": author,
                    "author_id": author_id,
                    "url": first_url,
                    # Publication day for «Новое на сайте». A date object, so the
                    # YAML has a plain date like every other `date:` field.
                    "date": datetime.date.fromisoformat(post["date"][:10]),
                    "type": ("book" if in_progress else "book_excerpt") if has_parts else "article",
                    "status": "in_progress" if in_progress else None,
                }
                if not has_parts:
                    rec["source"] = DEFAULT_SOURCE
                rec.update({
                    "topics": list(topics),
                    "spotify": None,
                    "ia_id": None if group_skip else f"dv-{rid}",
                    "cover": None,
                })
                if description:
                    rec["description"] = description
                if has_parts:
                    rec["hasChapters"] = True
                    rec["chapters"] = []
                self.recs.insert(0, rec)
                self.new_pages.append(rid)
                changed = True
                new_item = True
                checks.append(
                    f"тип угадан как `{rec['type']}`"
                    + (f" (`{rec['status']}`)" if rec.get("status") else f", источник «{DEFAULT_SOURCE}»"))
                if author and not author_id:
                    checks.append(f"автора «{author}» нет в authors.yml")
                if not topics:
                    checks.append("нет тегов")
                if any(a.get("work_guessed") for a, _ in items):
                    checks.append("в названиях файлов нет названия произведения, оно взято из текста поста")
                headline = f"**Новая запись** «{work}»" + (f" — {author}" if author else "")
            elif ("chapters" not in rec and not any(part for _, part in items)
                  and rec.get("url") != first_url):
                # The same single recording again: a re-post, not new content.
                self.report.append(
                    f"- **Уже на сайте**, пропущено: «{rec['title']}» (`{rec['id']}`), "
                    + ", ".join(f"[пост]({self.post_url(a['msg_id'])})" for a, _ in items))
                continue
            else:
                new_item = not rec.get("ia_id") and not group_skip
                if new_item:
                    rec["ia_id"] = f"dv-{rec['id']}"
                for t in topics:
                    rec.setdefault("topics", [])
                    if t not in rec["topics"]:
                        rec["topics"].append(t)
                headline = f"**Продолжение** «{rec['title']}» (`{rec['id']}`)"

            for audio, part in items:
                url = self.post_url(audio["msg_id"])
                if part or "chapters" in rec:
                    rec.setdefault("chapters", [])
                    if not any(c.get("url") == url for c in rec["chapters"]):
                        rec["chapters"].append({"title": part or work, "url": url})
                        changed = True
                if group_skip:
                    continue
                if any(e.get("guid") == url for e in self.episodes["episodes"]):
                    continue  # uploaded on an earlier run
                filename = ia_filename(audio["msg_id"], audio.get("title"), audio.get("ext"))
                changed = True
                uploads.append({
                    "msg_id": audio["msg_id"],
                    "ia_id": rec["ia_id"],
                    "filename": filename,
                    "new_item": new_item,
                    "cover": new_item and not rec.get("cover"),
                    "metadata": {
                        "title": rec["title"],
                        "creator": rec.get("author") or "Дилетантская озвучка",
                        "description": description or rec["title"],
                        "mediatype": "audio",
                        "collection": "opensource_audio",  # where the dv-* items live (community audio)
                        "language": "rus",
                        "licenseurl": "http://unlicense.org/",
                        "source": first_url,
                    },
                })
                if uploads[-1]["cover"]:
                    rec["cover"] = f"https://archive.org/download/{rec['ia_id']}/cover.jpg"
                new_item = False  # later files go into the item just created
                self.add_episode(audio, rec, part, description, post["date"], filename)

            lines = [f"- {headline}: " + ", ".join(
                f"[{part or 'файл'}]({self.post_url(a['msg_id'])})" for a, part in items)]
            lines += [f"  - проверить: {c}" for c in checks]
            if changed:  # re-checked posts with nothing new stay out of the report
                self.report += lines
                post_changed = True

        if unknown_tags and post_changed:
            self.report.append(
                "- Хэштеги без тега на сайте: " + ", ".join(sorted(set(unknown_tags)))
                + " (добавь их в `_data/telegram_hashtags.yml`)")
        return uploads

    def add_episode(self, audio, rec, part, description, date, filename):
        url = self.post_url(audio["msg_id"])
        if any(e.get("guid") == url for e in self.episodes["episodes"]):
            return
        title = audio.get("title") or rec["title"]
        self.episodes["episodes"].insert(0, {
            "guid": url,
            "title": title,
            "recording_id": rec["id"],
            "date": date,
            "audio_url": ia_download_url(rec["ia_id"], filename),
            "length": audio.get("size") or 0,
            "duration": audio.get("duration") or 0,
            "image": rec.get("cover"),
            "link": url,
            "description": description or title,
        })

    def save(self):
        dump_yaml(self.paths["recordings"], self.recordings)
        dump_yaml(self.paths["episodes"], self.episodes)
        dump_yaml(self.paths["state"], self.state)
        for rid in self.new_pages:
            path = os.path.join(self.root, "_recordings", f"{rid}.md")
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(f"---\nlayout: recording\nrecording_id: {rid}\n---\n")
