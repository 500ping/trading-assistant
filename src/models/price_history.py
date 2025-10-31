from sqlalchemy import BigInteger, Column, Numeric, String

from src.models.base import BaseModel


class PriceHistory(BaseModel):
    """
    Price history model for caching OHLCV data.
    """

    __tablename__ = "price_history"

    symbol = Column(String(20), nullable=False, index=True)
    timeframe = Column(String(10), nullable=False)
    timestamp = Column(BigInteger, nullable=False, index=True)
    open = Column(Numeric(20, 8), nullable=False)
    high = Column(Numeric(20, 8), nullable=False)
    low = Column(Numeric(20, 8), nullable=False)
    close = Column(Numeric(20, 8), nullable=False)
    volume = Column(Numeric(20, 8), nullable=False)

    def __repr__(self) -> str:
        return (
            f"<PriceHistory(symbol={self.symbol}, timeframe={self.timeframe},"
            f" close={self.close})>"
        )
