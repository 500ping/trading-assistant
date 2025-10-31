from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.orm import DeclarativeBase


def utc_now():
    """Get current UTC time with timezone info"""
    return datetime.now(timezone.utc)


class BaseModel(DeclarativeBase):
    """
    Base model class that includes common fields for all models.
    All models should inherit from this class.

    Provides:
        - id: Primary key (BigInteger, auto-increment)
        - created_at: Timestamp when record was created (with timezone)
        - updated_at: Timestamp when record was last updated (with timezone)
    """

    __abstract__ = True

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    @declared_attr
    def __tablename__(cls) -> str:
        """Generate __tablename__ automatically from class name"""
        # Convert CamelCase to snake_case
        name = cls.__name__
        return "".join(["_" + c.lower() if c.isupper() else c for c in name]).lstrip(
            "_"
        )

    def __repr__(self) -> str:
        """String representation of the model"""
        return f"<{self.__class__.__name__}(id={self.id})>"

    def to_dict(self) -> dict:
        """
        Convert model instance to dictionary.

        Returns:
            Dictionary representation of the model
        """
        return {
            column.name: getattr(self, column.name) for column in self.__table__.columns
        }
