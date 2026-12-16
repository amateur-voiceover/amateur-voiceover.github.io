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
    site = SiteData(str(root), "dilettante_voiceover")
    # Tests replay real posts after #537, so drop what the live sync already added.
    post_no = lambda url: int(str(url or "/0").rsplit("/", 1)[-1] or 0) if "t.me/" in str(url) else 0
    site.recordings["recordings"] = [r for r in site.recs if post_no(r.get("url")) <= 537]
    for r in site.recs:
        if r.get("chapters"):
            r["chapters"] = [c for c in r["chapters"] if post_no(c.get("url")) <= 537]
    site.episodes["episodes"] = [e for e in site.episodes["episodes"] if post_no(e.get("guid")) <= 537]
    return site


def audio(msg_id, title, size=1000, duration=60):
    return {"msg_id": msg_id, "title": title, "performer": None,
            "duration": duration, "size": size, "ext": ".mp3"}


def test_album_of_book_chapters(tmp_path):
    site = site_copy(tmp_path)
    episodes_before = len(site.episodes["episodes"])
    ups = site.plan_post({
        "date": "2026-12-15T09:00:00+00:00",
        "caption": "привет!\nмы начали озвучивать одну из базовых книг\n\n#либератная_педагогика\n\nтгк: дилетантская озвучка",
        "audios": [audio(540, "Иван Иллич – Освобождение от школ — введение"),
                   audio(541, "Иван Иллич – Освобождение от школ — предисловие")],
    })
    rec = site.recs[0]
    assert rec["id"] == "illich-osvobozhdenie-ot-shkol"
    assert rec["type"] == "book" and rec["status"] == "in_progress"
    assert rec["topics"] == ["anarchist-pedagogy"]
    assert [c["title"] for c in rec["chapters"]] == ["введение", "предисловие"]
    assert rec["url"] == "https://t.me/dilettante_voiceover/540"
    assert str(rec["date"]) == "2026-12-15"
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
    assert str(site.recs[0]["date"]) == "2026-12-15"  # stays the first publication day
    assert ups[0]["new_item"] is False

    site.save()
    text = open(site.paths["recordings"], encoding="utf-8").read()
    assert "date: 2026-12-15\n" in text  # a plain YAML date, not a quoted string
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


def test_real_title_formats():
    # Chapter written into the title without a dash.
    assert split_audio_title("Искусство быть неподвластным. Глава 3, ч.1", "Джеймс Скотт") == (
        "Джеймс Скотт", "Искусство быть неподвластным", "Глава 3, ч.1")
    assert split_audio_title(" Воспоминания. Глава 11", "Луиза Мишель") == (
        "Луиза Мишель", "Воспоминания", "Глава 11")
    # The collective's own name in the performer tag is not an author.
    assert split_audio_title("Путешествие по местам лишения Глава 10", "Дилетантская Озвучка") == (
        None, "Путешествие по местам лишения", "Глава 10")
    assert split_audio_title("Хакерский манифест – Класс", "антитруд.") == (
        "антитруд", "Хакерский манифест", "Класс")
    # A numbered chapter with no work title.
    assert split_audio_title("1. Предисловие переводчика", None) == (
        None, None, "1. Предисловие переводчика")
    # Plain essay titles stay whole.
    assert split_audio_title("Вегетарианский выбор что-то меняет?", "Брайан Томасик") == (
        "Брайан Томасик", "Вегетарианский выбор что-то меняет?", None)


def test_chapters_join_existing_books(tmp_path):
    site = site_copy(tmp_path)
    before = len(site.recs)
    site.plan_post({"date": "2026-10-01T00:00:00+00:00", "caption": "",
                    "audios": [{**audio(559, "Путешествие по местам лишения Глава 10"),
                                "performer": "Дилетантская Озвучка"}]})
    site.plan_post({"date": "2026-10-02T00:00:00+00:00", "caption": "",
                    "audios": [{**audio(549, "Искусство быть неподвластным. Глава 3, ч.1"),
                                "performer": "Джеймс Скотт"}]})
    assert len(site.recs) == before
    rec = next(r for r in site.recs if r["id"] == "astashin-journey")
    assert rec["chapters"][-1]["title"] == "Глава 10"


