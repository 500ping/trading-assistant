"""
Trading Bot: Ensemble Decision Making System
Combines LSTM models + technical indicators to make trading decisions
Uses majority voting for final action (BUY/SELL)
"""

import os
import pickle
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import tensorflow as tf

from src.common.configs.settings import get_settings
from src.common.handlers.log_handler import get_logger
from src.common.okx.okx_client import OKXClient

log = get_logger()
settings = get_settings()


class TradingBot:
    """
    Trading bot that combines multiple signals for decision making:
    1. Original LSTM model (sell-aggressive: high precision, low recall)
    2. Optimized LSTM model (buy-aggressive: high recall, lower precision)
    3. Technical indicator signals

    Final decision based on majority voting (2 out of 3)
    """

    def __init__(self, model_dir: str = "models", testnet: bool = True):
        """
        Initialize trading bot with models and exchange

        Args:
            model_dir: Directory containing trained models
            testnet: If True, use OKX testnet for safe testing
        """
        self.model_dir = model_dir
        self.testnet = testnet

        # Models
        self.sell_aggressive_lstm = None
        self.buy_aggressive_lstm = None

        # Shared components
        self.scaler = None
        self.sell_aggressive_config = None
        self.buy_aggressive_config = None

        # Thresholds
        self.sell_aggressive_threshold = 0.5
        self.buy_aggressive_threshold = 0.38

        # Exchange client
        self.okx_client = OKXClient(testnet=testnet)

        log.info(f"TradingBot initialized (testnet={testnet}, model_dir={model_dir})")

    def load_models(self) -> bool:
        """
        Load all models and configurations

        Returns:
            True if all models loaded successfully, False otherwise
        """
        log.info("=" * 60)
        log.info("Loading Trading Bot Models")
        log.info("=" * 60)

        try:
            # Load sell-aggressive model (original)
            log.info("[1/3] Loading Sell-Aggressive Model (Original)...")
            sell_lstm_path = os.path.join(self.model_dir, "lstm_model.keras")
            sell_config_path = os.path.join(self.model_dir, "ensemble_config.pkl")

            if os.path.exists(sell_lstm_path):
                self.sell_aggressive_lstm = tf.keras.models.load_model(sell_lstm_path)
                log.info("  ✓ LSTM loaded")
            else:
                log.error(f"  ✗ LSTM not found at {sell_lstm_path}")
                return False

            if os.path.exists(sell_config_path):
                with open(sell_config_path, "rb") as f:
                    self.sell_aggressive_config = pickle.load(f)
                log.info("  ✓ Config loaded")

            # Load buy-aggressive model (optimized)
            log.info("[2/3] Loading Buy-Aggressive Model (Optimized)...")
            buy_lstm_path = os.path.join(self.model_dir, "lstm_model_optimized.keras")
            buy_config_path = os.path.join(
                self.model_dir, "ensemble_config_optimized.pkl"
            )

            if os.path.exists(buy_lstm_path):
                self.buy_aggressive_lstm = tf.keras.models.load_model(buy_lstm_path)
                log.info("  ✓ LSTM loaded")
            else:
                log.error(f"  ✗ LSTM not found at {buy_lstm_path}")
                return False

            if os.path.exists(buy_config_path):
                with open(buy_config_path, "rb") as f:
                    self.buy_aggressive_config = pickle.load(f)
                if "optimal_threshold" in self.buy_aggressive_config:
                    self.buy_aggressive_threshold = self.buy_aggressive_config[
                        "optimal_threshold"
                    ]
                log.info(
                    "  ✓ Config loaded (threshold:"
                    f" {self.buy_aggressive_threshold:.2f})"
                )

            # Load scaler
            log.info("[3/3] Loading Scaler...")
            scaler_path = os.path.join(self.model_dir, "scaler.pkl")
            if os.path.exists(scaler_path):
                with open(scaler_path, "rb") as f:
                    self.scaler = pickle.load(f)
                log.info("  ✓ Scaler loaded")
            else:
                log.error(f"  ✗ Scaler not found at {scaler_path}")
                return False

            log.info("=" * 60)
            log.info("✓ All models loaded successfully!")
            log.info("=" * 60)
            return True

        except Exception as e:
            log.error(f"Error loading models: {e}", exc_info=True)
            return False

    def calculate_technical_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate technical indicators matching the scaler's expected features

        Args:
            df: DataFrame with OHLCV data

        Returns:
            DataFrame with added technical indicators
        """
        # RSI (Relative Strength Index)
        delta = df["close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df["rsi"] = 100 - (100 / (1 + rs))

        # Stochastic Oscillator
        low_14 = df["low"].rolling(window=14).min()
        high_14 = df["high"].rolling(window=14).max()
        df["stoch"] = 100 * (df["close"] - low_14) / (high_14 - low_14)
        df["stoch_signal"] = df["stoch"].rolling(window=3).mean()

        # MACD
        exp1 = df["close"].ewm(span=12, adjust=False).mean()
        exp2 = df["close"].ewm(span=26, adjust=False).mean()
        df["macd"] = exp1 - exp2
        df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
        df["macd_diff"] = df["macd"] - df["macd_signal"]

        # EMAs
        df["ema_9"] = df["close"].ewm(span=9, adjust=False).mean()
        df["ema_21"] = df["close"].ewm(span=21, adjust=False).mean()
        df["ema_50"] = df["close"].ewm(span=50, adjust=False).mean()

        # SMA
        df["sma_20"] = df["close"].rolling(window=20).mean()

        # Bollinger Bands
        df["bb_middle"] = df["close"].rolling(window=20).mean()
        bb_std = df["close"].rolling(window=20).std()
        df["bb_upper"] = df["bb_middle"] + (bb_std * 2)
        df["bb_lower"] = df["bb_middle"] - (bb_std * 2)
        df["bb_width"] = df["bb_upper"] - df["bb_lower"]
        df["bb_pband"] = (df["close"] - df["bb_lower"]) / (
            df["bb_upper"] - df["bb_lower"]
        )

        # ATR (Average True Range)
        high_low = df["high"] - df["low"]
        high_close = np.abs(df["high"] - df["close"].shift())
        low_close = np.abs(df["low"] - df["close"].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = np.max(ranges, axis=1)
        df["atr"] = true_range.rolling(14).mean()

        # Standard Deviation
        df["std_dev"] = df["close"].rolling(window=20).std()

        # OBV (On-Balance Volume)
        df["obv"] = (np.sign(df["close"].diff()) * df["volume"]).fillna(0).cumsum()

        # CMF (Chaikin Money Flow)
        mfm = ((df["close"] - df["low"]) - (df["high"] - df["close"])) / (
            df["high"] - df["low"]
        )
        mfm = mfm.fillna(0)
        mfv = mfm * df["volume"]
        df["cmf"] = mfv.rolling(window=20).sum() / df["volume"].rolling(window=20).sum()

        # VWAP (Volume Weighted Average Price)
        df["vwap"] = (
            df["volume"] * (df["high"] + df["low"] + df["close"]) / 3
        ).cumsum() / df["volume"].cumsum()

        # Rate of Change
        df["price_roc"] = df["close"].pct_change(periods=10)
        df["volume_roc"] = df["volume"].pct_change(periods=10)

        # Ratios
        df["high_low_ratio"] = df["high"] / df["low"]
        df["close_open_ratio"] = df["close"] / df["open"]

        return df

    def create_lagged_features(
        self, df: pd.DataFrame, columns: List[str], lags: List[int]
    ) -> pd.DataFrame:
        """
        Create lagged features for time series prediction

        Args:
            df: DataFrame with features
            columns: Column names to create lags for
            lags: List of lag periods

        Returns:
            DataFrame with added lagged features
        """
        for col in columns:
            if col in df.columns:
                for lag in lags:
                    df[f"{col}_lag_{lag}"] = df[col].shift(lag)
        return df

    def prepare_features(
        self, df: pd.DataFrame
    ) -> Tuple[Optional[np.ndarray], Optional[pd.DataFrame]]:
        """
        Prepare features from raw OHLCV data to match scaler expectations

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Tuple of (scaled feature array, processed DataFrame)
        """
        try:
            # Calculate technical indicators
            df = self.calculate_technical_indicators(df)

            # Create lagged features (matching scaler expectations)
            lag_columns = ["close", "volume", "rsi", "macd", "atr", "obv"]
            df = self.create_lagged_features(df, lag_columns, lags=[1, 2, 3, 5])

            # Drop NaN rows
            df = df.dropna()

            # Replace infinity values
            df = df.replace([np.inf, -np.inf], np.nan)
            df = df.dropna()

            if len(df) == 0:
                log.error("No valid data after preprocessing")
                return None, None

            # Expected feature columns in exact order (from scaler)
            expected_features = [
                "open",
                "high",
                "low",
                "close",
                "volume",
                "rsi",
                "stoch",
                "stoch_signal",
                "macd",
                "macd_signal",
                "macd_diff",
                "ema_9",
                "ema_21",
                "ema_50",
                "sma_20",
                "bb_upper",
                "bb_middle",
                "bb_lower",
                "bb_width",
                "bb_pband",
                "atr",
                "std_dev",
                "obv",
                "cmf",
                "vwap",
                "price_roc",
                "volume_roc",
                "high_low_ratio",
                "close_open_ratio",
                "close_lag_1",
                "close_lag_2",
                "close_lag_3",
                "close_lag_5",
                "volume_lag_1",
                "volume_lag_2",
                "volume_lag_3",
                "volume_lag_5",
                "rsi_lag_1",
                "rsi_lag_2",
                "rsi_lag_3",
                "rsi_lag_5",
                "macd_lag_1",
                "macd_lag_2",
                "macd_lag_3",
                "macd_lag_5",
                "atr_lag_1",
                "atr_lag_2",
                "atr_lag_3",
                "atr_lag_5",
                "obv_lag_1",
                "obv_lag_2",
                "obv_lag_3",
                "obv_lag_5",
            ]

            # Check if all expected features are present
            missing_features = [f for f in expected_features if f not in df.columns]
            if missing_features:
                log.error(f"Missing features: {missing_features}")
                return None, None

            # Select features in correct order
            feature_data = df[expected_features]

            # Clip outliers
            for col in expected_features:
                Q1 = feature_data[col].quantile(0.01)
                Q3 = feature_data[col].quantile(0.99)
                IQR = Q3 - Q1
                lower_bound = Q1 - 3 * IQR
                upper_bound = Q3 + 3 * IQR
                feature_data[col] = feature_data[col].clip(
                    lower=lower_bound, upper=upper_bound
                )

            # Scale features
            X = self.scaler.transform(feature_data)

            return X, df

        except Exception as e:
            log.error(f"Error preparing features: {e}", exc_info=True)
            return None, None

    def get_model_prediction(self, X: np.ndarray, model_type: str) -> Dict:
        """
        Get prediction from a specific model

        Args:
            X: Feature array (single sample)
            model_type: 'sell_aggressive' or 'buy_aggressive'

        Returns:
            Dictionary with prediction details
        """
        if model_type == "sell_aggressive":
            lstm_model = self.sell_aggressive_lstm
            self.sell_aggressive_config
            threshold = self.sell_aggressive_threshold
        else:  # buy_aggressive
            lstm_model = self.buy_aggressive_lstm
            self.buy_aggressive_config
            threshold = self.buy_aggressive_threshold

        # Get LSTM prediction
        X_lstm = X.reshape((X.shape[0], 1, X.shape[1]))
        lstm_prob = float(lstm_model.predict(X_lstm, verbose=0).flatten()[0])

        # Determine prediction
        prediction = "BUY" if lstm_prob >= threshold else "SELL"
        confidence = abs(lstm_prob - threshold) / threshold

        return {
            "model": model_type,
            "prediction": prediction,
            "probability": lstm_prob,
            "threshold": threshold,
            "confidence": confidence,
        }

    def get_indicator_signal(self, df: pd.DataFrame) -> Dict:
        """
        Generate trading signal based on technical indicators

        Args:
            df: DataFrame with calculated indicators

        Returns:
            Dictionary with indicator-based signal
        """
        latest = df.iloc[-1]

        buy_signals = 0
        sell_signals = 0
        total_signals = 0
        reasons = []

        # RSI (14)
        if "rsi" in df.columns and not pd.isna(latest["rsi"]):
            total_signals += 1
            if latest["rsi"] < 30:
                buy_signals += 1
                reasons.append(f"RSI oversold ({latest['rsi']:.1f} < 30)")
            elif latest["rsi"] > 70:
                sell_signals += 1
                reasons.append(f"RSI overbought ({latest['rsi']:.1f} > 70)")
            elif latest["rsi"] < 50:
                buy_signals += 0.5
                reasons.append(f"RSI bullish ({latest['rsi']:.1f} < 50)")
            else:
                sell_signals += 0.5
                reasons.append(f"RSI bearish ({latest['rsi']:.1f} > 50)")

        # MACD
        if "macd" in df.columns and "macd_signal" in df.columns:
            if not pd.isna(latest["macd"]) and not pd.isna(latest["macd_signal"]):
                total_signals += 1
                if latest["macd"] > latest["macd_signal"]:
                    buy_signals += 1
                    reasons.append("MACD bullish cross")
                else:
                    sell_signals += 1
                    reasons.append("MACD bearish cross")

        # Bollinger Bands (use correct column names)
        if "bb_upper" in df.columns and "bb_lower" in df.columns:
            if not pd.isna(latest["bb_upper"]) and not pd.isna(latest["bb_lower"]):
                total_signals += 1
                if latest["close"] < latest["bb_lower"]:
                    buy_signals += 1
                    reasons.append("Price below lower BB (oversold)")
                elif latest["close"] > latest["bb_upper"]:
                    sell_signals += 1
                    reasons.append("Price above upper BB (overbought)")

        # Stochastic
        if "stoch" in df.columns:
            if not pd.isna(latest["stoch"]):
                total_signals += 1
                if latest["stoch"] < 20:
                    buy_signals += 1
                    reasons.append(f"Stoch oversold ({latest['stoch']:.1f} < 20)")
                elif latest["stoch"] > 80:
                    sell_signals += 1
                    reasons.append(f"Stoch overbought ({latest['stoch']:.1f} > 80)")

        # Moving Average Cross (EMA21 vs EMA50)
        if "ema_21" in df.columns and "ema_50" in df.columns:
            if not pd.isna(latest["ema_21"]) and not pd.isna(latest["ema_50"]):
                total_signals += 1
                if latest["ema_21"] > latest["ema_50"]:
                    buy_signals += 1
                    reasons.append("EMA21 > EMA50 (bullish)")
                else:
                    sell_signals += 1
                    reasons.append("EMA21 < EMA50 (bearish)")

        # Volume trend
        if "volume" in df.columns and len(df) > 20:
            vol_avg = df["volume"].tail(20).mean()
            if latest["volume"] > vol_avg * 1.5:
                if latest["close"] > latest["open"]:
                    buy_signals += 0.5
                    reasons.append("High volume + green candle")
                else:
                    sell_signals += 0.5
                    reasons.append("High volume + red candle")

        # ATR for volatility warning
        if "atr" in df.columns and len(df) > 14:
            if not pd.isna(latest["atr"]):
                atr_avg = df["atr"].tail(14).mean()
                if latest["atr"] > atr_avg * 1.5:
                    reasons.append(f"⚠️ High volatility (ATR: {latest['atr']:.2f})")

        # Determine final signal (always BUY or SELL, no HOLD)
        if buy_signals > sell_signals:
            signal = "BUY"
            strength = buy_signals / max(total_signals, 1)
        elif sell_signals > buy_signals:
            signal = "SELL"
            strength = sell_signals / max(total_signals, 1)
        else:
            # On tie, use RSI as tiebreaker
            if "rsi" in df.columns and not pd.isna(latest["rsi"]):
                if latest["rsi"] < 50:
                    signal = "BUY"
                    reasons.append("Tiebreaker: RSI < 50")
                else:
                    signal = "SELL"
                    reasons.append("Tiebreaker: RSI >= 50")
            else:
                # Default to current trend (price momentum)
                if latest["close"] > latest["open"]:
                    signal = "BUY"
                    reasons.append("Tiebreaker: Green candle")
                else:
                    signal = "SELL"
                    reasons.append("Tiebreaker: Red candle")
            strength = 0.5

        return {
            "signal": signal,
            "strength": strength,
            "buy_score": buy_signals,
            "sell_score": sell_signals,
            "total_indicators": total_signals,
            "reasons": reasons,
        }

    def make_decision(
        self, symbol: str = "BTC-USDT", timeframe: str = "5m", lookback: int = 100
    ) -> Optional[Dict]:
        """
        Make trading decision using ensemble of models + indicators

        Args:
            symbol: Trading pair (OKX format: BTC-USDT)
            timeframe: Candle timeframe (1m, 5m, 15m, 1h, etc.)
            lookback: Number of candles to fetch for context

        Returns:
            Dictionary with final decision and details, or None on error
        """
        log.info("=" * 60)
        log.info(f"Making Trading Decision for {symbol} ({timeframe})")
        log.info("=" * 60)

        try:
            # Fetch recent data
            log.info("[1/4] Fetching market data...")
            history_df = self.okx_client.get_history_prices(
                symbol=symbol, timeframe=timeframe, limit=lookback
            )

            if history_df is None or len(history_df) == 0:
                log.error("Failed to fetch market data")
                return None

            current_price = float(history_df["close"].iloc[-1])
            current_time = history_df.index[-1]

            log.info(f"  Current Price: ${current_price:,.2f}")
            log.info(f"  Timestamp: {current_time}")

            # Prepare features
            log.info("[2/4] Preparing features...")
            X, df_processed = self.prepare_features(history_df.copy())

            if X is None or df_processed is None:
                log.error("Failed to prepare features")
                return None

            X_latest = X[-1:].reshape(1, -1)

            # Get model predictions
            log.info("[3/4] Getting model predictions...")

            sell_aggressive = self.get_model_prediction(X_latest, "sell_aggressive")
            log.info(
                f"  Sell-Aggressive: {sell_aggressive['prediction']} "
                f"(prob: {sell_aggressive['probability']:.3f}, "
                f"conf: {sell_aggressive['confidence']:.2%})"
            )

            buy_aggressive = self.get_model_prediction(X_latest, "buy_aggressive")
            log.info(
                f"  Buy-Aggressive:  {buy_aggressive['prediction']} "
                f"(prob: {buy_aggressive['probability']:.3f}, "
                f"conf: {buy_aggressive['confidence']:.2%})"
            )

            # Get indicator signal
            log.info("[4/4] Analyzing technical indicators...")
            indicator_signal = self.get_indicator_signal(df_processed)
            log.info(
                f"  Indicator Signal: {indicator_signal['signal']} "
                f"(strength: {indicator_signal['strength']:.2%})"
            )
            log.info(
                f"  Buy Score: {indicator_signal['buy_score']:.1f}, "
                f"Sell Score: {indicator_signal['sell_score']:.1f}"
            )

            # Majority voting (always results in BUY or SELL)
            log.info("=" * 60)
            log.info("ENSEMBLE DECISION (Majority Voting)")
            log.info("=" * 60)

            votes = {"BUY": 0, "SELL": 0}

            # Count votes
            votes[sell_aggressive["prediction"]] += 1
            votes[buy_aggressive["prediction"]] += 1
            votes[indicator_signal["signal"]] += 1

            log.info("Votes:")
            log.info(f"  Sell-Aggressive Model: {sell_aggressive['prediction']}")
            log.info(f"  Buy-Aggressive Model:  {buy_aggressive['prediction']}")
            log.info(f"  Technical Indicators:  {indicator_signal['signal']}")
            log.info(f"\nTally: BUY={votes['BUY']}, SELL={votes['SELL']}")

            # Final decision (2 out of 3, or use confidence on tie)
            if votes["BUY"] > votes["SELL"]:
                final_action = "BUY"
            elif votes["SELL"] > votes["BUY"]:
                final_action = "SELL"
            else:
                # On tie (impossible with 3 votes, but kept for safety)
                if buy_aggressive["confidence"] > sell_aggressive["confidence"]:
                    final_action = "BUY"
                    log.info("\nTiebreaker: Buy-Aggressive model has higher confidence")
                else:
                    final_action = "SELL"
                    log.info(
                        "\nTiebreaker: Sell-Aggressive model has higher confidence"
                    )

            # Calculate confidence
            max_votes = max(votes.values())
            confidence = max_votes / 3.0

            log.info("=" * 60)
            log.info(f"FINAL DECISION: {final_action} (Confidence: {confidence:.1%})")
            log.info("=" * 60)

            # Log key reasons
            log.info("Key Reasons:")
            for reason in indicator_signal["reasons"][:5]:
                log.info(f"  • {reason}")

            # Build result
            result = {
                "timestamp": current_time,
                "symbol": symbol,
                "timeframe": timeframe,
                "current_price": current_price,
                "final_action": final_action,
                "confidence": confidence,
                "votes": votes,
                "models": {
                    "sell_aggressive": sell_aggressive,
                    "buy_aggressive": buy_aggressive,
                },
                "indicators": indicator_signal,
            }

            return result

        except Exception as e:
            log.error(f"Error making decision: {e}", exc_info=True)
            return None

    def get_prediction_summary(self, symbol: str = "BTC-USDT") -> Optional[Dict]:
        """
        Get a quick prediction summary for the given symbol

        Args:
            symbol: Trading pair

        Returns:
            Simplified prediction result
        """
        result = self.make_decision(symbol)

        if result is None:
            return None

        return {
            "symbol": result["symbol"],
            "action": result["final_action"],
            "confidence": result["confidence"],
            "price": result["current_price"],
            "timestamp": result["timestamp"],
            "votes": result["votes"],
        }
