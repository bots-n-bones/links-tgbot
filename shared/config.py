from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    default_workspace_id: int | None = None
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Telegram
    bot_token: str = ""
    # Optional public bot username, retained for deployment compatibility.
    bot_username: str = ""
    telegram_client_secret: str = ""
    telegram_client_id: str = ""  # BotFather Login Widget Client ID; defaults to bot ID
    allowed_user_ids: str = ""  # comma-separated telegram_id list, see allowed_user_id_list
    admin_user_id: str = ""  # telegram_id, see admin_user_id_int
    run_mode: str = "polling"  # polling | webhook
    telegram_webhook_secret: str = ""

    # OpenAI
    openai_api_key: str = ""
    openai_model_mini: str = "gpt-4o-mini"
    openai_model_report: str = "gpt-4o"
    openai_embedding_model: str = "text-embedding-3-small"

    # Database
    database_url: str = "postgresql+asyncpg://user:pass@localhost:5432/linkcollector"
    redis_url: str = "redis://localhost:6379/0"

    # App
    dashboard_url: str = "http://localhost:8000"
    basic_auth_user: str = "admin"
    basic_auth_pass: str = ""
    # Подписывает cookie-сессию (SessionMiddleware) — личный кабинет, см. план
    # "Личный кабинет + workspace". Сгенерировать один раз: secrets.token_hex(32).
    session_secret_key: str = "dev-insecure-session-secret-change-me"

    # Schedule
    batch_cron_hours: str = "8,20"
    collection_cron_day: str = "mon"
    collection_cron_hour: int = 9

    # Channel Parser + Voice DNA (see TZ_CHANNELS.md)
    channel_parse_max_posts: int = 1000
    channel_scrape_delay_sec: float = 1.5
    voice_dna_report_language: str = "ru"
    voice_dna_sample_posts: int = 5
    voice_dna_batch_size: int = 8

    env: str = "dev"
    local_admin_auto_login: bool = False
    outbound_public_dns: bool = False
    schema_v2_reset: bool = False
    celery_queue: str = "bnb_v2"

    @property
    def telegram_login_client_id(self) -> str:
        value = self.telegram_client_id.strip() or self.bot_token.partition(":")[0]
        return value if value.isascii() and value.isdigit() and int(value) > 0 else ""

    @property
    def allowed_user_id_list(self) -> list[int]:
        return [int(x) for x in self.allowed_user_ids.split(",") if x.strip()]

    @property
    def admin_user_id_int(self) -> int | None:
        return int(self.admin_user_id) if self.admin_user_id.strip() else None

    @property
    def batch_cron_hour_list(self) -> list[int]:
        return [int(h) for h in self.batch_cron_hours.split(",") if h.strip()]

    @property
    def is_test(self) -> bool:
        return self.env == "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
