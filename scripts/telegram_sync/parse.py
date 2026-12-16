"""Pure helpers for turning Telegram posts into site entries.

Nothing in this module touches the network, so it can be unit-tested.
"""
import re
import unicodedata

# "Автор – Произведение — глава". The collective's separators vary:
# en dash, em dash, "--", or a spaced hyphen. A hyphen without spaces is
# part of a word ("кур-вне-клеток") and is not a separator.
_SEP = re.compile(r"\s*(?:—|–|--)\s*|\s+-\s+")
_SEP_STRICT = re.compile(r"\s*(?:—|–|--)\s*")  # when the author is tagged separately

# "Работа. Глава 3, ч.1", "Путешествие по местам лишения Глава 10"
_CHAPTER = re.compile(
    r"^(?P<work>.+?)[\s.,:;]+(?P<part>(?:глава|гл\.|часть|ч\.|chapter|эссе)\s*\d.*)$",
    re.IGNORECASE)
# "1. Предисловие переводчика": a chapter with no work title.
_NUMBERED = re.compile(r"^\d+[.)]\s+\S")
# Performer tags that name the collective, not the author.
CHANNEL_NAMES = {"дилетантская озвучка"}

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
    performer = (performer or "").strip(" .,;") or None
    if performer and normalize(performer) in CHANNEL_NAMES:
        performer = None
    sep = _SEP_STRICT if performer else _SEP
    pieces = [p.strip() for p in sep.split(raw) if p and p.strip()]

    if performer:
        if pieces and normalize(pieces[0]) == normalize(performer):
            pieces = pieces[1:]
        author, work, part = performer, pieces[0] if pieces else None, " — ".join(pieces[1:]) or None
    elif len(pieces) >= 3:
        author, work, part = pieces[0], pieces[1], " — ".join(pieces[2:])
    elif len(pieces) == 2:
        author, work, part = pieces[0], pieces[1], None
    elif len(pieces) == 1:
        author, work, part = None, pieces[0], None
    else:
        return None, None, None

    if work and not part:
        m = _CHAPTER.match(work)
        if m:
            work, part = m.group("work").strip(" .,"), m.group("part").strip()
        elif _NUMBERED.match(work):
            work, part = None, work
    return author, work, part


def quoted_titles(text):
    """All quoted names in a caption."""
    return [next(g for g in m.groups() if g) for m in
            re.finditer(r"«([^»]{3,120})»|“([^”]{3,120})”|\"([^\"]{3,120})\"", text or "")]


def split_known_work(work, caption):
    """'Флатландия. Об учении наших жрецов.' -> ('Флатландия', 'Об учении наших жрецов')
    when the caption names «Флатландия» as a work. Otherwise (work, None)."""
    if not work or ". " not in work:
        return work, None
    names = {normalize(q) for q in quoted_titles(caption)}
    left, rest = work.split(". ", 1)
    if normalize(left) in names and rest.strip(" ."):
        return left.strip(), rest.strip(" .")
    return work, None


def quoted_title(text):
    """First quoted name in a caption, e.g. «Освобождение от школ»."""
    m = re.search(r"«([^»]{3,120})»|“([^”]{3,120})”|\"([^\"]{3,120})\"", text or "")
    return next((g for g in m.groups() if g), None) if m else None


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


def find_recording(recordings, author, work, urls=()):
    """Existing recording for these posts: one that already links to any of
    them (so later edits on the site, like a corrected author, don't make a
    duplicate), else one with the same work title (and author, if both known)."""
    urls = set(urls)
    if urls:
        for rec in recordings:
            linked = {rec.get("url")} | {c.get("url") for c in rec.get("chapters") or []}
            linked |= {p.get("url") for c in rec.get("chapters") or [] for p in c.get("parts") or []}
            if linked & urls:
                return rec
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
