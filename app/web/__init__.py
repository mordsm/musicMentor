"""Local loopback web interface and API for Music Mentor V1.3."""

from app.web.server import (
    ALLOWED_LOOPBACK_HOSTS,
    DEFAULT_HOST,
    DEFAULT_PORT,
    create_mentor_web_handler,
    run_mentor_web_server,
    validate_loopback_host,
)

__all__ = [
    "ALLOWED_LOOPBACK_HOSTS",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "create_mentor_web_handler",
    "run_mentor_web_server",
    "validate_loopback_host",
]
