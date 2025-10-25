"""
Error Handling & Resilience Module

Provides retry logic, exponential backoff, and error recovery patterns
for all core modules.

Classes:
- RetryConfig: Configuration for retry behavior
- ErrorRecovery: Resilience patterns and utilities
"""

import time
from enum import Enum
from typing import Callable, Optional, Any, TypeVar

import structlog

logger = structlog.get_logger()

T = TypeVar("T")


class ErrorType(str, Enum):
    """Error classification for handling strategy."""

    NETWORK = "network"  # Connection, timeout errors
    RESOURCE = "resource"  # Out of memory, disk space
    VALIDATION = "validation"  # Invalid input, data
    AUTHENTICATION = "authentication"  # Auth, permission errors
    UNKNOWN = "unknown"  # Unclassified errors


class RetryConfig:
    """
    Configuration for retry behavior with exponential backoff.

    Attributes:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds (e.g., 1.0)
        max_delay: Maximum backoff delay in seconds (e.g., 16.0)
        exponential_base: Backoff multiplier (e.g., 2)
        jitter: Add random jitter to backoff (0-1)
    """

    def __init__(
        self,
        max_retries: int = 5,
        base_delay: float = 1.0,
        max_delay: float = 16.0,
        exponential_base: float = 2.0,
        jitter: float = 0.0,
    ):
        """Initialize retry configuration."""
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter

    def calculate_backoff(self, attempt: int) -> float:
        """
        Calculate backoff delay for given attempt number.

        Uses exponential backoff: delay = min(base * (exp_base ^ attempt), max_delay)

        Args:
            attempt: Attempt number (0-indexed)

        Returns:
            float: Delay in seconds
        """
        delay = min(self.base_delay * (self.exponential_base**attempt), self.max_delay)

        # Add jitter if configured
        if self.jitter > 0:
            import random

            jitter_amount = delay * self.jitter * random.random()
            delay += jitter_amount

        return delay

    def __repr__(self) -> str:
        return f"<RetryConfig(max_retries={self.max_retries}, base_delay={self.base_delay}, max_delay={self.max_delay})>"


