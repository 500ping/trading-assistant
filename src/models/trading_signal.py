from sqlalchemy import Column, Float, Integer, Numeric, String

from src.models.base import BaseModel


class TradingSignal(BaseModel):
    """
    Trading signal model for storing AI-generated trading signals.
    Captures ensemble model predictions and technical indicator analysis.
    """

    __tablename__ = "trading_signals"

    # Trading pair and timeframe
    symbol = Column(String(20), nullable=False, index=True)
    timeframe = Column(String(10), nullable=False, default="5m")

    # Final decision
    signal = Column(String(10), nullable=False, index=True)  # BUY or SELL
    confidence = Column(Float, nullable=False)  # 0.0 to 1.0
    price = Column(Numeric(20, 8), nullable=False)  # Current price

    # Voting results
    votes_buy = Column(Integer, nullable=False, default=0)
    votes_sell = Column(Integer, nullable=False, default=0)

    # Sell-aggressive model results
    sell_aggressive_prediction = Column(String(10), nullable=True)
    sell_aggressive_probability = Column(Float, nullable=True)

    # Buy-aggressive model results
    buy_aggressive_prediction = Column(String(10), nullable=True)
    buy_aggressive_probability = Column(Float, nullable=True)

    # Technical indicator results
    indicator_signal = Column(String(10), nullable=True)
    indicator_strength = Column(Float, nullable=True)
    reasons = Column(String(1000), nullable=True)  # Top reasons for the signal

    def __repr__(self) -> str:
        return (
            f"<TradingSignal(symbol={self.symbol}, signal={self.signal}, "
            f"confidence={self.confidence:.2%}, price={self.price})>"
        )
