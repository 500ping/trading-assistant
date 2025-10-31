from sqlalchemy import Column, Enum, String

from src.models.base import BaseModel


class TradeLog(BaseModel):
    """
    Trade log model for audit trail of trading actions.
    """

    __tablename__ = "trade_logs"

    request_id = Column(String(100), nullable=False, index=True)
    action = Column(String(50), nullable=False, index=True)
    symbol = Column(String(20), nullable=True)
    details = Column(String(2000), nullable=True)  # JSON string
    status = Column(Enum("success", "failed", name="log_status"), nullable=False)
    error_message = Column(String(500), nullable=True)

    def __repr__(self) -> str:
        return (
            f"<TradeLog(request_id={self.request_id}, action={self.action},"
            f" status={self.status})>"
        )