class ErrorRecovery:
    """
    Error recovery utilities and resilience patterns.

    Provides:
    - Exponential backoff retry logic
    - Error classification
    - Graceful degradation
    - Error context preservation
    """

    # Default retry configurations for different error types
    DEFAULT_CONFIGS = {
        ErrorType.NETWORK: RetryConfig(max_retries=5, base_delay=1.0, max_delay=16.0),
        ErrorType.RESOURCE: RetryConfig(max_retries=3, base_delay=2.0, max_delay=10.0),
        ErrorType.VALIDATION: RetryConfig(max_retries=0),  # Don't retry validation errors
        ErrorType.AUTHENTICATION: RetryConfig(max_retries=1, base_delay=5.0),
        ErrorType.UNKNOWN: RetryConfig(max_retries=3, base_delay=1.0),
    }

    @staticmethod
    def classify_error(error: Exception) -> ErrorType:
        """
        Classify exception to determine retry strategy.

        Args:
            error: Exception instance

        Returns:
            ErrorType: Classified error type
        """
        error_str = str(error).lower()
        error_type = type(error).__name__.lower()

        # Network-related errors
        if any(
            x in error_str or x in error_type
            for x in [
                "connection",
                "timeout",
                "refused",
                "unreachable",
                "dns",
                "connectionerror",
                "timeouterror",
                "urlopen",
            ]
        ):
            return ErrorType.NETWORK

        # Resource-related errors
        if any(
            x in error_str or x in error_type
            for x in ["memory", "disk", "quota", "limit", "memoryerror", "spaceerror"]
        ):
            return ErrorType.RESOURCE

        # Validation errors
        if any(
            x in error_str or x in error_type
            for x in ["validation", "invalid", "value", "type", "valueerror", "typeerror"]
        ):
            return ErrorType.VALIDATION

        # Authentication errors
        if any(
            x in error_str or x in error_type
            for x in ["auth", "permission", "denied", "credential", "unauthorized", "forbidden"]
        ):
            return ErrorType.AUTHENTICATION

        return ErrorType.UNKNOWN

    @staticmethod
    def retry_with_backoff(
        func: Callable[..., T],
        *args,
        max_retries: int = 5,
        base_delay: float = 1.0,
        max_delay: float = 16.0,
        context: Optional[dict] = None,
        **kwargs,
    ) -> Optional[T]:
        """
        Execute function with exponential backoff retry logic.

        Args:
            func: Function to execute
            *args: Function positional arguments
            max_retries: Maximum retry attempts
            base_delay: Initial backoff delay in seconds
            max_delay: Maximum backoff delay in seconds
            context: Additional context for logging (dict)
            **kwargs: Function keyword arguments

        Returns:
            Function return value, or None if all retries exhausted
        """
        context = context or {}
        config = RetryConfig(max_retries=max_retries, base_delay=base_delay, max_delay=max_delay)

        last_error = None

        for attempt in range(max_retries):
            try:
                result = func(*args, **kwargs)

                if attempt > 0:
                    logger.info("operation_succeeded_after_retry", attempt=attempt, **context)

                return result

            except Exception as e:
                last_error = e
                error_type = ErrorRecovery.classify_error(e)

                if attempt < max_retries - 1:
                    backoff = config.calculate_backoff(attempt)
                    logger.warning(
                        "operation_failed_retrying",
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        error_type=error_type.value,
                        error=str(e)[:100],
                        backoff_seconds=backoff,
                        **context,
                    )
                    time.sleep(backoff)
                else:
                    logger.error(
                        "operation_failed_exhausted_retries",
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        error_type=error_type.value,
                        error=str(e),
                        **context,
                    )

        return None

    @staticmethod
    def exponential_backoff(attempt: int, base: float = 1.0, max_delay: float = 16.0) -> float:
        """
        Calculate exponential backoff delay.

        Args:
            attempt: Attempt number (0-indexed)
            base: Base delay in seconds
            max_delay: Maximum delay in seconds

        Returns:
            float: Delay in seconds
        """
        delay = min(base * (2**attempt), max_delay)
        return delay

    @staticmethod
    def graceful_degradation(primary_func: Callable, fallback_func: Callable, *args, **kwargs):
        """
        Try primary function, fall back to fallback on error.

        Args:
            primary_func: Primary function to try
            fallback_func: Fallback function if primary fails
            *args: Function arguments
            **kwargs: Function keyword arguments

        Returns:
            Result from primary_func or fallback_func
        """
        try:
            return primary_func(*args, **kwargs)
        except Exception as e:
            logger.warning(
                "primary_function_failed_using_fallback",
                primary=primary_func.__name__,
                fallback=fallback_func.__name__,
                error=str(e)[:100],
            )
            try:
                return fallback_func(*args, **kwargs)
            except Exception as fallback_error:
                logger.error(
                    "fallback_also_failed",
                    primary=primary_func.__name__,
                    fallback=fallback_func.__name__,
                    primary_error=str(e),
                    fallback_error=str(fallback_error),
                )
                return None


# Configure structured logging for error recovery
def configure_logging(log_level: str = "INFO", log_file: Optional[str] = None) -> None:
    """
    Configure structlog for JSON output.

    Args:
        log_level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional file path for log output
    """
    import sys

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer(),
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Set up console output
    import logging

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, log_level.upper(), logging.INFO),
    )

    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(logging.Formatter("%(message)s"))
        logging.getLogger().addHandler(file_handler)

    logger.info("logging_configured", log_level=log_level, log_file=log_file)


__all__ = [
    "ErrorType",
    "RetryConfig",
    "ErrorRecovery",
    "configure_logging",
]
