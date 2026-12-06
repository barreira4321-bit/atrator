"""Configurações centrais da aplicação."""
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+psycopg2://atrator:atrator@postgres:5432/atrator"
    REDIS_URL: str = "redis://redis:6379/0"
    SQLITE_DB_PATH: str = "/data/atrator.db"
    DEBUG: bool = True


settings = Settings()