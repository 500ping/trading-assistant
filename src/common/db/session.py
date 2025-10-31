from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.common.configs.settings import get_settings
from src.common.handlers.log_handler import get_logger

log = get_logger()
settings = get_settings()

# Create SQLAlchemy engine
engine = create_engine(
    settings.mysql_url,
    pool_pre_ping=True,  # Enable connection health checks
    pool_size=10,  # Connection pool size
    max_overflow=20,  # Max overflow connections
    pool_recycle=3600,  # Recycle connections after 1 hour
    echo=settings.debug,  # Log SQL queries in debug mode
)

# Create session factory
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    """
    Dependency function to get database session.
    Use this in Flask routes or Celery tasks.

    Usage:
        from src.common.db.session import get_db

        db = next(get_db())
        try:
            # Your database operations
            result = db.query(Model).all()
            db.commit()
        finally:
            db.close()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session() -> Generator[Session, None, None]:
    """
    Context manager for database sessions.
    Automatically handles commit and rollback.

    Usage:
        from src.common.db.session import db_session

        with db_session() as db:
            user = db.query(User).first()
            db.add(new_model)
            # Auto commits on success, rollbacks on exception
    """
    session = SessionLocal()
    try:
        yield session
        session.commit()
        log.debug("Database session committed successfully")
    except Exception as e:
        session.rollback()
        log.error(f"Database session rollback due to error: {str(e)}")
        raise
    finally:
        session.close()
        log.debug("Database session closed")


def test_connection() -> bool:
    """
    Test database connection.

    Returns:
        True if connection successful, False otherwise
    """
    try:
        with engine.connect() as conn:
            conn.execute("SELECT 1")
        log.info("Database connection successful")
        return True
    except Exception as e:
        log.error(f"Database connection failed: {str(e)}")
        return False
