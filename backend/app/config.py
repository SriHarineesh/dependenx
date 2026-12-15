"""Environment-based configuration (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DEPENDENX_", env_file=".env", extra="ignore")

    data_dir: Path = BACKEND_DIR / "data"
    database_url: str = ""  # empty -> SQLite file in data_dir; set postgresql+psycopg://... for PostgreSQL
    github_token: str = ""  # never sent to the browser
    github_api: str = "https://api.github.com"
    max_upload_mb: int = 50
    max_extract_mb: int = 200
    max_extract_files: int = 20000
    max_diff_kb: int = 2048
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    seed_sample: bool = True
    log_level: str = "INFO"

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(self.data_dir / 'dependenx.db').as_posix()}"

    @property
    def repos_dir(self) -> Path:
        p = self.data_dir / "repos"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def work_dir(self) -> Path:
        p = self.data_dir / "work"
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    import os

    s = Settings()
    # Also accept the conventional GITHUB_TOKEN variable.
    if not s.github_token and os.getenv("GITHUB_TOKEN"):
        s.github_token = os.environ["GITHUB_TOKEN"]
    return s
