from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "transactions_db"
    postgres_user: str = "txnuser"
    postgres_password: str = "txnpassword"

    database_url: str = (
        "postgresql+asyncpg://txnuser:txnpassword@db:5432/transactions_db"
    )
    sync_database_url: str = (
        "postgresql+psycopg2://txnuser:txnpassword@db:5432/transactions_db"
    )

    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"

    gemini_api_key: str = ""


settings = Settings()
