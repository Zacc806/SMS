from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+asyncpg://postgres:test@127.0.0.1:54329/atamura_sms_test"
    mobizon_api_key: str = ""
    mobizon_alpha_name: str = ""
    mobizon_base_url: str = "https://api.mobizon.kz"
    sms_force_dry_run: bool = False
    session_ttl_days: int = 30
    worker_enabled: bool = True
    worker_tick_seconds: float = 30.0


def load_config() -> AppConfig:
    return AppConfig()
