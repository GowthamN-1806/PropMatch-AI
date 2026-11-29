"""SQLAlchemy 2.0 engine, session factory, and FastAPI dependency."""

from collections.abc import Generator
import os
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


def resolve_database_url(database_url: str) -> str:
    """Resolve SQLite relative paths and normalize PostgreSQL URLs for SQLAlchemy 2.0 + psycopg."""
    cleaned = database_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned.removeprefix("postgres://")
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned.removeprefix("postgresql://")
    if cleaned.startswith("sqlite:///") and not cleaned.startswith(
        "sqlite:///:memory:"
    ):
        raw_path = cleaned.removeprefix("sqlite:///")
        db_path = Path(raw_path)
        if not db_path.is_absolute():
            db_path = (BACKEND_DIR / db_path).resolve()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"
    return cleaned


def _build_engine(database_url: str) -> Engine:
    resolved_url = resolve_database_url(database_url)
    connect_args: dict[str, object] = {}
    is_sqlite = resolved_url.startswith("sqlite")
    is_postgres = resolved_url.startswith("postgresql")

    engine_kwargs: dict[str, object] = {"pool_pre_ping": True}
    if is_sqlite:
        connect_args["check_same_thread"] = False
    elif is_postgres:
        if os.environ.get("VERCEL"):
            engine_kwargs["poolclass"] = NullPool
        else:
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 5
            engine_kwargs["pool_recycle"] = 300

    db_engine = create_engine(
        resolved_url,
        connect_args=connect_args,
        **engine_kwargs,
    )

    if is_sqlite:

        @event.listens_for(db_engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: object, _record: object) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


settings = get_settings()
engine = _build_engine(settings.DATABASE_URL)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session and close it after request completion."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> bool:
    """Verify database connectivity with a parameterized probe query."""
    with engine.connect() as connection:
        result = connection.execute(text("SELECT :probe"), {"probe": 1})
        return result.scalar() == 1
