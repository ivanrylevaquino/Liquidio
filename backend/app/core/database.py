from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from typing import Generator
from backend.app.core.config import settings

# SQLAlchemy 2.0 style Declarative Base class
class Base(DeclarativeBase):
    pass

# SQLite requires 'check_same_thread: False' for multi-threaded FastAPI workers
connect_args = {}
engine_options = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
elif settings.is_postgres:
    # Hosted Postgres (Supabase): its connection pooler in transaction mode does not
    # support prepared statements, idle connections get closed, and the free tier
    # allows few connections.
    connect_args = {"prepare_threshold": None, "connect_timeout": 10}
    engine_options = {"pool_pre_ping": True, "pool_recycle": 300, "pool_size": 5, "max_overflow": 5}

# Global database engine
engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False,
    **engine_options,
)

# Enforce foreign key constraints on SQLite connections
@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if settings.DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

# Session factory for generating independent database sessions per request
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

def get_db() -> Generator:
    """
    FastAPI dependency yielding a thread-local SQLAlchemy database session.
    Automatically closes the session after the request finishes.
    Usage in routes: db: Session = Depends(get_db)
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
