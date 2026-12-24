from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./personal_gtd.db"
    migration_database_url: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    app_timezone: str = "Europe/Rome"
    app_secret_key: str = "dev-local-secret-change-me-in-production"
    frontend_url: str = "http://localhost:3000"
    public_backend_url: str = ""

    # Google Calendar OAuth2
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/calendar/oauth/callback"

    # Spotify OAuth2
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = "http://127.0.0.1:8000/api/v1/integrations/spotify/oauth/callback"

    # Geocoding / Google Places API (New)
    google_places_api_key: str = ""

    # AI Provider defaults
    ai_provider: str = "ollama"
    ai_model: str = "llama3.2"
    ai_base_url: str = "http://host.docker.internal:11434/v1"
    ai_api_key: str = ""

    # Wiki / Obsidian-style notes storage
    wiki_storage_backend: str = "local"
    wiki_gcs_bucket: str = ""
    wiki_gcs_prefix: str = ""
    wiki_local_dir: str = "./data/wiki"

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
