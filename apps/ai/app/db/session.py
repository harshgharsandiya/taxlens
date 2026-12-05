from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Base


@lru_cache(maxsize=2)
def get_engine(postgres_url: str | None = None) -> Engine:
    """Create and cache a SQLAlchemy engine."""
    url = postgres_url or get_settings().postgres_url
    return create_engine(url, pool_pre_ping=True)


def get_session_factory(postgres_url: str | None = None) -> sessionmaker[Session]:
    """Return a configured sessionmaker."""
    return sessionmaker(bind=get_engine(postgres_url), autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(postgres_url: str | None = None) -> Generator[Session, None, None]:
    """Transactional session context manager."""
    factory = get_session_factory(postgres_url)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ensure_tables(postgres_url: str | None = None) -> None:
    """Create tables if they do not exist (safe fallback alongside Alembic)."""
    Base.metadata.create_all(bind=get_engine(postgres_url))
