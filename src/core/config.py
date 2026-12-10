"""Application settings loaded from environment or .env for Journal Desktop."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration without persisting user passwords on disk."""

    api_base_url: str = "https://msapi.top-academy.ru/api/v2"
    origin_url: str = "https://journal.top-academy.ru"
    referer_url: str = "https://journal.top-academy.ru/"
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    )
    request_timeout_seconds: float = 30.0
    keyring_service_name: str = "JournalDesktop"

    database_url: str = "sqlite:///./journal_desktop.db"
    storage_dir: Path = Path("./data")
    similarity_warning_threshold: float = 0.42
    max_history_items: int = 60
    max_attachment_bytes: int = 15 * 1024 * 1024
    max_assignment_attachment_bytes: int = 20 * 1024 * 1024

    top_academy_attachment_allowed_hosts: str = (
        "journal.top-academy.ru,msapi.top-academy.ru,"
        "fs.top-academy.ru,s3.twcstorage.ru"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def attachment_allowed_hosts(self) -> set[str]:
        """Return known TOP Academy hosts merged with any configured CDN mirrors."""
        known_hosts = {
            "journal.top-academy.ru",
            "msapi.top-academy.ru",
            "fs.top-academy.ru",
            "s3.twcstorage.ru",
        }
        configured_hosts = {
            host.strip().lower()
            for host in self.top_academy_attachment_allowed_hosts.split(",")
            if host.strip()
        }
        return known_hosts | configured_hosts


settings = Settings()
