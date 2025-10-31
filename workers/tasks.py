from datetime import datetime

from src.common.configs.settings import get_settings
from src.common.handlers.log_handler import get_logger
from src.services.trading_service import TradingService
from workers.celery_app import celery_app

log = get_logger()
settings = get_settings()

# Initialize trading service (shared across tasks)
trading_service = None


def get_trading_service() -> TradingService:
    """Get or initialize trading service instance"""
    global trading_service
    if trading_service is None:
        log.info("Initializing TradingService...")
        trading_service = TradingService(testnet=True)
        log.info("TradingService initialized successfully")
    return trading_service


@celery_app.task(name="workers.tasks.execute_trade")
def execute_trade():
    """
    Execute trade action - triggered every 5 minutes by Celery Beat
    Analyzes market using AI models and executes trades
    """
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    log.info("=" * 60)
    log.info("Trade Task Triggered!")
    log.info(f"Time: {current_time}")
    log.info("=" * 60)

    try:
        # Get trading service instance
        service = get_trading_service()

        # Get trading pair from settings or use default
        symbol = getattr(settings, "trading_symbol", "BTC-USDT")
        timeframe = getattr(settings, "trading_timeframe", "5m")

        log.info(f"Executing trading decision for {symbol} ({timeframe})...")

        # Execute trading decision (get signal, make trade, save to DB)
        result = service.execute_trading_decision(symbol=symbol, timeframe=timeframe)

        log.info("=" * 60)
        log.info("TASK COMPLETED")
        log.info(f"Status: {result['status']}")
        log.info(f"Action: {result.get('action_taken', 'N/A')}")
        log.info("=" * 60)

        return result

    except Exception as e:
        log.error(f"Error in execute_trade task: {e}", exc_info=True)
        return {
            "status": "error",
            "timestamp": current_time,
            "message": str(e),
        }
