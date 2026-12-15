"""Pure helpers for turning Telegram posts into site entries.

Nothing in this module touches the network, so it can be unit-tested.
"""
import re
import unicodedata

# "Автор – Произведение — глава". The collective's separators vary:
# en dash, em dash, "--", or a spaced hyphen. A hyphen without spaces is
# part of a word ("кур-вне-клеток") and is not a separator.
_SEP = re.compile(r"\s*(?:—|–|--)\s*|\s+-\s+")

_FOOTER = re.compile(r"^\s*тгк\s*:.*$", re.IGNORECASE | re.MULTILINE)
_HASHTAG = re.compile(r"#([\w]+)", re.UNICODE)

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "і": "i", "ї": "yi", "є": "ye", "ў": "u", "ґ": "g",
}


def split_audio_title(raw, performer=None):
    """Split an audio title into (author, work, part).

    `performer` is the audio file's performer tag. When it is set, the
    title holds only "Work — part".
    Missing pieces come back as None.
    """
    raw = (raw or "").strip()
    raw = re.sub(r"\.(mp3|m4a|ogg|opus|wav|flac)$", "", raw, flags=re.IGNORECASE)
    pieces = [p.strip() for p in _SEP.split(raw) if p and p.strip()]
    performer = (performer or "").strip() or None

    if performer:
        if pieces and normalize(pieces[0]) == normalize(performer):
            pieces = pieces[1:]
        work = pieces[0] if pieces else None
        part = " — ".join(pieces[1:]) or None
        return performer, work, part

    if len(pieces) >= 3:
        return pieces[0], pieces[1], " — ".join(pieces[2:])
    if len(pieces) == 2:
        return pieces[0], pieces[1], None
    if len(pieces) == 1:
        return None, pieces[0], None
    return None, None, None


def clean_caption(text):
    """Caption without hashtags and the "тгк: ..." footer."""
    text = text or ""
    text = _FOOTER.sub("", text)
    text = _HASHTAG.sub("", text)
    lines = [ln.rstrip() for ln in text.splitlines()]
    out = "\n".join(lines).strip()
    return re.sub(r"\n{3,}", "\n\n", out)


def hashtags(text):
    return [h.lower() for h in _HASHTAG.findall(text or "")]


def normalize(s):
    """Loose form for comparing titles and names."""
    s = unicodedata.normalize("NFKC", s or "").lower().replace("ё", "е")
    s = re.sub(r"[«»\"'“”„.,:;!?()\[\]…]", " ", s)
    s = re.sub(r"[\s\-–—]+", " ", s)
    return s.strip()


def slugify(s, max_words=5):
    s = (s or "").lower()
    s = "".join(_TRANSLIT.get(ch, ch) for ch in s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9]+", s)
    return "-".join(words[:max_words])


def make_id(author, work, taken):
    """Recording id in the site's style: "<surname>-<work>"."""
    surname = slugify((author or "").split()[-1], 1) if author else ""
    base = "-".join(p for p in (surname, slugify(work, 4)) if p) or "recording"
    rid, n = base, 2
    while rid in taken:
        rid = f"{base}-{n}"
        n += 1
    return rid


def find_recording(recordings, author, work):
    """Existing recording with the same work title (and author, if both known)."""
    w = normalize(work)
    if not w:
        return None
    for rec in recordings:
        if normalize(rec.get("title")) != w:
            continue
        if author and rec.get("author") and normalize(rec["author"]) != normalize(author):
            continue
        return rec
    return None


def find_author_id(authors, name):
    n = normalize(name)
    if not n:
        return None
    for a in authors:
        if n in (normalize(a.get("name")), normalize(a.get("name_en"))):
            return a["id"]
    return None
