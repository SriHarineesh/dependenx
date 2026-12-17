"""Database engine/session. SQLite by default, PostgreSQL via DEPENDENX_DATABASE_URL."""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
_url = _settings.db_url
engine = create_engine(
    _url,
    connect_args={"check_same_thread": False} if _url.startswith("sqlite") else {},
    pool_pre_ping=True,
)

if _url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - trivial
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables. The schema is small and additive, so create_all acts as the migration step
    (see docs/KNOWN_LIMITATIONS.md); SCHEMA_VERSION is recorded for future migrations."""
    from . import models  # noqa: F401 - register tables

    Base.metadata.create_all(engine)
    # Additive columns added after the first release.
    from sqlalchemy import inspect, text

    cols = {c["name"] for c in inspect(engine).get_columns("analyses")}
    if "source_service" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE analyses ADD COLUMN source_service VARCHAR(120)"))
