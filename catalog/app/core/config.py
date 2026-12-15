from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    supplier_base_url: str
    groq_api_key: str
    database_url: str
    groq_url: str = "https://api.groq.com/openai/v1/chat/completions"
    sql_echo: bool = False
    auth_jwks_url: str = "http://localhost:8001/.well-known/jwks.json"  # where the user service publishes its public key
    auth_issuer: str = "userauthservice"  # who must have made the token
    auth_audience: str = "shopnest-api"  # who the token must be for
    redis_url: str = "redis://localhost:6379/0"
    redis_timeout_seconds: float = 0.2  # a slow cache is worse than no cache, so we wait 200 milliseconds and not more
    gemini_api_key: str = ""  # read from the variable GEMINI_API_KEY, never written in a file
    user_service_url: str = "http://localhost:8001"  # the catalog asks it for the email of the customer
    payment_service_url: str = "http://localhost:8002"
    service_key: str = ""  # the key between our services: read from the variable SERVICE_KEY, never written in a file
    kafka_servers: str = "localhost:9092"
    send_traces: bool = False  # true only where Jaeger runs: read from SEND_TRACES
    hold_minutes: int = 40  # how long an order holds its stock: longer than the payment link (30) and one check (5)


settings = Settings()
