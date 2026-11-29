-- BnB Links. Схема из локальных ORM-моделей. Только для чистой базы Supabase.

BEGIN;

SET LOCAL search_path = public, extensions;

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;

DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='bnb_links_app') THEN CREATE ROLE bnb_links_app NOLOGIN; END IF; END $$;

CREATE TABLE workspaces (
	id SERIAL NOT NULL,
	name VARCHAR(200) NOT NULL,
	chats JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE users (
	id SERIAL NOT NULL,
	telegram_id BIGINT NOT NULL,
	username VARCHAR(100),
	full_name VARCHAR(200),
	avatar_url TEXT,
	workspace_id INTEGER,
	role VARCHAR(20),
	joined_at TIMESTAMP WITH TIME ZONE,
	authorized_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (telegram_id),
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE INDEX ix_users_workspace_id ON users (workspace_id);

CREATE TABLE channel_parse_jobs (
	id SERIAL NOT NULL,
	requested_by_user_id INTEGER NOT NULL,
	status VARCHAR NOT NULL,
	channel_username VARCHAR NOT NULL,
	channel_title VARCHAR,
	channel_meta_json JSONB NOT NULL,
	params_json JSONB NOT NULL,
	posts JSONB NOT NULL,
	progress_current INTEGER NOT NULL,
	progress_total INTEGER NOT NULL,
	posts_count INTEGER NOT NULL,
	avg_views INTEGER,
	date_range_from VARCHAR,
	date_range_to VARCHAR,
	error_message TEXT,
	processing_started_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	finished_at TIMESTAMP WITH TIME ZONE,
	owner_user_id INTEGER NOT NULL,
	workspace_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(requested_by_user_id) REFERENCES users (id),
	FOREIGN KEY(owner_user_id) REFERENCES users (id),
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE INDEX ix_channel_parse_jobs_owner_user_id ON channel_parse_jobs (owner_user_id);

CREATE INDEX ix_channel_parse_jobs_workspace_id ON channel_parse_jobs (workspace_id);

CREATE TABLE channel_watches (
	id SERIAL NOT NULL,
	user_id INTEGER NOT NULL,
	channel_username VARCHAR NOT NULL,
	notify_on_new_report BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE UNIQUE INDEX uq_watch_user_channel ON channel_watches (user_id, channel_username);

CREATE TABLE collections (
	id SERIAL NOT NULL,
	title TEXT NOT NULL,
	theme VARCHAR NOT NULL,
	period_start TIMESTAMP WITH TIME ZONE NOT NULL,
	period_end TIMESTAMP WITH TIME ZONE NOT NULL,
	summary_md TEXT NOT NULL,
	post_ids JSONB NOT NULL,
	articles JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	owner_user_id INTEGER NOT NULL,
	workspace_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(owner_user_id) REFERENCES users (id),
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE INDEX ix_collections_owner_user_id ON collections (owner_user_id);

CREATE INDEX ix_collections_workspace_id ON collections (workspace_id);

CREATE TABLE posts (
	id SERIAL NOT NULL,
	text TEXT NOT NULL,
	source JSONB NOT NULL,
	chat_id BIGINT,
	message_id BIGINT,
	entities_json JSONB NOT NULL,
	post_url TEXT,
	photo_url TEXT,
	summary TEXT,
	title TEXT,
	area VARCHAR,
	tags JSONB NOT NULL,
	links JSONB NOT NULL,
	status VARCHAR NOT NULL,
	error_message TEXT,
	process_token VARCHAR,
	processing_started_at TIMESTAMP WITH TIME ZONE,
	processed_at TIMESTAMP WITH TIME ZONE,
	priority_score FLOAT NOT NULL,
	is_hidden BOOLEAN NOT NULL,
	embedding VECTOR(1536),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	owner_user_id INTEGER NOT NULL,
	workspace_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(owner_user_id) REFERENCES users (id),
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE INDEX ix_posts_links ON posts USING gin (links);

CREATE INDEX ix_posts_owner_user_id ON posts (owner_user_id);

CREATE INDEX ix_posts_status ON posts (status);

CREATE INDEX ix_posts_tags ON posts USING gin (tags);

CREATE INDEX ix_posts_workspace_id ON posts (workspace_id);

CREATE UNIQUE INDEX uq_personal_message ON posts (owner_user_id, chat_id, message_id) WHERE workspace_id IS NULL AND chat_id IS NOT NULL;

CREATE UNIQUE INDEX uq_team_message ON posts (workspace_id, chat_id, message_id) WHERE workspace_id IS NOT NULL AND chat_id IS NOT NULL;

CREATE TABLE qa_logs (
	id SERIAL NOT NULL,
	user_id INTEGER NOT NULL,
	question TEXT NOT NULL,
	answer_md TEXT NOT NULL,
	matched_post_ids JSONB NOT NULL,
	matched_links JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	owner_user_id INTEGER NOT NULL,
	workspace_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id),
	FOREIGN KEY(owner_user_id) REFERENCES users (id),
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE INDEX ix_qa_logs_owner_user_id ON qa_logs (owner_user_id);

CREATE INDEX ix_qa_logs_workspace_id ON qa_logs (workspace_id);

CREATE TABLE channel_voice_reports (
	id SERIAL NOT NULL,
	job_id INTEGER NOT NULL,
	status VARCHAR NOT NULL,
	metrics_json JSONB,
	post_analyses_json JSONB,
	profile_json JSONB,
	chart_data_json JSONB,
	report_sections_json JSONB,
	report_md TEXT,
	confidence FLOAT,
	model VARCHAR,
	tokens_used INTEGER,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (job_id),
	FOREIGN KEY(job_id) REFERENCES channel_parse_jobs (id)
);

CREATE TABLE research_reports (
	id SERIAL NOT NULL,
	post_id INTEGER NOT NULL,
	link_key VARCHAR NOT NULL,
	status VARCHAR NOT NULL,
	topic TEXT,
	report_md TEXT NOT NULL,
	sources_json JSONB NOT NULL,
	error_message TEXT,
	model VARCHAR,
	tokens_used INTEGER,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	owner_user_id INTEGER NOT NULL,
	workspace_id INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(post_id) REFERENCES posts (id),
	FOREIGN KEY(owner_user_id) REFERENCES users (id),
	FOREIGN KEY(workspace_id) REFERENCES workspaces (id)
);

CREATE INDEX ix_research_reports_owner_user_id ON research_reports (owner_user_id);

CREATE INDEX ix_research_reports_workspace_id ON research_reports (workspace_id);

CREATE UNIQUE INDEX uq_research_target ON research_reports (post_id, link_key);

GRANT USAGE ON SCHEMA public TO bnb_links_app;

DO $$
DECLARE
    app_table text;
    app_sequence regclass;
BEGIN
    FOREACH app_table IN ARRAY ARRAY[
        'channel_parse_jobs', 'channel_voice_reports', 'channel_watches',
        'collections', 'posts', 'qa_logs', 'research_reports', 'users', 'workspaces'
    ] LOOP
        EXECUTE format(
            'REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon, authenticated, service_role',
            app_table
        );
        EXECUTE format(
            'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO bnb_links_app',
            app_table
        );
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', app_table);
        EXECUTE format(
            'CREATE POLICY bnb_links_backend ON public.%I TO bnb_links_app USING (true) WITH CHECK (true)',
            app_table
        );

        app_sequence := pg_get_serial_sequence(format('public.%I', app_table), 'id')::regclass;
        EXECUTE format(
            'REVOKE ALL ON SEQUENCE %s FROM PUBLIC, anon, authenticated, service_role',
            app_sequence
        );
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %s TO bnb_links_app', app_sequence);
    END LOOP;
END
$$;


-- Русские описания таблиц и полей BnB Links. Повторное применение обновляет комментарии.

COMMENT ON TABLE public."workspaces" IS 'Рабочие области команд. Содержат настройки команды, подключённые Telegram-чаты и сохранённые представления.';
COMMENT ON TABLE public."users" IS 'Пользователи приложения. Telegram-профиль, доступ, роль в команде и персональные сохранённые представления.';
COMMENT ON TABLE public."posts" IS 'Сохранённые материалы из Telegram и добавленные вручную. Одна строка содержит материал, вложенные ссылки и результаты обработки.';
COMMENT ON TABLE public."collections" IS 'Выпуски дайджеста и подборки материалов за период. Содержат итоговый текст и список отобранных статей.';
COMMENT ON TABLE public."research_reports" IS 'Отчёты углублённого исследования ссылки внутри сохранённого материала. Цель задаётся парой post_id и link_key.';
COMMENT ON TABLE public."qa_logs" IS 'История вопросов к базе материалов и ответов ИИ с найденными материалами и ссылками.';
COMMENT ON TABLE public."channel_parse_jobs" IS 'Задания разбора Telegram-каналов. Параметры, ход выполнения, собранные посты и статистика.';
COMMENT ON TABLE public."channel_voice_reports" IS 'Отчёты Voice DNA о стиле и речевом профиле Telegram-канала. Один отчёт относится к одному заданию разбора.';
COMMENT ON TABLE public."channel_watches" IS 'Список Telegram-каналов, за которыми следят пользователи, и настройки уведомлений о новых отчётах.';
COMMENT ON COLUMN public."channel_parse_jobs"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."channel_parse_jobs"."requested_by_user_id" IS 'Пользователь, запустивший разбор канала. Ссылка на users.id.';
COMMENT ON COLUMN public."channel_parse_jobs"."status" IS 'Этап задания. pending — ожидание, validating — проверка, scraping — сбор, storing — сохранение, analyzing — анализ, done — завершено, failed — ошибка.';
COMMENT ON COLUMN public."channel_parse_jobs"."channel_username" IS 'Имя Telegram-канала, выбранного для разбора.';
COMMENT ON COLUMN public."channel_parse_jobs"."channel_title" IS 'Название Telegram-канала.';
COMMENT ON COLUMN public."channel_parse_jobs"."channel_meta_json" IS 'JSON-объект метаданных Telegram-канала.';
COMMENT ON COLUMN public."channel_parse_jobs"."params_json" IS 'JSON-объект параметров запуска разбора, включая ограничения и выбранный период.';
COMMENT ON COLUMN public."channel_parse_jobs"."posts" IS 'JSON-массив собранных постов канала. Содержит тексты, даты публикации, ссылки, просмотры, реакции и другие доступные данные.';
COMMENT ON COLUMN public."channel_parse_jobs"."progress_current" IS 'Текущий счётчик прогресса выполнения задания.';
COMMENT ON COLUMN public."channel_parse_jobs"."progress_total" IS 'Общее значение счётчика прогресса задания.';
COMMENT ON COLUMN public."channel_parse_jobs"."posts_count" IS 'Количество собранных постов канала.';
COMMENT ON COLUMN public."channel_parse_jobs"."avg_views" IS 'Среднее арифметическое просмотров постов с известным числом просмотров, сохранённое как целое число.';
COMMENT ON COLUMN public."channel_parse_jobs"."date_range_from" IS 'Начало диапазона дат постов, зафиксированного для разбора, в строковом представлении.';
COMMENT ON COLUMN public."channel_parse_jobs"."date_range_to" IS 'Конец диапазона дат постов, зафиксированного для разбора, в строковом представлении.';
COMMENT ON COLUMN public."channel_parse_jobs"."error_message" IS 'Сообщение об ошибке последней обработки. Может быть пустым при отсутствии ошибки.';
COMMENT ON COLUMN public."channel_parse_jobs"."processing_started_at" IS 'Дата и время начала выполнения задания.';
COMMENT ON COLUMN public."channel_parse_jobs"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."channel_parse_jobs"."finished_at" IS 'Дата и время завершения задания.';
COMMENT ON COLUMN public."channel_parse_jobs"."owner_user_id" IS 'Владелец записи, ссылка на users.id. Используется вместе с workspace_id для выбора личной или командной области.';
COMMENT ON COLUMN public."channel_parse_jobs"."workspace_id" IS 'Рабочая область команды, ссылка на workspaces.id. Пустое значение означает личную область.';
COMMENT ON COLUMN public."channel_voice_reports"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."channel_voice_reports"."job_id" IS 'Задание разбора канала, по которому построен отчёт. Ссылка на channel_parse_jobs.id. Значение уникально.';
COMMENT ON COLUMN public."channel_voice_reports"."status" IS 'Состояние отчёта. pending — ожидает, done — готов, failed — ошибка.';
COMMENT ON COLUMN public."channel_voice_reports"."metrics_json" IS 'JSON-объект агрегированных метрик стиля и текста канала.';
COMMENT ON COLUMN public."channel_voice_reports"."post_analyses_json" IS 'JSON-массив результатов анализа отдельных постов канала.';
COMMENT ON COLUMN public."channel_voice_reports"."profile_json" IS 'JSON-объект итогового речевого профиля канала.';
COMMENT ON COLUMN public."channel_voice_reports"."chart_data_json" IS 'JSON-объект данных для диаграмм и графиков отчёта.';
COMMENT ON COLUMN public."channel_voice_reports"."report_sections_json" IS 'JSON-объект структурированных разделов отчёта, используемых интерфейсом.';
COMMENT ON COLUMN public."channel_voice_reports"."report_md" IS 'Полный текст отчёта о речевом профиле в формате Markdown.';
COMMENT ON COLUMN public."channel_voice_reports"."confidence" IS 'Числовая оценка уверенности в результате анализа речевого профиля.';
COMMENT ON COLUMN public."channel_voice_reports"."model" IS 'Название модели ИИ, использованной для формирования результата.';
COMMENT ON COLUMN public."channel_voice_reports"."tokens_used" IS 'Сохранённое количество токенов, затраченных моделью ИИ на результат.';
COMMENT ON COLUMN public."channel_voice_reports"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."channel_watches"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."channel_watches"."user_id" IS 'Пользователь, добавивший канал в список наблюдения. Ссылка на users.id.';
COMMENT ON COLUMN public."channel_watches"."channel_username" IS 'Имя Telegram-канала в списке наблюдения пользователя.';
COMMENT ON COLUMN public."channel_watches"."notify_on_new_report" IS 'Нужно ли уведомлять пользователя о появлении нового отчёта по каналу.';
COMMENT ON COLUMN public."channel_watches"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."collections"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."collections"."title" IS 'Заголовок выпуска дайджеста или подборки.';
COMMENT ON COLUMN public."collections"."theme" IS 'Тема или тематический фильтр подборки.';
COMMENT ON COLUMN public."collections"."period_start" IS 'Начало периода, за который сформирована подборка.';
COMMENT ON COLUMN public."collections"."period_end" IS 'Конец периода, за который сформирована подборка.';
COMMENT ON COLUMN public."collections"."summary_md" IS 'Итоговый текст подборки в формате Markdown.';
COMMENT ON COLUMN public."collections"."post_ids" IS 'JSON-массив идентификаторов связанных сохранённых материалов. Ссылки внутри JSON не контролируются внешним ключом PostgreSQL.';
COMMENT ON COLUMN public."collections"."articles" IS 'JSON-массив статей дайджеста с заголовками, адресами и описаниями. Здесь могут храниться статьи, найденные в интернете для выпуска.';
COMMENT ON COLUMN public."collections"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."collections"."owner_user_id" IS 'Владелец записи, ссылка на users.id. Используется вместе с workspace_id для выбора личной или командной области.';
COMMENT ON COLUMN public."collections"."workspace_id" IS 'Рабочая область команды, ссылка на workspaces.id. Пустое значение означает личную область.';
COMMENT ON COLUMN public."posts"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."posts"."text" IS 'Исходный текст сохранённого материала или подпись Telegram-сообщения.';
COMMENT ON COLUMN public."posts"."source" IS 'JSON-объект происхождения материала. Содержит тип источника, чат, отправителя, дату публикации, пересылку и дополнительные данные сообщения.';
COMMENT ON COLUMN public."posts"."chat_id" IS 'Числовой идентификатор исходного Telegram-чата. Вместе с message_id используется для защиты от повторного сохранения.';
COMMENT ON COLUMN public."posts"."message_id" IS 'Идентификатор исходного сообщения внутри Telegram-чата.';
COMMENT ON COLUMN public."posts"."entities_json" IS 'JSON-массив разметки Telegram-текста. Типы элементов, смещения, длины и адреса встроенных ссылок.';
COMMENT ON COLUMN public."posts"."post_url" IS 'Ссылка на исходное сообщение или публикацию, если она доступна.';
COMMENT ON COLUMN public."posts"."photo_url" IS 'Адрес фотографии материала для отображения в приложении.';
COMMENT ON COLUMN public."posts"."summary" IS 'Краткое резюме материала. Формируется ИИ или редактируется пользователем.';
COMMENT ON COLUMN public."posts"."area" IS 'Основная тематическая категория материала.';
COMMENT ON COLUMN public."posts"."tags" IS 'JSON-массив нормализованных тематических тегов материала.';
COMMENT ON COLUMN public."posts"."links" IS 'JSON-массив ссылок внутри материала. Каждый объект содержит ключ, URL, описание, теги, статус обработки и другие сведения о ссылке.';
COMMENT ON COLUMN public."posts"."status" IS 'Состояние обработки. pending — ожидает, processing — обрабатывается, done — завершена, partial — частичный результат, failed — ошибка.';
COMMENT ON COLUMN public."posts"."error_message" IS 'Сообщение об ошибке последней обработки. Может быть пустым при отсутствии ошибки.';
COMMENT ON COLUMN public."posts"."process_token" IS 'Служебный идентификатор попытки обработки для защиты от записи устаревшего результата параллельной задачи.';
COMMENT ON COLUMN public."posts"."processing_started_at" IS 'Дата и время начала текущей обработки материала.';
COMMENT ON COLUMN public."posts"."processed_at" IS 'Дата и время зафиксированного завершения обработки материала.';
COMMENT ON COLUMN public."posts"."priority_score" IS 'Числовой приоритет материала для ранжирования.';
COMMENT ON COLUMN public."posts"."is_hidden" IS 'Признак скрытия материала из обычных списков приложения.';
COMMENT ON COLUMN public."posts"."embedding" IS 'Вектор смыслового представления материала, 1536 чисел. Используется для семантического поиска.';
COMMENT ON COLUMN public."posts"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."posts"."owner_user_id" IS 'Владелец записи, ссылка на users.id. Используется вместе с workspace_id для выбора личной или командной области.';
COMMENT ON COLUMN public."posts"."workspace_id" IS 'Рабочая область команды, ссылка на workspaces.id. Пустое значение означает личную область.';
COMMENT ON COLUMN public."posts"."title" IS 'Заголовок карточки материала. Формируется автоматически или редактируется пользователем.';
COMMENT ON COLUMN public."qa_logs"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."qa_logs"."user_id" IS 'Пользователь, задавший вопрос. Ссылка на users.id.';
COMMENT ON COLUMN public."qa_logs"."question" IS 'Исходный вопрос пользователя к базе материалов.';
COMMENT ON COLUMN public."qa_logs"."answer_md" IS 'Ответ ИИ на вопрос в формате Markdown.';
COMMENT ON COLUMN public."qa_logs"."matched_post_ids" IS 'JSON-массив идентификаторов материалов, найденных для ответа.';
COMMENT ON COLUMN public."qa_logs"."matched_links" IS 'JSON-массив найденных ссылок и сведений о них, использованных для ответа.';
COMMENT ON COLUMN public."qa_logs"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."qa_logs"."owner_user_id" IS 'Владелец записи, ссылка на users.id. Используется вместе с workspace_id для выбора личной или командной области.';
COMMENT ON COLUMN public."qa_logs"."workspace_id" IS 'Рабочая область команды, ссылка на workspaces.id. Пустое значение означает личную область.';
COMMENT ON COLUMN public."research_reports"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."research_reports"."post_id" IS 'Материал, к которому относится исследование. Ссылка на posts.id.';
COMMENT ON COLUMN public."research_reports"."link_key" IS 'Ключ исследуемой ссылки внутри JSON-массива posts.links.';
COMMENT ON COLUMN public."research_reports"."status" IS 'Состояние исследования. pending — ожидает, processing — выполняется, done — завершено, failed — ошибка.';
COMMENT ON COLUMN public."research_reports"."topic" IS 'Тема исследования.';
COMMENT ON COLUMN public."research_reports"."report_md" IS 'Текст исследовательского отчёта в формате Markdown.';
COMMENT ON COLUMN public."research_reports"."sources_json" IS 'JSON-массив источников, использованных при подготовке исследования.';
COMMENT ON COLUMN public."research_reports"."error_message" IS 'Сообщение об ошибке последней обработки. Может быть пустым при отсутствии ошибки.';
COMMENT ON COLUMN public."research_reports"."model" IS 'Название модели ИИ, использованной для формирования результата.';
COMMENT ON COLUMN public."research_reports"."tokens_used" IS 'Сохранённое количество токенов, затраченных моделью ИИ на результат.';
COMMENT ON COLUMN public."research_reports"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."research_reports"."owner_user_id" IS 'Владелец записи, ссылка на users.id. Используется вместе с workspace_id для выбора личной или командной области.';
COMMENT ON COLUMN public."research_reports"."workspace_id" IS 'Рабочая область команды, ссылка на workspaces.id. Пустое значение означает личную область.';
COMMENT ON COLUMN public."users"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."users"."telegram_id" IS 'Уникальный числовой идентификатор пользователя в Telegram.';
COMMENT ON COLUMN public."users"."username" IS 'Имя пользователя в Telegram.';
COMMENT ON COLUMN public."users"."full_name" IS 'Полное имя из Telegram-профиля.';
COMMENT ON COLUMN public."users"."avatar_url" IS 'Адрес изображения профиля пользователя.';
COMMENT ON COLUMN public."users"."workspace_id" IS 'Рабочая область команды, ссылка на workspaces.id. Пустое значение означает личную область.';
COMMENT ON COLUMN public."users"."role" IS 'Роль в рабочей области. owner — владелец, member — участник.';
COMMENT ON COLUMN public."users"."joined_at" IS 'Дата и время присоединения пользователя к команде.';
COMMENT ON COLUMN public."users"."authorized_at" IS 'Дата и время зафиксированной авторизации пользователя.';
COMMENT ON COLUMN public."users"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';
COMMENT ON COLUMN public."workspaces"."id" IS 'Внутренний уникальный идентификатор записи. Заполняется последовательностью PostgreSQL.';
COMMENT ON COLUMN public."workspaces"."name" IS 'Название рабочей области команды.';
COMMENT ON COLUMN public."workspaces"."chats" IS 'JSON-массив подключённых Telegram-чатов с идентификатором, названием и временем добавления.';
COMMENT ON COLUMN public."workspaces"."created_at" IS 'Дата и время создания записи в базе с часовым поясом.';



COMMIT;
