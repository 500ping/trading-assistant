from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    debug: bool = True

    app_host: str = "0.0.0.0"
    app_port: int = 8000

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = "ETaRuujVKHwbEAiJ"
    redis_ssl: bool = False

    # MySQL Database configuration
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_database: str = "trading_assistant"
    mysql_user: str = "trading_user"
    mysql_password: str = "trading_pass"

    # OKX API credentials
    okx_api_key: str = ""
    okx_api_secret: str = ""
    okx_passphrase: str = ""
    okx_testnet: bool = True  # Use testnet by default for safety

    # Trading configuration
    trading_symbol: str = "BTC-USDT"  # Default trading pair
    trading_timeframe: str = "5m"  # Default timeframe
    trading_min_confidence: float = 0.67  # Minimum confidence to act (2/3 votes)

    model_config = SettingsConfigDict(env_file=".env", extra="allow")

    @property
    def redis_url(self) -> str:
        if self.redis_ssl:
            return f"rediss://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}?ssl_cert_reqs=none"
        return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def mysql_url(self) -> str:
        """MySQL connection URL for SQLAlchemy"""
        return f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
