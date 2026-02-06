"""
Centralized error handling for the Upstox Trading Bot.

Provides custom exception classes and circuit breaker pattern
for resilient API interactions.

Usage:
    from utils.error_handler import APIError, CircuitBreaker
    
    circuit_breaker = CircuitBreaker(failure_threshold=5, timeout=60)
    
    @circuit_breaker
    def call_api():
        # API call here
        pass
"""

import time
import logging
from typing import Callable, Optional, Any
from functools import wraps
from enum import Enum

logger = logging.getLogger(__name__)


class TradingBotError(Exception):
    """Base exception class for all trading bot errors."""
    
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}
        
    def __str__(self):
        if self.details:
            return f"{self.message} | Details: {self.details}"
        return self.message


class APIError(TradingBotError):
    """Exception raised for Upstox API errors."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, 
                 endpoint: Optional[str] = None, details: Optional[dict] = None):
        details = details or {}
        if status_code:
            details['status_code'] = status_code
        if endpoint:
            details['endpoint'] = endpoint
        super().__init__(message, details)
        self.status_code = status_code
        self.endpoint = endpoint


class DatabaseError(TradingBotError):
    """Exception raised for database operation errors."""
    
    def __init__(self, message: str, operation: Optional[str] = None, 
                 details: Optional[dict] = None):
        details = details or {}
        if operation:
            details['operation'] = operation
        super().__init__(message, details)
        self.operation = operation


class TradingError(TradingBotError):
    """Exception raised for trading logic errors."""
    
    def __init__(self, message: str, symbol: Optional[str] = None,
                 action: Optional[str] = None, details: Optional[dict] = None):
        details = details or {}
        if symbol:
            details['symbol'] = symbol
        if action:
            details['action'] = action
        super().__init__(message, details)
        self.symbol = symbol
        self.action = action


class ConfigurationError(TradingBotError):
    """Exception raised for configuration errors."""
    
    def __init__(self, message: str, config_key: Optional[str] = None,
                 details: Optional[dict] = None):
        details = details or {}
        if config_key:
            details['config_key'] = config_key
        super().__init__(message, details)
        self.config_key = config_key


class CircuitState(Enum):
    """States for the circuit breaker."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject calls
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitBreaker:
    """
    Circuit breaker pattern implementation for API calls.
    
    Prevents cascading failures by stopping calls to a failing service
    and allowing it time to recover.
    
    States:
        - CLOSED: Normal operation, all calls go through
        - OPEN: Service is failing, reject all calls
        - HALF_OPEN: Testing if service recovered, allow one call
        
    Args:
        failure_threshold: Number of failures before opening circuit
        timeout: Seconds to wait before attempting recovery (half-open)
        expected_exception: Exception type to catch (default: Exception)
        
    Example:
        breaker = CircuitBreaker(failure_threshold=5, timeout=60)
        
        @breaker
        def api_call():
            return upstox_api.get_data()
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        timeout: int = 60,
        expected_exception: type = Exception,
        name: str = "default"
    ):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.expected_exception = expected_exception
        self.name = name
        
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.state = CircuitState.CLOSED
        
    def __call__(self, func: Callable) -> Callable:
        """Decorator to wrap function with circuit breaker."""
        
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            return self.call(func, *args, **kwargs)
        
        return wrapper
    
    def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Execute the function with circuit breaker protection.
        
        Raises:
            APIError: When circuit is open
            Exception: Original exception if circuit is closed/half-open
        """
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                logger.info(f"Circuit breaker '{self.name}' entering HALF_OPEN state")
            else:
                raise APIError(
                    f"Circuit breaker '{self.name}' is OPEN",
                    details={
                        'failure_count': self.failure_count,
                        'last_failure': self.last_failure_time
                    }
                )
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
            
        except self.expected_exception as e:
            self._on_failure()
            raise
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt recovery."""
        if self.last_failure_time is None:
            return True
        return time.time() - self.last_failure_time >= self.timeout
    
    def _on_success(self) -> None:
        """Handle successful call."""
        if self.state == CircuitState.HALF_OPEN:
            logger.info(f"Circuit breaker '{self.name}' recovered, closing circuit")
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.last_failure_time = None
    
    def _on_failure(self) -> None:
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            if self.state != CircuitState.OPEN:
                logger.error(
                    f"Circuit breaker '{self.name}' opened after {self.failure_count} failures"
                )
                self.state = CircuitState.OPEN
    
    def reset(self) -> None:
        """Manually reset the circuit breaker."""
        logger.info(f"Circuit breaker '{self.name}' manually reset")
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
    
    def get_state(self) -> dict:
        """Get current state of the circuit breaker."""
        return {
            'name': self.name,
            'state': self.state.value,
            'failure_count': self.failure_count,
            'last_failure_time': self.last_failure_time,
            'threshold': self.failure_threshold,
            'timeout': self.timeout
        }


def handle_error(error: Exception, context: Optional[dict] = None) -> None:
    """
    Centralized error handling and logging.
    
    Args:
        error: The exception that occurred
        context: Additional context information
        
    Example:
        try:
            # some operation
        except Exception as e:
            handle_error(e, {'symbol': 'NIFTY', 'action': 'BUY'})
    """
    context = context or {}
    
    if isinstance(error, APIError):
        logger.error(
            f"API Error: {error.message}",
            extra=context,
            exc_info=True
        )
    elif isinstance(error, DatabaseError):
        logger.error(
            f"Database Error: {error.message}",
            extra=context,
            exc_info=True
        )
    elif isinstance(error, TradingError):
        logger.error(
            f"Trading Error: {error.message}",
            extra=context,
            exc_info=True
        )
    elif isinstance(error, ConfigurationError):
        logger.critical(
            f"Configuration Error: {error.message}",
            extra=context,
            exc_info=True
        )
    else:
        logger.error(
            f"Unexpected Error: {str(error)}",
            extra=context,
            exc_info=True
        )
