import os
import shutil
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

from parse import clean_caption, hashtags, make_id, split_audio_title  # noqa: E402
from site_update import SiteData  # noqa: E402


def test_split_titles_from_real_posts():
    assert split_audio_title("Иван Иллич – Освобождение от школ — введение") == (
        "Иван Иллич", "Освобождение от школ", "введение")
    assert split_audio_title("Дионис Бюргер – Сферландия-- Фокус") == (
        "Дионис Бюргер", "Сферландия", "Фокус")
    assert split_audio_title("Kenneth Diao – О надежде на освобождение животных") == (
        "Kenneth Diao", "О надежде на освобождение животных", None)
    # A hyphen inside a word is not a separator.
    assert split_audio_title("Аноним – Возвращение Terror-nullius") == (
        "Аноним", "Возвращение Terror-nullius", None)
    assert split_audio_title("Освобождение от школ — введение", performer="Иван Иллич") == (
        "Иван Иллич", "Освобождение от школ", "введение")
    assert split_audio_title("Анархия.mp3") == (None, "Анархия", None)


def test_caption_cleanup():
    cap = "привет!\nмы начали\n\n\n#либератная_педагогика\n\nтгк: дилетантская озвучка"
    assert clean_caption(cap) == "привет!\nмы начали"
    assert hashtags(cap) == ["либератная_педагогика"]


def test_make_id():
    assert make_id("Иван Иллич", "Освобождение от школ", set()) == "illich-osvobozhdenie-ot-shkol"
    assert make_id("Иван Иллич", "Освобождение от школ", {"illich-osvobozhdenie-ot-shkol"}) \
        == "illich-osvobozhdenie-ot-shkol-2"


def site_copy(tmp_path):
    root = tmp_path / "site"
    shutil.copytree(os.path.join(REPO, "_data"), root / "_data")
    (root / "_recordings").mkdir()
    return SiteData(str(root), "dilettante_voiceover")


def audio(msg_id, title, size=1000, duration=60):
    return {"msg_id": msg_id, "title": title, "performer": None,
            "duration": duration, "size": size, "ext": ".mp3"}


def test_album_of_book_chapters(tmp_path):
    site = site_copy(tmp_path)
    episodes_before = len(site.episodes["episodes"])
    ups = site.plan_post({
        "date": "2026-12-15T09:00:00+00:00",
        "caption": "привет!\n\n#либератная_педагогика\n\nтгк: дилетантская озвучка",
        "audios": [audio(540, "Иван Иллич – Освобождение от школ — введение"),
                   audio(541, "Иван Иллич – Освобождение от школ — предисловие")],
    })
    rec = site.recs[0]
    assert rec["id"] == "illich-osvobozhdenie-ot-shkol"
    assert rec["type"] == "book" and rec["status"] == "in_progress"
    assert rec["topics"] == ["anarchist-pedagogy"]
    assert [c["title"] for c in rec["chapters"]] == ["введение", "предисловие"]
    assert rec["url"] == "https://t.me/dilettante_voiceover/540"
    assert [u["new_item"] for u in ups] == [True, False]
    assert {u["ia_id"] for u in ups} == {"dv-illich-osvobozhdenie-ot-shkol"}
    assert ups[0]["cover"] and not ups[1]["cover"]
    assert len(site.episodes["episodes"]) == episodes_before + 2

    # The next chapter in a later post joins the same recording.
    ups = site.plan_post({
        "date": "2026-12-20T09:00:00+00:00", "caption": "",
        "audios": [audio(560, "Иван Иллич – Освобождение от школ — глава 1")],
    })
    assert site.recs[0]["id"] == "illich-osvobozhdenie-ot-shkol"
    assert len(site.recs[0]["chapters"]) == 3
    assert ups[0]["new_item"] is False

    site.save()
    data = yaml.safe_load(open(site.paths["recordings"], encoding="utf-8"))
    assert data["recordings"][0]["id"] == "illich-osvobozhdenie-ot-shkol"
    assert os.path.exists(os.path.join(site.root, "_recordings", "illich-osvobozhdenie-ot-shkol.md"))


def test_album_of_two_works(tmp_path):
    site = site_copy(tmp_path)
    before = len(site.recs)
    ups = site.plan_post({
        "date": "2026-11-30T08:46:00+00:00",
        "caption": "Романы «Флатландия», «Сферландия»...\n\nтгк: дилетантская озвучка",
        "audios": [audio(538, "Эдвин Э. Эббот – Флатландия — Об учении наших жрецов."),
                   audio(539, "Дионис Бюргер – Сферландия-- Фокус")],
    })
    assert len(site.recs) == before + 2
    assert len({u["ia_id"] for u in ups}) == 2
    assert any("нет тегов" in line for line in site.report)


def test_single_essay_and_unknown_hashtag(tmp_path):
    site = site_copy(tmp_path)
    site.plan_post({
        "date": "2026-12-08T07:14:00+00:00",
        "caption": "В эссе ...\n\n#эффективный_альтруизм\n\nтгк: дилетантская озвучка",
        "audios": [audio(545, "Kenneth Diao – О надежде на освобождение животных")],
    })
    rec = site.recs[0]
    assert rec["type"] == "article" and rec["source"] == "Прочие источники"
    assert "chapters" not in rec
    assert any("#эффективный_альтруизм" in line for line in site.report)


def test_existing_recording_gets_new_chapter(tmp_path):
    site = site_copy(tmp_path)
    before = len(site.recs)
    ups = site.plan_post({
        "date": "2026-12-15T09:00:00+00:00", "caption": "",
        "audios": [audio(600, "Сара Камерон – Голодная степь — Глава 7")],
    })
    assert len(site.recs) == before
    rec = next(r for r in site.recs if r["id"] == "golodnaya-step")
    assert rec["chapters"][-1] == {"title": "Глава 7", "url": "https://t.me/dilettante_voiceover/600"}
    assert ups[0]["ia_id"] == "dv-golodnaya-step" and not ups[0]["new_item"]
