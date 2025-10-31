import contextvars
import logging
import sys
import uuid
from pathlib import Path
from typing import Any

from flask import Flask, g, has_request_context, request
from loguru import logger

# Context variable for storing request ID across async boundaries
request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default=""
)

# Flag to track if logging has been initialized
_logging_initialized = False


class InterceptHandler(logging.Handler):
    """
    Intercept standard logging messages toward Loguru sinks.
    This allows us to replace Flask and Gunicorn logging with Loguru.
    """

    def emit(self, record: logging.LogRecord) -> None:
        # Get corresponding Loguru level if it exists
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find caller from where originated the logged message
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def get_request_id() -> str:
    """
    Get or generate a unique request ID for tracing.
    Priority:
    1. Request header (X-Request-ID)
    2. Flask g object
    3. Context variable
    4. Generate new UUID
    """
    if has_request_context():
        # Try to get from request header first
        if request_id := request.headers.get("X-Request-ID"):
            return request_id
        # Try to get from Flask g
        if hasattr(g, "request_id"):
            return g.request_id

    # Try to get from context variable
    if ctx_request_id := request_id_ctx.get():
        return ctx_request_id

    # Generate new request ID
    new_request_id = str(uuid.uuid4())
    request_id_ctx.set(new_request_id)
    return new_request_id


def set_request_id(request_id: str) -> None:
    """Set the request ID in both context variable and Flask g"""
    request_id_ctx.set(request_id)
    if has_request_context():
        g.request_id = request_id


def log_formatter(record: dict[str, Any]) -> str:
    """
    Custom log formatter that includes request ID for microservices tracing.
    Format: [TIMESTAMP] [LEVEL] [REQUEST_ID] [MODULE:FUNCTION:LINE] - MESSAGE
    """
    request_id = get_request_id()

    # Base format with request ID
    format_string = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>req_id={extra[request_id]}</cyan> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )

    # Add exception info if present
    if record["exception"]:
        format_string += "\n{exception}"

    # Add extra fields if any (excluding request_id)
    if record.get("extra"):
        extra_fields = {k: v for k, v in record["extra"].items() if k != "request_id"}
        if extra_fields:
            format_string += " | <yellow>extra={extra}</yellow>"

    format_string += "\n"

    # Bind request_id to the record
    record["extra"]["request_id"] = request_id

    return format_string


def setup_logging(
    app: Flask | None = None,
    log_level: str = "INFO",
    log_file: str | None = "logs/app.log",
    json_logs: bool = False,
) -> None:
    """
    Setup Loguru logging for the application.
    Replaces all standard logging (Flask, Gunicorn, etc.) with Loguru.

    Args:
        app: Flask application instance
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file. If None, only stdout logging is enabled
        json_logs: If True, logs will be in JSON format (useful for log aggregation)
    """
    global _logging_initialized

    # Prevent duplicate initialization
    if _logging_initialized:
        return

    _logging_initialized = True

    # Remove default Loguru handler
    logger.remove()

    # Add stdout handler with custom format
    if json_logs:
        # JSON format for production/log aggregation
        logger.add(
            sys.stdout,
            level=log_level,
            serialize=True,
            enqueue=True,
            backtrace=True,
            diagnose=True,
        )
    else:
        # Human-readable format for development
        logger.add(
            sys.stdout,
            format=log_formatter,
            level=log_level,
            colorize=True,
            enqueue=True,
            backtrace=True,
            diagnose=True,
        )

    # Add file handler if log_file is specified
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        # Rotating file handler (10 MB per file, keep 10 files)
        logger.add(
            log_file,
            format=log_formatter,
            level=log_level,
            rotation="10 MB",
            retention="10 days",
            compression="zip",
            enqueue=True,
            backtrace=True,
            diagnose=True,
        )

    # Intercept standard logging
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    # Replace Flask logging
    if app:
        app.logger.handlers.clear()  # Clear existing handlers first
        app.logger.handlers = [InterceptHandler()]
        app.logger.setLevel(logging.INFO)
        app.logger.propagate = False  # Prevent propagation to root logger

    # Intercept other loggers (Gunicorn, Werkzeug, etc.)
    for logger_name in ["gunicorn", "gunicorn.error", "gunicorn.access", "werkzeug"]:
        logging_logger = logging.getLogger(logger_name)
        logging_logger.handlers.clear()  # Clear existing handlers first
        logging_logger.handlers = [InterceptHandler()]
        logging_logger.setLevel(logging.INFO)
        logging_logger.propagate = False  # Prevent propagation to root logger

    logger.info("Logging system initialized with Loguru")


def get_logger():
    """
    Get a logger instance with the current request ID bound.
    Use this in your application code instead of importing logger directly.
    """
    return logger.bind(request_id=get_request_id())
