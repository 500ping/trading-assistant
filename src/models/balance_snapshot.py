from sqlalchemy import Column, DateTime, Numeric, String

from src.models.base import BaseModel, utc_now


class BalanceSnapshot(BaseModel):
    """
    Balance snapshot model for tracking account balance over time.
    """

    __tablename__ = "balance_snapshots"

    currency = Column(String(10), nullable=False, index=True)
    free = Column(Numeric(20, 8), nullable=False)
    used = Column(Numeric(20, 8), nullable=False)
    total = Column(Numeric(20, 8), nullable=False)
    snapshot_at = Column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<BalanceSnapshot(currency={self.currency}, total={self.total})>"
