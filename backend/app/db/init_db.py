"""Database schema initialization helper."""

from sqlalchemy.engine import Engine

from app.db.base import Base
from app.db.session import engine


def init_db(target_engine: Engine | None = None) -> None:
    """Create all registered SQLAlchemy tables if they do not yet exist."""
    # Import models package to guarantee all ORM mappers are registered on Base.metadata.
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)
