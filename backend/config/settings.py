from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env.local",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_name: str = "google-slide-optimizer"
    debug: bool = False
    cors_origins: str = "http://localhost:3000"

    # LLM
    anthropic_api_key: str = ""
    llm_provider_mode: str = "claude"

    # Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/callback"

    # Database — SQLite by default, no Postgres needed
    database_url: str = "sqlite+aiosqlite:///./gso.db"

    # Frontend
    next_public_api_url: str = "http://localhost:8000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]


settings = Settings()
