"""Copy the episodes of the current podcast feed into _data/episodes.yml.

Run once, before redirecting the old feed to the site's /podcast.xml, so the
new feed carries every old episode with its original GUID and listeners see
no duplicates. Also writes the show's details to _data/podcast.yml.

    python import_feed.py https://anchor.fm/s/XXXX/podcast/rss --root ../..
"""
import argparse
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from site_update import dump_yaml, load_yaml  # noqa: E402

IT = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


def seconds(text):
    if not text:
        return 0
    parts = [int(float(p)) for p in text.strip().split(":")]
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


def text(el, tag):
    found = el.find(tag)
    return found.text.strip() if found is not None and found.text else None


def parse(xml_bytes):
    channel = ET.fromstring(xml_bytes).find("channel")
    img = channel.find(IT + "image")
    owner = channel.find(IT + "owner")
    show = {
        "title": text(channel, "title"),
        "description": text(channel, "description"),
        "link": text(channel, "link"),
        "language": text(channel, "language") or "ru",
        "author": text(channel, IT + "author"),
        "image": img.get("href") if img is not None else None,
        "explicit": text(channel, IT + "explicit") or "false",
        "owner_name": text(owner, IT + "name") if owner is not None else None,
        "owner_email": text(owner, IT + "email") if owner is not None else None,
        "categories": [c.get("text") for c in channel.findall(IT + "category")],
    }
    episodes = []
    for item in channel.findall("item"):
        enc = item.find("enclosure")
        guid = text(item, "guid") or (enc.get("url") if enc is not None else None)
        pub = text(item, "pubDate")
        eimg = item.find(IT + "image")
        episodes.append({
            "guid": guid,
            "title": text(item, "title"),
            "recording_id": None,
            "date": parsedate_to_datetime(pub).isoformat() if pub else None,
            "audio_url": enc.get("url") if enc is not None else None,
            "length": int(enc.get("length") or 0) if enc is not None else 0,
            "type": enc.get("type") if enc is not None else None,
            "duration": seconds(text(item, IT + "duration")),
            "image": eimg.get("href") if eimg is not None else None,
            "link": text(item, "link"),
            "description_html": text(item, "description"),
            "imported": True,
        })
    return show, episodes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("feed")
    ap.add_argument("--root", default=".")
    args = ap.parse_args()

    if os.path.exists(args.feed):
        data = open(args.feed, "rb").read()
    else:
        req = urllib.request.Request(args.feed, headers={"User-Agent": "podcast-feed-import"})
        data = urllib.request.urlopen(req, timeout=60).read()
    show, imported = parse(data)

    ep_path = os.path.join(args.root, "_data", "episodes.yml")
    current = load_yaml(ep_path, {"episodes": []}) or {"episodes": []}
    episodes = current.get("episodes") or []
    known = {e["guid"] for e in episodes}
    added = [e for e in imported if e["guid"] not in known]
    episodes = sorted(episodes + added, key=lambda e: e.get("date") or "", reverse=True)
    dump_yaml(ep_path, {"episodes": episodes})

    show_path = os.path.join(args.root, "_data", "podcast.yml")
    old_show = load_yaml(show_path, {}) or {}
    merged = {**{k: v for k, v in show.items() if v}, **{k: v for k, v in old_show.items() if v}}
    dump_yaml(show_path, merged)
    print(f"Imported {len(added)} episode(s); {len(episodes)} in total.")


if __name__ == "__main__":
    main()
