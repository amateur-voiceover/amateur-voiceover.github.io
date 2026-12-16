# Автоматическая публикация из Telegram

Каждые 3 часа GitHub Action [`telegram-sync`](../../.github/workflows/telegram-sync.yml):

1. читает новые посты канала (после `last_message_id` из `_data/telegram_sync.yml`), пропуская посты моложе 2 часов;
2. для каждого аудио в посте загружает файл на Internet Archive — в новый элемент `dv-<id>` или в уже существующий, если это продолжение книги; обложкой нового элемента становится миниатюра аудио;
3. добавляет запись в `_data/recordings.yml`, страницу в `_recordings/` и эпизод в `_data/episodes.yml`, из которого собирается подкаст-фид `/podcast.xml`;
4. открывает пулл-реквест «Новые записи из Telegram» (или дописывает в уже открытый) со списком того, что нужно проверить.

После мержа сайт и подкаст обновляются сами.

## Как скрипт понимает пост

- Название аудио: `Автор – Произведение — глава`. Разделители: `–`, `—`, `--` или ` - ` с пробелами. Если у файла заполнен тег «исполнитель», он считается автором.
- Если есть часть «глава», это книга в работе с главами; если нет — статья в «Прочих источниках». Это догадка, её надо проверить в PR.
- Если произведение с таким названием уже есть на сайте, глава добавляется к нему.
- Хэштеги превращаются в теги через `_data/telegram_hashtags.yml`. Неизвестные хэштеги перечислены в PR.
- Текст поста без хэштегов и строки «тгк: …» становится описанием записи и эпизода.

## Настройка (один раз)

В репозитории: **Settings → Secrets and variables → Actions → New repository secret**:

| Секрет | Откуда |
|---|---|
| `TG_API_ID`, `TG_API_HASH` | https://my.telegram.org → API development tools. Войти можно своим аккаунтом: код придёт сообщением в приложение Telegram, а не по SMS |
| `TG_BOT_TOKEN` | Создать бота у @BotFather (`/newbot`) и добавить его администратором канала, без дополнительных прав. Номер телефона не нужен |
| `TG_SESSION` (вместо бота) | Если хочется читать канал аккаунтом, а не ботом: `pip install telethon && python scripts/telegram_sync/login.py`. Строка сессии даёт доступ к аккаунту, поэтому лучше отдельный аккаунт |
| `IA_ACCESS_KEY`, `IA_SECRET_KEY` | https://archive.org/account/s3.php под аккаунтом, которому принадлежат элементы `dv-*` |

И **Settings → Actions → General → Workflow permissions**: включить «Allow GitHub Actions to create and approve pull requests».

Проверка: **Actions → Telegram sync → Run workflow** с галочкой *dry run* — покажет в логе, что было бы сделано, ничего не загружая.

## Если Internet Archive не принимает загрузки с GitHub

`ia_paused` в `_data/telegram_sync.yml`:
- `false` — загружать всё (обычный режим);
- `new_items` — загружать только главы в уже существующие элементы `dv-*`, новые произведения пока только со ссылками на Telegram;
- `true` — не загружать ничего.

Когда значение возвращают на `false`, следующий запуск загрузит всё, что накопилось.

archive.org может счесть загрузки с серверов GitHub спамом. Тогда:

1. В `_data/telegram_sync.yml` стоит `ia_paused: true` — синхронизация продолжает добавлять посты на сайт, только без аудио.
2. Аудио загружается со своего компьютера (нужен вход `ia configure`, как для обычной загрузки из терминала):
   ```bash
   bash scripts/telegram_sync/upload_local.sh
   ```
   Скрипт спросит `TG_API_ID`, `TG_API_HASH`, `TG_BOT_TOKEN` (те же, что в секретах GitHub), скачает из Telegram аудио постов, которые уже на сайте, и загрузит их в элементы `dv-*`. Файлы сайта он не меняет; повторный запуск пропускает уже загруженное.
3. Затем поставить `ia_paused: false`. Следующая синхронизация увидит, что файлы уже на Internet Archive, ничего не загружая повторно, и добавит плееры и эпизоды подкаста.

## Переезд подкаста на свой фид

1. **Actions → Import old podcast feed → Run workflow**, указать текущий RSS (Spotify for Creators → Settings → Availability). Откроется PR, который переносит все старые эпизоды с их исходными GUID в `_data/episodes.yml` и данные шоу в `_data/podcast.yml`. Смержить.
2. Проверить https://amateur-voiceover.github.io/podcast.xml (например, в https://podba.se/validate/).
3. В Spotify for Creators настроить 301-редирект на этот адрес по [инструкции Spotify](https://support.spotify.com/us/creators/article/switching-away-from-spotify-for-creators-with-a-301-redirect/). Spotify, Apple Podcasts и CastBox подхватят новый фид сами.

Старые эпизоды в фиде ссылаются на аудио, которое хранится у Spotify. Если Spotify его когда-нибудь удалит, ссылки можно будет заменить на файлы с Internet Archive.

## Тесты

```bash
pip install -r scripts/telegram_sync/requirements.txt pytest
python -m pytest scripts/telegram_sync/tests
```
