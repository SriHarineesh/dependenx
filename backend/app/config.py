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
    sample: str = "online-boutique"  # bundled sample in samples/<name>/ (tests use shoplite)
    log_level: str = "INFO"
    gemini_api_key: str = ""  # optional; also read from GEMINI_API_KEY. Server-side only.
    gemini_model: str = "gemini-2.5-flash"
    frontend_url: str = ""  # also read from FRONTEND_URL; added to the allowed CORS origins
    # Google sign-in. The client ID is public (it is in every Google sign-in button); no client secret is used.
    google_client_id: str = ""  # also read from GOOGLE_CLIENT_ID
    # Signs session cookies. Empty -> a random key is generated once and stored in the database.
    secret_key: str = ""  # also read from SECRET_KEY. Server-side only.
    require_login: bool = False  # true -> every /api route except health and auth needs a signed-in user
    session_days: int = 7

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
    # Also accept the conventional variable names used in the deployment guide.
    if not s.github_token and os.getenv("GITHUB_TOKEN"):
        s.github_token = os.environ["GITHUB_TOKEN"]
    if not s.gemini_api_key and os.getenv("GEMINI_API_KEY"):
        s.gemini_api_key = os.environ["GEMINI_API_KEY"]
    if not s.database_url and os.getenv("DATABASE_URL"):
        s.database_url = os.environ["DATABASE_URL"]
    if s.database_url.startswith("postgres://"):
        s.database_url = "postgresql+psycopg://" + s.database_url[len("postgres://"):]
    elif s.database_url.startswith("postgresql://"):
        s.database_url = "postgresql+psycopg://" + s.database_url[len("postgresql://"):]
    if not s.google_client_id and os.getenv("GOOGLE_CLIENT_ID"):
        s.google_client_id = os.environ["GOOGLE_CLIENT_ID"]
    if not s.secret_key and os.getenv("SECRET_KEY"):
        s.secret_key = os.environ["SECRET_KEY"]
    s.google_client_id = s.google_client_id.strip()
    if not s.frontend_url and os.getenv("FRONTEND_URL"):
        s.frontend_url = os.environ["FRONTEND_URL"]
    if s.frontend_url and s.frontend_url not in s.cors_origins:
        s.cors_origins = f"{s.cors_origins},{s.frontend_url.rstrip('/')}"
    return s
