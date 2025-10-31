import uuid

from flask import Flask, request
from loguru import logger

from src.common.handlers.log_handler import get_request_id, set_request_id


def setup_request_logging(app: Flask) -> None:
    """
    Setup Flask request/response logging with request ID tracking.

    Args:
        app: Flask application instance
    """

    @app.before_request
    def before_request_logging():
        """Generate or extract request ID and log incoming request"""
        # Get or generate request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        set_request_id(request_id)

        # Log incoming request
        logger.bind(request_id=request_id).info(
            f"Incoming request: {request.method} {request.path}",
            extra={
                "method": request.method,
                "path": request.path,
                "remote_addr": request.remote_addr,
                "user_agent": request.headers.get("User-Agent"),
            },
        )

    @app.after_request
    def after_request_logging(response):
        """Log outgoing response"""
        request_id = get_request_id()

        logger.bind(request_id=request_id).info(
            f"Response: {request.method} {request.path} - {response.status_code}",
            extra={
                "method": request.method,
                "path": request.path,
                "status_code": response.status_code,
                "content_length": response.content_length,
            },
        )

        # Add request ID to response headers for client tracking
        response.headers["X-Request-ID"] = request_id
        return response

    @app.errorhandler(Exception)
    def handle_exception(error):
        """Log uncaught exceptions"""
        request_id = get_request_id()

        logger.bind(request_id=request_id).exception(
            f"Uncaught exception: {str(error)}",
            extra={
                "error_type": type(error).__name__,
                "method": request.method,
                "path": request.path,
            },
        )
        raise error
