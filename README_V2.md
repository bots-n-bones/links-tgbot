#  BNB Links · PostgreSQL v2

## Рабочий локальный запуск с пустой БД

Использует заполненный `.env`, настоящие Telegram/OpenAI и отдельные от тестов
PostgreSQL, Redis и очередь. Сайт: [http://localhost:8000](http://localhost:8000).

```sh
docker compose -f compose.live.yml up -d --wait db redis
docker compose -f compose.live.yml run --rm --no-deps api python -m scripts.init_database_v2
docker compose -f compose.live.yml up -d --no-build --wait api worker beat bot
```

Инициализация создаёт 9 таблиц напрямую, без старых миграций и примеров.
Для уже созданной базы команду инициализации повторять не нужно. Если потребуется
полное удаление данных: сначала `docker compose -f compose.live.yml stop api worker beat bot`,
затем та же команда инициализации с `--reset`. Она удаляет схему public только
настроенной базы, после чего создаёт пустые таблицы v2.

Бот на Hostinger `bnb-links-bot-1` остановлен по запросу пользователя, чтобы
один токен обслуживал только локальный polling. Остальные сервисы VPS не менялись.
Локальные сервисы работают, пока включены компьютер и Docker.
Для Telegram Login origin `http://localhost:8000` должен быть разрешён в BotFather.

Временно в `compose.live.yml` для API включён `LOCAL_ADMIN_AUTO_LOGIN=true`:
на localhost при ENV=dev создаётся обычная сессия пользователя из ADMIN_USER_ID
без Telegram Login. При блокировке этого аккаунта вход запрещён. На внешних
доменах, в production и без явного флага этот вход не действует. После настройки
Telegram удалить флаг и пересоздать API; временные сессии можно отозвать сменой
SESSION_SECRET_KEY.

## Изолированный тестовый запуск

Локальная реализация согласованной схемы из 9 таблиц. Приложение продолжает
использовать PostgreSQL/pgvector; Airtable — только визуальная копия. Hostinger
не обновлялся. Тестовые сервисы доступны только через `127.0.0.1:8020`, а их
PostgreSQL и Redis не публикуют порты на хосте.

## Запуск

Из каталога `links-tgbot`:

```sh
docker compose -f compose.v2.yml build api
docker compose -f compose.v2.yml up -d db redis
docker compose -f compose.v2.yml run --rm --no-deps api alembic -c db/alembic.ini upgrade head
docker compose -f compose.v2.yml run --rm --no-deps api python -m scripts.seed_v2
docker compose -f compose.v2.yml up -d --no-build --wait api worker beat
```

Открыть [http://localhost:8020/test](http://localhost:8020/test). Два тестовых аккаунта: 1001 и 1002.
Все примеры синтетические. Telegram, получение страниц, LLM, embeddings,
поиск и публикации канала в ENV=test заменены детерминированными данными.
Настоящие PostgreSQL, Redis, Celery и HTTP используются без подмены.
Процесс Telegram polling/webhook в этом профиле не запускается, поэтому не
перехватывает сообщения рабочего бота.

`/test` и `/test/login` зарегистрированы только при `ENV=test`. Проверка
подписей Telegram, HMAC-профиля и nonce сохранена в `/login/callback`.
Живой вход через Telegram и реальные OpenAI-вызовы требуют отдельной проверки
с соответствующей конфигурацией; в локальном профиле они не выполнялись.

## Прежние интерфейсы на v2

Сайт снова использует оригинальные тёмные шаблоны NOVA-260: таблицы Links и
Posts, фильтры и сортировки, редактирование и отметки ссылок, предпросмотр,
экспорт, архив дайджестов, мастер разбора со змейкой, вкладки Voice DNA и Account.
Переключатель в шапке выбирает личную или командную базу. Команда необязательна.
Вместо приглашений владелец добавляет зарегистрированных разрешённых пользователей
по Telegram ID и подключает группы в Account → Team.

`api/ui.py` обслуживает HTML и формы, `api/presenters.py` преобразует документы v2
для сохранённых шаблонов. JSON API остаётся в `api/v2.py`; старые таблицы не нужны.
HTMX и Chart.js загружаются локально из `api/static/vendor`.

У Telegram-бота сохранены шесть кнопок меню, поиск и Ask с вводом следующего
сообщения, дайджесты, подробная статистика; `/cancel` отменяет ввод. После
сохранения материала меню доступно снова. Личный чат сохраняет в личную базу,
подключённая группа — в командную. Telegram handlers проверяются тестовыми
сообщениями; настоящий polling в локальном тестовом профиле не запускается.

Проверка интерфейса: формы Links/Posts, Research report после перезагрузки,
мастер разбора, подписки и изоляция данных покрыты `tests/v2/test_restored_ui.py`.
Браузерная проверка выполнена при ширине 1440 и 390 px: переходы, правки,
предпросмотр, переключение базы и 13 графиков Voice DNA; ошибок JavaScript нет.

## Area & Tags

Фиксированные Area: AI, Design, Development, Marketing, Product & Business,
Other. В БД используются ключи `ai`, `design`, `development`, `marketing`,
`product-business`, `other`. Старые coding/tech и business нормализуются.
Список и словарь написаний редактируются человеком в `shared/taxonomy.py`.

Пост и каждая вложенная ссылка получают собственные 0–4 конкретных тега.
Синонимы приводятся к одному написанию, повторы и тег, совпадающий с Area,
убираются. ИИ получает словарь уже используемых тегов только из соответствующей
личной/командной базы и выбирает существующие теги перед созданием новых.

Теги кликабельны. В Links/Posts несколько выбранных тегов объединяются через
AND; Area и текстовый поиск применяются одновременно. Поиск понимает известные
русские/английские синонимы. Фильтры сохраняются в адресе, есть Reset.

Редактирование поста доступно через Edit tags → Save Area & Tags. Правки ссылок
распространяются на все вхождения URL в выбранной базе. `posts.manual_fields` и
вложенный `links[].manual_fields` защищают ручные правки при обработке и повторе.
Это технические поля, число прикладных таблиц остаётся равным девяти.

Для существующей БД перед запуском обновлённого кода:

```sh
docker compose -f compose.live.yml stop api worker beat bot
docker compose -f compose.live.yml run --rm --no-deps api python -m scripts.update_taxonomy
docker compose -f compose.live.yml up -d --no-build --wait api worker beat bot
```

Команда добавляет техническое поле и нормализует существующую классификацию,
не удаляя посты. Для новой БД всё включено в `scripts.init_database_v2`.

## Модель и доступ

Таблицы: users, workspaces, posts, research_reports, collections, qa_logs,
channel_parse_jobs, channel_voice_reports, channel_watches. Alembic хранит
свою техническую таблицу отдельно.

- users содержит одну необязательную команду, роль и состояние допуска.
ALLOWED_USER_IDS и ADMIN_USER_ID проверяются на сайте и в боте; blocked
запрещает вход и дальнейшие запросы уже открытой сессии.
- workspaces.chats — список подключённых групп. Неподключённая группа не
получает скрытого доступа к общей базе. Командные запросы бота требуют
членства пользователя в соответствующей команде.
- В личном режиме запросы ограничены owner_user_id и пустым workspace_id.
В командном — workspace_id. При вступлении личные материалы не переносятся.
- posts создаётся до очереди обработки и хранит неизменённый исходный текст,
entities, source, summary, теги, вектор и список links.
- В каждой ссылке сохраняются устойчивый key, URL, нормализованный URL,
описание, теги, оценки, embedding, статус и ошибка. Существующие сведения
ссылки переиспользуются при следующем упоминании в той же базе.
- Links группирует одинаковые нормализованные адреса и показывает источники.
Правки/отметки/скрытие распространяются на вхождения в выбранной базе;
скрытие ссылки не скрывает пост. Фотографии доступны через защищённый
маршрут поста, а не через публичный static-каталог.
- channel_parse_jobs.posts — типизированные JSON-публикации. Экспорт,
сортировка, стилометрия, Voice DNA и 13 графиков используют эти документы.
- research_reports ссылается на post_id + link_key, qa_logs хранит IDs
постов и пары ключей использованных ссылок; user_id — настоящий FK users.
- Вложенные документы определены в shared/documents.py. Теги нормализуются
при обработке без таблиц тегов и синонимов.

## Обработка и маршруты

Статусы поста: pending → processing → done / partial / failed. Повторная
доставка Telegram-сообщения не создаёт второй пост. Повторная обработка
пропускает успешные ссылки и сохраняет их key; построчные блокировки и токен
обработки защищают вложенные данные от перезаписи. Beat восстанавливает
необработанные и зависшие задачи. Таймаут захвата — 15 минут.

Публичные страницы: `/posts`, `/links`, `/channels`, `/digest`, `/account`.
Действия со ссылкой используют `/api/links/{post_id}/{link_key}`. Доступные
контракты перечислены в `/docs`. Приглашения удалены; прежние HTTP-маршруты
приглашений возвращают 410. Владелец добавляет уже зарегистрированного
разрешённого пользователя по Telegram ID в Account. Человек из другой
команды не добавляется автоматически.

Дайджесты по-прежнему ищут внешние статьи по темам сохранённых материалов.
Период хранится с временем: 24 часа или 7 суток. Запуск доступен вручную и
через Beat; в живом режиме подборки отправляются в личные/подключённые чаты.
Разобранные посты каналов остаются отдельной веткой и не добавляются
автоматически в общий поиск posts.

## Проверки

Перед запуском тестов остановить локальные обработчики: тесты очищают
только отдельную БД bnb_v2_test. После тестов можно повторно запустить seed.

```sh
docker compose -f compose.v2.yml stop api worker beat
docker compose -f compose.v2.yml run --rm --no-deps api pytest
docker compose -f compose.v2.yml run --rm --no-deps api python -m scripts.seed_v2
docker compose -f compose.v2.yml up -d --no-build --wait api worker beat
docker compose -f compose.v2.yml run --rm --no-deps api python -m scripts.smoke_v2
```

Smoke выполняет HTTP → Redis → Celery → PostgreSQL для поста, ссылки,
исследования и разбора канала, затем проверяет Ask и дайджест. Это не проверка
качества реальных ответов ИИ или доступности Telegram.

Независимые тесты URL, Telegram-подписей, разметки, fetcher, LLM-контрактов,
стилометрии и приоритетов остаются активными. Старые DB/API-тесты сохранены
в tests/legacy_v1 вместе с прежними локальными изменениями; новая схема
проверяется tests/v2. `pytest` собирает весь активный набор.

## Переход и ограничения

Миграция v2_unified_posts — явный сброс старых прикладных таблиц, без
переноса данных. Требуются одновременно ENV=test, SCHEMA_V2_RESET=true и
имя базы с `test`. Режим для рабочего сервера намеренно не включён.
Старые очереди не читаются: используется отдельная очередь bnb_v2_test.
Откат данных после сброса возможен только из резервной копии; downgrade
отклоняется. Будущий перенос на Hostinger — отдельная задача.

Визуальные файлы находятся в соседнем deliverables/database-view. Обновление:

```sh
docker compose -f compose.v2.yml run --rm --no-deps -v '/ABSOLUTE/PATH/deliverables/database-view:/visual' api python -m scripts.export_visual_v2 /visual/implemented-v2.json
```

После экспорта запустить там build_database_v2.py и build_airtable_package.py.
Explorer/Airtable скрывают адреса, векторы и технические поля; PostgreSQL
сохраняет их. Примеры помечены как синтетические данные локального теста.

## Saved views

Personal views are stored in users.saved_views; shared team views in workspaces.saved_views. Run `python -m scripts.update_saved_views` before starting the updated application against an existing v2 database. This adds fields without deleting records and keeps nine application tables. All team members can create, replace by name, and remove team views; personal views remain private.

## Manual collections

`/collections` manages named sets of posts in the selected personal/team database. CSV and Markdown include source links and nested URLs. Telegram commands: `/collections`, `/collection_create Title`, `/collection_add COLLECTION_ID POST_ID`. Collections use the existing collections table with theme `manual`, and are excluded from digest archives. All selected posts must belong to the current scope.