def test_repost_of_single_recording_is_skipped(tmp_path):
    site = site_copy(tmp_path)
    episodes_before = len(site.episodes["episodes"])
    ups = site.plan_post({"date": "2026-10-01T00:00:00+00:00", "caption": "перезалив",
                          "audios": [audio(548, "Десять бесед об анархизме")]})
    assert ups == []
    assert len(site.episodes["episodes"]) == episodes_before
    assert any("Уже на сайте" in line for line in site.report)


def test_numbered_chapters_take_work_from_caption(tmp_path):
    site = site_copy(tmp_path)
    site.plan_post({"date": "2026-10-01T00:00:00+00:00",
                    "caption": "Озвучка книги «Сапатистский словарь»",
                    "audios": [audio(552, "1. Предисловие переводчика"),
                               audio(553, "2. Словарь сапатистской реальности")]})
    rec = site.recs[0]
    assert rec["title"] == "Сапатистский словарь"
    assert len(rec["chapters"]) == 2
    assert any("взято из текста поста" in line for line in site.report)


def test_spaced_hyphen_kept_when_author_tagged():
    assert split_audio_title("Песня про рыбок - анархисток", "Вымышленный театр") == (
        "Вымышленный театр", "Песня про рыбок - анархисток", None)


def test_backfill_dates_fills_only_missing(tmp_path):
    from backfill_dates import post_ids, apply_dates
    recs = [
        {"id": "a", "url": "https://t.me/dilettante_voiceover/10"},
        {"id": "b", "url": "https://t.me/dilettante_voiceover/20", "date": "2020-01-01"},
        {"id": "c", "url": None},
        {"id": "d", "url": "https://t.me/other_channel/30"},
    ]
    assert post_ids(recs, "dilettante_voiceover") == {"a": 10}
    import datetime
    changed = apply_dates(recs, {"a": datetime.date(2021, 5, 6)})
    assert changed == ["a"]
    assert str(recs[0]["date"]) == "2021-05-06" and recs[1]["date"] == "2020-01-01"


def test_site_only_mode_then_backfill(tmp_path):
    site = site_copy(tmp_path)
    post = {"date": "2026-12-08T07:14:00+00:00", "caption": "эссе",
            "audios": [{**audio(586, "О надежде на освобождение животных"), "performer": "Kenneth Diao"}]}
    chapter = {"date": "2026-10-01T00:00:00+00:00", "caption": "",
               "audios": [{**audio(559, "Путешествие по местам лишения Глава 10"),
                           "performer": "Дилетантская Озвучка"}]}
    episodes_before = len(site.episodes["episodes"])
    assert site.plan_post(post, skip_ia=True) == []
    assert site.plan_post(chapter, skip_ia=True) == []
    rec = site.recs[0]
    assert rec["ia_id"] is None and rec["url"].endswith("/586")
    assert len(site.episodes["episodes"]) == episodes_before

    # Later, with Internet Archive back: the same posts upload their audio.
    ups = site.plan_post(post)
    assert len(site.recs) and site.recs[0]["id"] == rec["id"]
    assert ups[0]["new_item"] and ups[0]["ia_id"] == f"dv-{rec['id']}"
    ups = site.plan_post(chapter)
    assert ups[0]["ia_id"] == "dv-astashin-journey"
    journey = next(r for r in site.recs if r["id"] == "astashin-journey")
    assert sum(c["url"].endswith("/559") for c in journey["chapters"]) == 1
    assert len(site.episodes["episodes"]) == episodes_before + 2


def test_multi_part_without_start_is_excerpt_and_known_work_split(tmp_path):
    site = site_copy(tmp_path)
    site.plan_post({
        "date": "2026-11-30T08:46:00+00:00",
        "caption": 'Романы "Флатландия", "Сферландия" написаны от лица геометрических фигур',
        "audios": [{**audio(588, "Флатландия. Об учении наших жрецов."), "performer": "Эдвин Э. Эббот"},
                   {**audio(589, "Сферландия-- Фокус"), "performer": "Дионис Бюргер"}],
    })
    flat = next(r for r in site.recs if r["title"] == "Флатландия")
    sphere = next(r for r in site.recs if r["title"] == "Сферландия")
    assert flat["type"] == sphere["type"] == "book_excerpt"
    assert flat["chapters"] == [{"title": "Об учении наших жрецов", "url": "https://t.me/dilettante_voiceover/588"}]
    # Topic lists are separate objects, so the YAML has no &id001 anchors.
    site.save()
    assert "&id" not in open(site.paths["recordings"], encoding="utf-8").read()


