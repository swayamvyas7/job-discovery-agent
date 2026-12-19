from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator
from backend.app.config import settings
from backend.app.database.base import Base

# Database engine configuration
# For SQLite, check_same_thread=False allows multi-threaded FastAPI access
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a SQLAlchemy database session and ensures cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db() -> None:
    """Creates database tables defined by SQLAlchemy models if they do not exist."""
    # Ensure all models are imported so Base.metadata knows about them
    from backend.app.models.job import Job, JobSourceReference
    from backend.app.models.search_history import SearchHistory
    from backend.app.models.source_health import SourceHealth

    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


# Additive, idempotent schema upgrades for databases created by older versions.
_ADDED_COLUMNS = {
    "jobs": {
        "relevance_score": "FLOAT",
        "match_reason": "VARCHAR(255)",
    },
}


def _add_missing_columns(bind=None) -> None:
    bind = bind or engine
    inspector = inspect(bind)
    with bind.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl_type in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl_type}"))
