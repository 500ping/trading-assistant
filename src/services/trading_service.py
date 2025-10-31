"""Trading service for executing trades based on bot decisions"""

from datetime import datetime
from typing import Dict, Optional

from src.common.configs.settings import get_settings
from src.common.db.session import db_session
from src.common.handlers.log_handler import get_logger
from src.common.okx.okx_client import OKXClient
from src.common.trading_bot import TradingBot
from src.models.trade import Trade
from src.models.trade_log import TradeLog
from src.models.trading_signal import TradingSignal

log = get_logger()
settings = get_settings()


class TradingService:
    """Service for executing trades based on AI predictions"""

    def __init__(self, testnet: bool = True):
        """
        Initialize trading service

        Args:
            testnet: If True, use OKX testnet for safe testing
        """
        self.testnet = testnet
        self.okx_client = OKXClient(testnet=testnet)
        self.trading_bot = None
        self.max_open_orders = 10
        self.order_amount_usd = 10.0

    def get_trading_bot(self) -> TradingBot:
        """Get or initialize trading bot instance"""
        if self.trading_bot is None:
            log.info("Initializing TradingBot in TradingService...")
            self.trading_bot = TradingBot(model_dir="models", testnet=self.testnet)
            if not self.trading_bot.load_models():
                log.error("Failed to load trading bot models!")
                raise RuntimeError("Trading bot models not loaded")
            log.info("TradingBot initialized successfully")
        return self.trading_bot

    def get_open_order_count(self, symbol: str) -> int:
        """
        Get number of open BUY orders for symbol

        Args:
            symbol: Trading pair (e.g., BTC-USDT)

        Returns:
            Number of open BUY orders
        """
        try:
            open_orders = self.okx_client.get_open_orders(symbol)
            if open_orders:
                # Count only BUY orders
                buy_orders = [o for o in open_orders if o.get("side") == "buy"]
                return len(buy_orders)
            return 0
        except Exception as e:
            log.error(f"Error getting open order count: {e}", exc_info=True)
            return 0

    def execute_buy_order(self, symbol: str, price: float) -> Optional[Dict]:
        """
        Execute a buy order if conditions are met

        Args:
            symbol: Trading pair (e.g., BTC-USDT)
            price: Current market price

        Returns:
            Order result or None if conditions not met
        """
        try:
            # Check open order count
            open_count = self.get_open_order_count(symbol)
            log.info(f"Current open BUY orders: {open_count}/{self.max_open_orders}")

            if open_count >= self.max_open_orders:
                log.warning(
                    f"Max open orders ({self.max_open_orders}) reached. "
                    "Skipping BUY order."
                )
                return None

            # Calculate amount: $10 worth of BTC
            amount = self.order_amount_usd / price
            log.info(
                f"Placing BUY order: {amount:.8f} BTC at ${price:,.2f} "
                f"(~${self.order_amount_usd})"
            )

            # Place market buy order
            result = self.okx_client.buy(symbol, amount)

            if result:
                log.info(f"BUY order placed successfully: {result}")
                return result
            else:
                log.error("BUY order failed")
                return None

        except Exception as e:
            log.error(f"Error executing buy order: {e}", exc_info=True)
            return None

    def execute_sell_all(self, symbol: str) -> Dict:
        """
        Sell all BTC and cancel all pending orders

        Args:
            symbol: Trading pair (e.g., BTC-USDT)

        Returns:
            Dict with sell result and cancelled orders count
        """
        result = {"sell_order": None, "cancelled_count": 0, "errors": []}

        try:
            # Step 1: Cancel all open orders
            log.info("Cancelling all open orders...")
            cancelled_count = self.okx_client.cancel_all_orders(symbol)
            result["cancelled_count"] = cancelled_count
            if cancelled_count > 0:
                log.info(f"Cancelled {cancelled_count} orders")
            else:
                log.info("No open orders to cancel")

            # Step 2: Sell all BTC
            log.info("Selling all BTC...")
            sell_result = self.okx_client.sell_all(symbol)

            if sell_result:
                result["sell_order"] = sell_result
                log.info(f"SELL ALL order placed successfully: {sell_result}")
            else:
                log.warning("No BTC balance to sell or sell failed")
                result["errors"].append("No BTC balance or sell failed")

        except Exception as e:
            log.error(f"Error executing sell all: {e}", exc_info=True)
            result["errors"].append(str(e))

        return result

    def save_trade_to_db(
        self, symbol: str, side: str, amount: float, price: float, order_result: Dict
    ) -> Optional[Trade]:
        """
        Save trade to database

        Args:
            symbol: Trading pair
            side: 'buy' or 'sell'
            amount: Trade amount
            price: Trade price
            order_result: Order result from exchange

        Returns:
            Trade instance or None
        """
        try:
            with db_session() as session:
                trade = Trade(
                    symbol=symbol,
                    side=side,
                    type="market",
                    amount=amount,
                    price=price,
                    filled_amount=order_result.get("filled", 0),
                    status="open" if order_result.get("status") == "open" else "closed",
                    order_id=order_result.get("id"),
                )
                session.add(trade)
                session.commit()
                log.info(f"Trade saved to database (ID: {trade.id})")
                return trade
        except Exception as e:
            log.error(f"Failed to save trade to database: {e}", exc_info=True)
            return None

    def save_trade_log(
        self, action: str, symbol: str, details: str, status: str, error: str = None
    ) -> Optional[TradeLog]:
        """
        Save trade log to database

        Args:
            action: Action performed (e.g., 'BUY', 'SELL_ALL')
            symbol: Trading pair
            details: JSON details of the action
            status: 'success' or 'failed'
            error: Error message if failed

        Returns:
            TradeLog instance or None
        """
        try:
            with db_session() as session:
                trade_log = TradeLog(
                    request_id=log._request_id if hasattr(log, "_request_id") else "",
                    action=action,
                    symbol=symbol,
                    details=details,
                    status=status,
                    error_message=error,
                )
                session.add(trade_log)
                session.commit()
                log.info(f"Trade log saved to database (ID: {trade_log.id})")
                return trade_log
        except Exception as e:
            log.error(f"Failed to save trade log to database: {e}", exc_info=True)
            return None

    def execute_trading_decision(
        self, symbol: str = None, timeframe: str = None
    ) -> Dict:
        """
        Main method to execute trading based on bot decision

        Args:
            symbol: Trading pair (default from settings)
            timeframe: Timeframe (default from settings)

        Returns:
            Dict with execution results
        """
        symbol = symbol or getattr(settings, "trading_symbol", "BTC-USDT")
        timeframe = timeframe or getattr(settings, "trading_timeframe", "5m")

        log.info("=" * 60)
        log.info("EXECUTING TRADING DECISION")
        log.info("=" * 60)

        result = {
            "status": "error",
            "timestamp": datetime.now().isoformat(),
            "symbol": symbol,
            "decision": None,
            "action_taken": None,
            "trade_result": None,
            "signal_id": None,
        }

        try:
            # Step 1: Get trading bot decision
            bot = self.get_trading_bot()
            decision = bot.make_decision(symbol=symbol, timeframe=timeframe)

            if decision is None:
                log.error("Failed to get trading decision")
                result["error"] = "Failed to get trading decision"
                return result

            result["decision"] = {
                "action": decision["final_action"],
                "confidence": decision["confidence"],
                "price": decision["current_price"],
                "votes": decision["votes"],
            }

            # Step 2: Save signal to database
            try:
                with db_session() as session:
                    signal = TradingSignal(
                        symbol=decision["symbol"],
                        timeframe=decision["timeframe"],
                        signal=decision["final_action"],
                        confidence=decision["confidence"],
                        price=decision["current_price"],
                        votes_buy=decision["votes"]["BUY"],
                        votes_sell=decision["votes"]["SELL"],
                        sell_aggressive_prediction=decision["models"][
                            "sell_aggressive"
                        ]["prediction"],
                        sell_aggressive_probability=decision["models"][
                            "sell_aggressive"
                        ]["probability"],
                        buy_aggressive_prediction=decision["models"]["buy_aggressive"][
                            "prediction"
                        ],
                        buy_aggressive_probability=decision["models"]["buy_aggressive"][
                            "probability"
                        ],
                        indicator_signal=decision["indicators"]["signal"],
                        indicator_strength=decision["indicators"]["strength"],
                        reasons=", ".join(decision["indicators"]["reasons"][:5]),
                    )
                    session.add(signal)
                    session.commit()
                    result["signal_id"] = signal.id
                    log.info(f"Trading signal saved (ID: {signal.id})")
            except Exception as db_error:
                log.error(
                    f"Failed to save signal to database: {db_error}", exc_info=True
                )

            # Step 3: Execute trade based on decision
            action = decision["final_action"]
            price = decision["current_price"]

            if action == "BUY":
                log.info("Decision: BUY - Checking conditions...")
                order_result = self.execute_buy_order(symbol, price)

                if order_result:
                    result["action_taken"] = "BUY"
                    result["trade_result"] = order_result
                    result["status"] = "success"

                    # Save trade to DB
                    amount = self.order_amount_usd / price
                    self.save_trade_to_db(symbol, "buy", amount, price, order_result)

                    # Save trade log
                    self.save_trade_log(
                        action="BUY",
                        symbol=symbol,
                        details=f"Amount: {amount:.8f}, Price: ${price:,.2f}",
                        status="success",
                    )
                else:
                    result["action_taken"] = "BUY_SKIPPED"
                    result["status"] = "skipped"
                    result["reason"] = "Max open orders reached or order failed"

                    # Save trade log
                    self.save_trade_log(
                        action="BUY_SKIPPED",
                        symbol=symbol,
                        details=f"Price: ${price:,.2f}",
                        status="failed",
                        error="Max open orders or failed",
                    )

            elif action == "SELL":
                log.info("Decision: SELL - Selling all and cancelling orders...")
                sell_result = self.execute_sell_all(symbol)

                result["action_taken"] = "SELL_ALL"
                result["trade_result"] = sell_result
                result["status"] = (
                    "success" if not sell_result.get("errors") else "partial"
                )

                # Save trade log
                self.save_trade_log(
                    action="SELL_ALL",
                    symbol=symbol,
                    details=(
                        f"Cancelled: {sell_result['cancelled_count']}, "
                        f"Sell: {sell_result['sell_order'] is not None}"
                    ),
                    status="success" if not sell_result.get("errors") else "failed",
                    error=", ".join(sell_result.get("errors", [])) or None,
                )

                # Save sell trade if successful
                if sell_result.get("sell_order"):
                    sell_order = sell_result["sell_order"]
                    self.save_trade_to_db(
                        symbol,
                        "sell",
                        sell_order.get("amount", 0),
                        price,
                        sell_order,
                    )

            # Log summary
            log.info("=" * 60)
            log.info("EXECUTION SUMMARY")
            log.info("=" * 60)
            log.info(f"Decision: {action}")
            log.info(f"Action Taken: {result['action_taken']}")
            log.info(f"Status: {result['status']}")
            log.info("=" * 60)

            return result

        except Exception as e:
            log.error(f"Error in execute_trading_decision: {e}", exc_info=True)
            result["error"] = str(e)
            result["status"] = "error"

            # Save error log
            self.save_trade_log(
                action="ERROR",
                symbol=symbol,
                details=f"Error: {str(e)}",
                status="failed",
                error=str(e),
            )

            return result
