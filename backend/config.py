from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Google OAuth2
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str = "http://localhost:8000/api/auth/callback"

    # Google Drive
    drive_root_folder_name: str = "Juvignac"

    # Anthropic
    anthropic_api_key: str
    anthropic_model: str = "claude-sonnet-4-6"

    # Database
    database_url: str = "sqlite:///./juvignac.db"

    # Email notifications (all optional — leave unset to disable)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    notify_recipient_email: Optional[str] = None
    notify_days_ahead: int = 3

    # App server
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    debug: bool = False

    @property
    def notifications_enabled(self) -> bool:
        return all([self.smtp_username, self.smtp_password, self.notify_recipient_email])


settings = Settings()
