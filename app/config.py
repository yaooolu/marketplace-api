from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "0.0.0.0"
    app_port: int = 8089
    app_debug: bool = False

    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"
    rabbitmq_task_queue: str = "shopee.tasks"
    rabbitmq_lazada_task_queue: str = "lazada.tasks"

    rpc_timeout: int = 60
    task_result_ttl: int = 600


@lru_cache
def get_settings() -> Settings:
    return Settings()
