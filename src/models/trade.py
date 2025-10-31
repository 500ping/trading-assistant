from sqlalchemy import Column, Enum, Numeric, String

from src.models.base import BaseModel


class Trade(BaseModel):
    """
    Trade model for storing trading orders and executions.
    """

    __tablename__ = "trades"

    symbol = Column(String(20), nullable=False, index=True)
    side = Column(Enum("buy", "sell", name="trade_side"), nullable=False)
    type = Column(
        Enum("market", "limit", "stop", "stop_limit", name="trade_type"),
        nullable=False,
    )
    amount = Column(Numeric(20, 8), nullable=False)
    price = Column(Numeric(20, 8), nullable=True)
    filled_amount = Column(Numeric(20, 8), default=0)
    status = Column(
        Enum("open", "closed", "canceled", "failed", name="trade_status"),
        nullable=False,
        index=True,
    )
    order_id = Column(String(100), nullable=True, index=True)

    def __repr__(self) -> str:
        return (
            f"<Trade(id={self.id}, symbol={self.symbol}, side={self.side},"
            f" status={self.status})>"
        )
