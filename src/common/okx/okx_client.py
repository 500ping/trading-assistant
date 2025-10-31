import base64
import hashlib
import hmac
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import ccxt
import pandas as pd
import requests

from src.common.configs.settings import get_settings
from src.common.handlers.log_handler import get_logger

log = get_logger()
settings = get_settings()


class OKXClient:
    """
    OKX Exchange Client for trading operations.
    Supports spot trading, order management, and market data retrieval.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        passphrase: Optional[str] = None,
        testnet: bool = False,
    ):
        """
        Initialize OKX client.

        Args:
            api_key: OKX API key
            api_secret: OKX API secret
            passphrase: OKX API passphrase
            testnet: If True, use testnet (demo trading)
        """
        self.api_key = api_key or getattr(settings, "okx_api_key", None)
        self.api_secret = api_secret or getattr(settings, "okx_api_secret", None)
        self.passphrase = passphrase or getattr(settings, "okx_passphrase", None)
        self.testnet = testnet

        # Initialize CCXT OKX exchange
        self.exchange = ccxt.okx(
            {
                "apiKey": self.api_key,
                "secret": self.api_secret,
                "password": self.passphrase,
                "enableRateLimit": True,
                "options": {
                    "defaultType": "spot",  # spot, swap, futures, option
                    "createMarketBuyOrderRequiresPrice": False,
                    # Set default trade mode for all orders
                    "defaultTdMode": "cash",  # cash = spot trading
                },
            }
        )

        if self.testnet:
            self.exchange.set_sandbox_mode(True)
            log.info("OKX Client initialized in TESTNET mode")
            # OKX demo trading uses AWS endpoint
            self.base_url = "https://www.okx.com"
        else:
            log.info("OKX Client initialized in PRODUCTION mode")
            self.base_url = "https://www.okx.com"

    def _generate_signature(
        self, timestamp: str, method: str, request_path: str, body: str = ""
    ) -> str:
        """
        Generate OKX API signature.

        Args:
            timestamp: ISO timestamp
            method: HTTP method (GET, POST, etc.)
            request_path: API endpoint path
            body: Request body (for POST)

        Returns:
            Base64 encoded signature
        """
        message = timestamp + method + request_path + body
        mac = hmac.new(
            bytes(self.api_secret, encoding="utf8"),
            bytes(message, encoding="utf-8"),
            digestmod=hashlib.sha256,
        )
        return base64.b64encode(mac.digest()).decode()

    def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        body: Optional[Dict] = None,
    ) -> Optional[Dict]:
        """
        Make direct HTTP request to OKX API.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (e.g., '/api/v5/trade/order')
            params: Query parameters
            body: Request body

        Returns:
            Response data or None if failed
        """
        try:
            timestamp = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
            request_path = endpoint

            if params:
                query_string = "&".join([f"{k}={v}" for k, v in params.items()])
                request_path += f"?{query_string}"

            body_str = ""
            if body:
                body_str = json.dumps(body)

            signature = self._generate_signature(timestamp, method, endpoint, body_str)

            headers = {
                "OK-ACCESS-KEY": self.api_key,
                "OK-ACCESS-SIGN": signature,
                "OK-ACCESS-TIMESTAMP": timestamp,
                "OK-ACCESS-PASSPHRASE": self.passphrase,
                "Content-Type": "application/json",
            }

            # Add demo trading flag for testnet
            if self.testnet:
                headers["x-simulated-trading"] = "1"

            url = self.base_url + endpoint

            if method == "GET":
                response = requests.get(url, headers=headers, params=params)
            elif method == "POST":
                response = requests.post(url, headers=headers, json=body)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

            response.raise_for_status()
            data = response.json()

            # Check OKX response code
            if data.get("code") != "0":
                log.error(f"OKX API error: {data}")
                return None

            return data.get("data", [])

        except Exception as e:
            log.error(f"Request failed: {str(e)}")
            return None

    def _normalize_symbol(self, symbol: str) -> str:
        """
        Normalize symbol to CCXT format (BTC/USDT).

        Args:
            symbol: Symbol in any format (BTC-USDT or BTC/USDT)

        Returns:
            Symbol in CCXT format (BTC/USDT)
        """
        # Replace dash with slash for CCXT compatibility
        return symbol.replace("-", "/")

    def get_current_price(self, symbol: str) -> Optional[float]:
        """
        Get current market price for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT' or 'BTC-USDT')

        Returns:
            Current price or None if failed
        """
        try:
            symbol = self._normalize_symbol(symbol)
            ticker = self.exchange.fetch_ticker(symbol)
            price = ticker["last"]
            log.info(f"Current price for {symbol}: {price}")
            return price
        except Exception as e:
            log.error(f"Failed to get current price for {symbol}: {str(e)}")
            return None

    def get_ticker(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get full ticker information for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT' or 'BTC-USDT')

        Returns:
            Ticker data dictionary or None if failed
        """
        try:
            symbol = self._normalize_symbol(symbol)
            ticker = self.exchange.fetch_ticker(symbol)
            log.debug(f"Ticker for {symbol}: {ticker}")
            return ticker
        except Exception as e:
            log.error(f"Failed to get ticker for {symbol}: {str(e)}")
            return None

    def get_history_prices(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 100,
        since: Optional[int] = None,
    ) -> Optional[pd.DataFrame]:
        """
        Get historical OHLCV data.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT' or 'BTC-USDT')
            timeframe: Timeframe ('1m', '5m', '15m', '1h', '4h', '1d', etc.)
            limit: Number of candles to fetch
            since: Timestamp in milliseconds (optional)

        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume
        """
        try:
            symbol = self._normalize_symbol(symbol)
            ohlcv = self.exchange.fetch_ohlcv(symbol, timeframe, since, limit)

            df = pd.DataFrame(
                ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"]
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            df["datetime"] = df["timestamp"]
            df.set_index("timestamp", inplace=True)

            log.info(f"Fetched {len(df)} historical candles for {symbol} ({timeframe})")
            return df
        except Exception as e:
            log.error(f"Failed to get history prices for {symbol}: {str(e)}")
            return None

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: float,
        price: Optional[float] = None,
        params: Optional[Dict] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Place an order on OKX using direct API.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT' or 'BTC-USDT')
            side: 'buy' or 'sell'
            order_type: 'market', 'limit', 'stop', etc.
            amount: Amount to buy/sell
            price: Price (required for limit orders)
            params: Additional parameters

        Returns:
            Order information or None if failed
        """
        try:
            symbol = self._normalize_symbol(symbol)

            # Convert CCXT format to OKX format (BTC/USDT -> BTC-USDT)
            okx_symbol = symbol.replace("/", "-")

            # OKX requires different tdMode based on account type:
            # - 'cash': Simple spot trading (non-margin)
            # - 'isolated': Isolated margin
            # - 'cross': Cross margin
            # For testnet, try 'cross' mode as demo accounts might require it
            trade_mode = "cross" if self.testnet else "cash"

            # For market orders, OKX requires size in quote currency (USDT) for buys
            # and base currency (BTC) for sells
            if order_type == "market" and side == "buy":
                # For market buy, sz is the USDT amount to spend
                # We need to convert from BTC amount to USDT amount
                if price is None:
                    # Get current price to calculate USDT amount
                    current_price = self.get_current_price(symbol)
                    if not current_price:
                        log.error("Cannot get current price for market buy order")
                        return None
                    price = current_price

                # Calculate USDT amount
                usdt_amount = amount * price

                # Build order request for market buy (sz in USDT)
                order_data = {
                    "instId": okx_symbol,
                    "tdMode": trade_mode,  # Use appropriate mode for account type
                    "side": side,
                    "ordType": order_type,
                    "sz": str(
                        round(usdt_amount, 2)
                    ),  # USDT amount, rounded to 2 decimals
                    "tgtCcy": "quote_ccy",  # Target currency is quote (USDT)
                }

                log.info(
                    f"Market BUY: {amount:.8f} BTC (~{usdt_amount:.2f} USDT) at"
                    f" ~${price:,.2f}"
                )
            else:
                # For limit orders and market sells, sz is the base currency amount
                order_data = {
                    "instId": okx_symbol,
                    "tdMode": trade_mode,  # Use appropriate mode for account type
                    "side": side,
                    "ordType": order_type,
                    "sz": str(amount),  # Base currency amount
                }

                # For market sell, specify target currency
                if order_type == "market" and side == "sell":
                    order_data["tgtCcy"] = "base_ccy"  # Target currency is base (BTC)

                # Add price for limit orders
                if price is not None and order_type == "limit":
                    order_data["px"] = str(price)

            # Add any additional params
            if params:
                order_data.update(params)

            log.info(f"Placing order: {order_data}")

            # Make API request
            result = self._make_request(
                method="POST",
                endpoint="/api/v5/trade/order",
                body=order_data,
            )

            if result and len(result) > 0:
                order_info = result[0]
                log.info(
                    f"Order placed: {side} {amount} {symbol} at"
                    f" {price if price else 'market'} - Order ID:"
                    f" {order_info.get('ordId')}"
                )
                # Convert to CCXT-like format for compatibility
                return {
                    "id": order_info.get("ordId"),
                    "clientOrderId": order_info.get("clOrdId"),
                    "symbol": symbol,
                    "side": side,
                    "type": order_type,
                    "amount": amount,
                    "price": price,
                    "status": "open",
                    "info": order_info,
                }
            else:
                log.error("Failed to place order - no data returned")
                return None

        except Exception as e:
            log.error(f"Failed to place order {side} {amount} {symbol}: {str(e)}")
            return None

    def buy(
        self, symbol: str, amount: float, price: Optional[float] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Place a buy order.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')
            amount: Amount to buy
            price: Price (None for market order)

        Returns:
            Order information or None if failed
        """
        order_type = "limit" if price else "market"
        return self.place_order(symbol, "buy", order_type, amount, price)

    def sell(
        self, symbol: str, amount: float, price: Optional[float] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Place a sell order.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')
            amount: Amount to sell
            price: Price (None for market order)

        Returns:
            Order information or None if failed
        """
        order_type = "limit" if price else "market"
        return self.place_order(symbol, "sell", order_type, amount, price)

    def get_order(self, order_id: str, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get order details by order ID.

        Args:
            order_id: Order ID
            symbol: Trading pair symbol

        Returns:
            Order details or None if failed
        """
        try:
            order = self.exchange.fetch_order(order_id, symbol)
            log.debug(f"Order {order_id} details: {order}")
            return order
        except Exception as e:
            log.error(f"Failed to get order {order_id}: {str(e)}")
            return None

    def get_all_orders(
        self, symbol: Optional[str] = None, limit: int = 100
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Get all orders (open, closed, canceled).

        Args:
            symbol: Trading pair symbol (optional, None for all pairs)
            limit: Maximum number of orders to fetch

        Returns:
            List of orders or None if failed
        """
        try:
            orders = self.exchange.fetch_orders(symbol, limit=limit)
            log.info(
                f"Fetched {len(orders)} orders" + (f" for {symbol}" if symbol else "")
            )
            return orders
        except Exception as e:
            log.error(f"Failed to get all orders: {str(e)}")
            return None

    def get_open_orders(
        self, symbol: Optional[str] = None
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Get all open (active) orders.

        Args:
            symbol: Trading pair symbol (optional, None for all pairs)

        Returns:
            List of open orders or None if failed
        """
        try:
            if symbol:
                symbol = self._normalize_symbol(symbol)
            orders = self.exchange.fetch_open_orders(symbol)
            log.info(
                f"Fetched {len(orders)} open orders"
                + (f" for {symbol}" if symbol else "")
            )
            return orders
        except Exception as e:
            log.error(f"Failed to get open orders: {str(e)}")
            return None

    def cancel_order(self, order_id: str, symbol: str) -> bool:
        """
        Cancel an order.

        Args:
            order_id: Order ID to cancel
            symbol: Trading pair symbol

        Returns:
            True if successful, False otherwise
        """
        try:
            self.exchange.cancel_order(order_id, symbol)
            log.info(f"Order {order_id} canceled successfully")
            return True
        except Exception as e:
            log.error(f"Failed to cancel order {order_id}: {str(e)}")
            return False

    def cancel_all_orders(self, symbol: Optional[str] = None) -> int:
        """
        Cancel all open orders.

        Args:
            symbol: Trading pair symbol (optional, None for all pairs)

        Returns:
            Number of orders canceled
        """
        try:
            open_orders = self.get_open_orders(symbol)
            if not open_orders:
                log.info("No open orders to cancel")
                return 0

            canceled_count = 0
            for order in open_orders:
                if self.cancel_order(order["id"], order["symbol"]):
                    canceled_count += 1

            log.info(f"Canceled {canceled_count} orders")
            return canceled_count
        except Exception as e:
            log.error(f"Failed to cancel all orders: {str(e)}")
            return 0

    def get_balance(self, currency: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Get account balance.

        Args:
            currency: Specific currency (e.g., 'BTC', 'USDT'), None for all

        Returns:
            Balance information or None if failed
        """
        try:
            balance = self.exchange.fetch_balance()

            if currency:
                if currency in balance:
                    result = {
                        "currency": currency,
                        "free": balance[currency]["free"],
                        "used": balance[currency]["used"],
                        "total": balance[currency]["total"],
                    }
                    log.info(f"Balance for {currency}: {result}")
                    return result
                else:
                    log.warning(f"Currency {currency} not found in balance")
                    return None

            log.debug(f"Full balance retrieved: {len(balance)} currencies")
            return balance
        except Exception as e:
            log.error(f"Failed to get balance: {str(e)}")
            return None

    def get_position(self, symbol: str) -> Optional[float]:
        """
        Get current position amount for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')

        Returns:
            Position amount or 0 if no position
        """
        try:
            # Extract base currency from symbol (e.g., 'BTC' from 'BTC/USDT')
            base_currency = symbol.split("/")[0]
            balance = self.get_balance(base_currency)

            if balance:
                position = balance.get("total", 0)
                log.info(f"Position for {symbol}: {position} {base_currency}")
                return position
            return 0
        except Exception as e:
            log.error(f"Failed to get position for {symbol}: {str(e)}")
            return 0

    def sell_all(
        self, symbol: str, price: Optional[float] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Sell all holdings of a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT' or 'BTC-USDT')
            price: Price (None for market order)

        Returns:
            Order information or None if failed
        """
        try:
            symbol = self._normalize_symbol(symbol)
            position = self.get_position(symbol)

            if position is None or position <= 0:
                log.warning(f"No position to sell for {symbol}")
                return None

            # Round to exchange precision
            amount = self.exchange.amount_to_precision(symbol, position)

            log.info(f"Selling all {amount} {symbol}")
            return self.sell(symbol, float(amount), price)
        except Exception as e:
            log.error(f"Failed to sell all for {symbol}: {str(e)}")
            return None

    def get_markets(self) -> Optional[List[str]]:
        """
        Get all available trading pairs.

        Returns:
            List of trading pair symbols or None if failed
        """
        try:
            markets = self.exchange.load_markets()
            symbols = list(markets.keys())
            log.info(f"Loaded {len(symbols)} markets")
            return symbols
        except Exception as e:
            log.error(f"Failed to get markets: {str(e)}")
            return None

    def get_trading_fees(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get trading fees for a symbol.

        Args:
            symbol: Trading pair symbol

        Returns:
            Fee information or None if failed
        """
        try:
            fees = self.exchange.fetch_trading_fee(symbol)
            log.info(f"Trading fees for {symbol}: {fees}")
            return fees
        except Exception as e:
            log.error(f"Failed to get trading fees for {symbol}: {str(e)}")
            return None

    def get_order_book(self, symbol: str, limit: int = 20) -> Optional[Dict[str, Any]]:
        """
        Get order book (bids and asks).

        Args:
            symbol: Trading pair symbol
            limit: Number of orders to fetch

        Returns:
            Order book data or None if failed
        """
        try:
            order_book = self.exchange.fetch_order_book(symbol, limit)
            log.debug(
                f"Order book for {symbol}: {len(order_book['bids'])} bids,"
                f" {len(order_book['asks'])} asks"
            )
            return order_book
        except Exception as e:
            log.error(f"Failed to get order book for {symbol}: {str(e)}")
            return None