def test_new_items_mode_uploads_only_into_existing_items(tmp_path):
    site = site_copy(tmp_path)
    episodes_before = len(site.episodes["episodes"])
    new_post = {"date": "2026-12-08T07:14:00+00:00", "caption": "эссе",
                "audios": [{**audio(586, "О надежде на освобождение животных"), "performer": "Kenneth Diao"}]}
    chapter = {"date": "2026-10-01T00:00:00+00:00", "caption": "",
               "audios": [{**audio(559, "Путешествие по местам лишения Глава 10"),
                           "performer": "Дилетантская Озвучка"}]}
    assert site.plan_post(new_post, skip_new_items=True) == []
    assert site.recs[0]["ia_id"] is None
    ups = site.plan_post(chapter, skip_new_items=True)
    assert [u["ia_id"] for u in ups] == ["dv-astashin-journey"] and not ups[0]["new_item"]
    assert len(site.episodes["episodes"]) == episodes_before + 1
    # Re-checking the same posts later changes and reports nothing.
    site.report.clear()
    assert site.plan_post(chapter, skip_new_items=True) == []
    assert site.plan_post(new_post, skip_new_items=True) == []
    assert site.report == []


def test_recording_edited_on_site_is_still_found_by_its_posts(tmp_path):
    site = site_copy(tmp_path)
    post = {"date": "2026-11-02T00:00:00+00:00", "caption": "",
            "audios": [{**audio(578, "Хакерский манифест – Абстракция"), "performer": "антитруд."}]}
    site.plan_post(post, skip_ia=True)
    site.recs[0]["author"] = "Маккензи Уорк"  # corrected by hand later
    before = len(site.recs)
    site.plan_post(post, skip_new_items=True)
    assert len(site.recs) == before


def test_new_files_follow_the_naming_of_hand_made_items():
    from site_update import name_in_existing_item, item_metadata
    astashin = [f"0{i}-Иван_Асташин_Путешествие_по_местам_лишения_{i}_глава.mp3" for i in range(1, 10)]
    astashin += [f"{i}-Иван_Асташин_Путешествие_по_местам_лишения_глава_{i}.mp3" for i in range(10, 15)]
    astashin += ["Astashin_cover.png"]
    name = name_in_existing_item(astashin, "00600 x.mp3", "Путешествие по местам лишения Глава 15",
                                 "Иван Асташин", "Глава 15")
    assert name == "15-Иван_Асташин_Путешествие_по_местам_лишения_Глава_15.mp3"
    scott = ["Джеймс_Скотт_Искусство_быть_неподвластным.mp3",
             "Джеймс_Скотт_Искусство_быть_неподвластным_—_Глава_1_Часть_1.mp3",
             "Джеймс_Скотт_Искусство_быть_неподвластным_—_Глава_4_Часть_2.mp3"]
    name = name_in_existing_item(scott, "00600 x.mp3", "Искусство быть неподвластным Глава 5, ч.1",
                                 "Джеймс Скотт", "Глава 5, ч.1")
    assert name == "Джеймс_Скотт_Искусство_быть_неподвластным_—_Глава_5_ч.1.mp3"
    assert name > max(scott)
    # Items the sync made itself keep the post-number names.
    assert name_in_existing_item(["00559 a.mp3", "00560 b.mp3"], "00600 c.mp3", "c", None, None) == "00600 c.mp3"
    meta = item_metadata({"title": "Политика", "author": "Мюррей Букчин", "topics": ["history"]},
                         "https://t.me/c/539", "https://t.me/c")
    assert meta["licenseurl"].endswith("by-sa/4.0/") and meta["subject"].endswith("history")
    assert meta["description"].startswith("Аудиоверсия «Политика» — Мюррей Букчин.")
