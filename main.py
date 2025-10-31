from flasgger import Swagger
from flask import Flask, jsonify, request

from src.common.configs.settings import get_settings
from src.common.handlers.log_handler import get_logger, setup_logging
from src.common.middlewares.log_middleware import setup_request_logging
from src.services.trading_service import TradingService

settings = get_settings()

# Global trading service instance
trading_service = None


def create_app() -> Flask:
    """Create and configure Flask application"""
    app = Flask(__name__)

    # Setup Loguru logging (replaces Flask and Gunicorn logging)
    setup_logging(
        app=app,
        log_level="DEBUG" if settings.debug else "INFO",
        log_file=None,
        json_logs=False,  # Set to True for production JSON logging
    )

    # Setup request/response logging with request ID tracking
    setup_request_logging(app)

    return app


app = create_app()
log = get_logger()

# Swagger configuration
swagger_config = {
    "headers": [],
    "specs": [
        {
            "endpoint": "apispec",
            "route": "/apispec.json",
            "rule_filter": lambda rule: True,
            "model_filter": lambda tag: True,
        }
    ],
    "static_url_path": "/flasgger_static",
    "swagger_ui": True,
    "specs_route": "/docs",
}

swagger_template = {
    "swagger": "2.0",
    "info": {
        "title": "Trading Assistant API",
        "description": "RESTful API for managing trades and trading operations",
        "version": "1.0.0",
        "contact": {
            "name": "Trading Assistant Team",
        },
    },
    "basePath": "/",
    "schemes": ["http", "https"],
}

swagger = Swagger(app, config=swagger_config, template=swagger_template)


@app.route("/", methods=["GET"])
def home():
    """
    Get API Information
    ---
    tags:
      - General
    responses:
      200:
        description: API information and available endpoints
        schema:
          type: object
          properties:
            message:
              type: string
              example: "Welcome to Trading Assistant API"
            version:
              type: string
              example: "1.0.0"
            endpoints:
              type: object
    """
    log.info("Home endpoint accessed")
    return jsonify(
        {
            "message": "Welcome to Trading Assistant API",
            "version": "1.0.0",
        }
    )


@app.route("/health", methods=["GET"])
def health():
    """
    Health Check
    ---
    tags:
      - General
    responses:
      200:
        description: Service health status
        schema:
          type: object
          properties:
            status:
              type: string
              example: "healthy"
    """
    log.debug("Health check endpoint accessed")
    return jsonify({"status": "healthy"}), 200


@app.route("/test-trade", methods=["POST"])
def test_trade():
    """
    Test Trading Execution (OKX Testnet)
    ---
    tags:
      - Trading
    parameters:
      - name: body
        in: body
        required: false
        schema:
          type: object
          properties:
            symbol:
              type: string
              example: "BTC-USDT"
              description: Trading pair (default BTC-USDT)
            timeframe:
              type: string
              example: "5m"
              description: Timeframe (default 5m)
    responses:
      200:
        description: Trade execution result
        schema:
          type: object
          properties:
            status:
              type: string
              example: "success"
            decision:
              type: object
            action_taken:
              type: string
            trade_result:
              type: object
      500:
        description: Error occurred
        schema:
          type: object
          properties:
            status:
              type: string
              example: "error"
            error:
              type: string
    """
    global trading_service

    log.info("Test trade endpoint accessed")

    try:
        # Parse request body
        data = request.get_json() or {}
        symbol = data.get("symbol") or getattr(settings, "trading_symbol", "BTC-USDT")
        timeframe = data.get("timeframe") or getattr(
            settings, "trading_timeframe", "5m"
        )

        log.info(f"Testing trade execution: {symbol} ({timeframe})")

        # Initialize trading service if needed
        if trading_service is None:
            log.info("Initializing TradingService for test endpoint...")
            trading_service = TradingService(testnet=True)

        # Execute trading decision
        result = trading_service.execute_trading_decision(
            symbol=symbol, timeframe=timeframe
        )

        return jsonify(result), 200

    except Exception as e:
        log.error(f"Error in test-trade endpoint: {e}", exc_info=True)
        return jsonify({"status": "error", "error": str(e)}), 500


if __name__ == "__main__":
    log.info(
        f"Starting Trading Assistant API on {settings.app_host}:{settings.app_port}"
    )
    log.info(f"Debug mode: {settings.debug}")
    log.info(
        "Swagger docs available at:"
        f" http://{settings.app_host}:{settings.app_port}/docs"
    )
    app.run(debug=settings.debug, host=settings.app_host, port=settings.app_port)
