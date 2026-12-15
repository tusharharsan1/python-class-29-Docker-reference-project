from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    catalog_copies: str = "http://localhost:8000,http://localhost:8010"  # every copy of the catalog, by comma
    users_copies: str = "http://localhost:8001"
    check_seconds: float = 2.0  # how often we ask every copy for /health (a lab value: AWS uses 30)
    timeout_seconds: float = 10.0  # how long we wait for a copy before we answer 504
    send_traces: bool = False  # true only where Jaeger runs: read from SEND_TRACES


settings = Settings()
