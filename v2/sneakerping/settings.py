"""Settings from env vars (and `.env`). Local-only for now: config from CSVs, data in SQLite."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Config the co-founder edits: one CSV per tab (later: the Google Sheet).
    config_csv_dir: Path = Path("config/sample")
    # Live data (snapshots, users, watches, alerts, clicks...).
    db_path: Path = Path("data/sneakerping.db")

    telegram_bot_token: SecretStr | None = None
    admin_chat_id: str | None = None
    public_channel_id: str | None = None
    distill_secret: SecretStr | None = None

    public_base_url: str = "http://localhost:8000"

    # Politeness for store fetches.
    user_agent: str = "SneakerPingBot/0.1 (price alerts; contact via t.me/sneakerping)"
    http_timeout_s: float = 10.0
    min_seconds_between_requests_per_host: float = 1.0


@cache
def get_settings() -> Settings:
    return Settings()
