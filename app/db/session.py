"""SQLAlchemy engine and session factory."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.base_model import ContactCandidate, Event, Lead, OutreachDraft  # noqa: F401

settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    """Create database tables if they do not yet exist."""
    _ensure_sqlite_directory()
    Base.metadata.create_all(bind=engine)
    _ensure_runtime_columns()


def get_db() -> Generator[Session, None, None]:
    """Yield a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_sqlite_directory() -> None:
    """Create the SQLite parent directory when using a local file database."""
    if not settings.database_url.startswith("sqlite:///"):
        return

    database_path = settings.database_url.removeprefix("sqlite:///")
    if database_path == ":memory:":
        return

    Path(database_path).parent.mkdir(parents=True, exist_ok=True)


def _ensure_runtime_columns() -> None:
    """Add newer workflow columns to existing local databases without a migration tool."""
    inspector = inspect(engine)
    additions = {
        "events": {
            "workflow_status": "VARCHAR(50) NOT NULL DEFAULT 'Nieuw'",
            "latitude": "NUMERIC(10, 6)",
            "longitude": "NUMERIC(10, 6)",
            "distance_km": "NUMERIC(10, 1)",
            "proximity_label": "VARCHAR(50)",
        },
        "contact_candidates": {"workflow_status": "VARCHAR(50) NOT NULL DEFAULT 'Nieuw'"},
        "outreach_drafts": {"workflow_status": "VARCHAR(50) NOT NULL DEFAULT 'Niet verstuurd'"},
    }
    with engine.begin() as connection:
        for table_name, expected_columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table_name)}
            for column_name, definition in expected_columns.items():
                if column_name in existing:
                    continue
                connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"))
