"""
Retry decorator with exponential backoff for transient failures.

Provides automatic retry logic for functions that may fail temporarily,
such as API calls or network operations.

Usage:
    from utils.retry_decorator import retry_with_backoff
    
    @retry_with_backoff(max_attempts=3, base_delay=1.0)
    def fetch_market_data(symbol):
        return api.get_market_data(symbol)
"""

import time
import random
import logging
from typing import Callable, Type, Tuple, Optional, Any
from functools import wraps

logger = logging.getLogger(__name__)


def retry_with_backoff(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_retry: Optional[Callable] = None
) -> Callable:
    """
    Decorator that retries a function with exponential backoff.
    
    Args:
        max_attempts: Maximum number of retry attempts (including first try)
        base_delay: Initial delay between retries in seconds
        max_delay: Maximum delay between retries in seconds
        exponential_base: Base for exponential backoff calculation
        jitter: Add random jitter to prevent thundering herd
        exceptions: Tuple of exception types to catch and retry
        on_retry: Optional callback function called on each retry
        
    Returns:
        Decorated function with retry logic
        
    Example:
        @retry_with_backoff(max_attempts=5, base_delay=2.0)
        def api_call():
            return requests.get('https://api.example.com/data')
            
        # With custom exception handling
        @retry_with_backoff(
            max_attempts=3,
            exceptions=(requests.RequestException, TimeoutError)
        )
        def fetch_data():
            return api.get_data()
    """
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(1, max_attempts + 1):
                try:
                    result = func(*args, **kwargs)
                    
                    # Log success if this was a retry
                    if attempt > 1:
                        logger.info(
                            f"Function '{func.__name__}' succeeded on attempt {attempt}"
                        )
                    
                    return result
                    
                except exceptions as e:
                    last_exception = e
                    
                    # Don't retry if this was the last attempt
                    if attempt == max_attempts:
                        logger.error(
                            f"Function '{func.__name__}' failed after {max_attempts} attempts",
                            exc_info=True
                        )
                        break
                    
                    # Calculate delay with exponential backoff
                    delay = min(
                        base_delay * (exponential_base ** (attempt - 1)),
                        max_delay
                    )
                    
                    # Add jitter to prevent thundering herd
                    if jitter:
                        delay = delay * (0.5 + random.random())
                    
                    logger.warning(
                        f"Function '{func.__name__}' failed on attempt {attempt}/{max_attempts}. "
                        f"Retrying in {delay:.2f}s. Error: {str(e)}"
                    )
                    
                    # Call retry callback if provided
                    if on_retry:
                        try:
                            on_retry(attempt, delay, e)
                        except Exception as callback_error:
                            logger.error(
                                f"Error in retry callback: {callback_error}",
                                exc_info=True
                            )
                    
                    # Wait before retrying
                    time.sleep(delay)
            
            # All retries exhausted, raise the last exception
            raise last_exception
        
        return wrapper
    
    return decorator


def retry_on_condition(
    condition: Callable[[Any], bool],
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0
) -> Callable:
    """
    Retry a function based on a condition applied to its return value.
    
    Useful when a function doesn't raise an exception but returns
    an invalid or unexpected value.
    
    Args:
        condition: Function that takes the result and returns True if retry needed
        max_attempts: Maximum number of retry attempts
        base_delay: Initial delay between retries in seconds
        max_delay: Maximum delay between retries in seconds
        
    Returns:
        Decorated function with conditional retry logic
        
    Example:
        @retry_on_condition(
            condition=lambda result: result is None,
            max_attempts=3
        )
        def get_data():
            return api.fetch()  # May return None on failure
    """
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            for attempt in range(1, max_attempts + 1):
                result = func(*args, **kwargs)
                
                # Check if result satisfies condition (no retry needed)
                if not condition(result):
                    if attempt > 1:
                        logger.info(
                            f"Function '{func.__name__}' succeeded on attempt {attempt}"
                        )
                    return result
                
                # Don't retry if this was the last attempt
                if attempt == max_attempts:
                    logger.warning(
                        f"Function '{func.__name__}' returned unsatisfactory result "
                        f"after {max_attempts} attempts"
                    )
                    return result
                
                # Calculate delay
                delay = min(
                    base_delay * (2 ** (attempt - 1)),
                    max_delay
                )
                
                logger.warning(
                    f"Function '{func.__name__}' returned unsatisfactory result "
                    f"on attempt {attempt}/{max_attempts}. Retrying in {delay:.2f}s"
                )
                
                time.sleep(delay)
            
            return result
        
        return wrapper
    
    return decorator


class RetryContext:
    """
    Context manager for retry logic with custom handling.
    
    Useful when you need more control over the retry logic
    or want to retry a block of code rather than a function.
    
    Example:
        retry_ctx = RetryContext(max_attempts=3, base_delay=1.0)
        
        for attempt in retry_ctx:
            try:
                # Your code here
                result = api.call()
                break  # Success, exit retry loop
            except Exception as e:
                if not retry_ctx.should_retry(e):
                    raise
                # Will automatically retry
    """
    
    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exceptions: Tuple[Type[Exception], ...] = (Exception,)
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exceptions = exceptions
        self.current_attempt = 0
        
    def __iter__(self):
        """Initialize iteration."""
        self.current_attempt = 0
        return self
    
    def __next__(self) -> int:
        """Get next attempt number."""
        self.current_attempt += 1
        
        if self.current_attempt > self.max_attempts:
            raise StopIteration
        
        # Sleep before retry (except for first attempt)
        if self.current_attempt > 1:
            delay = min(
                self.base_delay * (2 ** (self.current_attempt - 2)),
                self.max_delay
            )
            logger.info(f"Retrying in {delay:.2f}s (attempt {self.current_attempt}/{self.max_attempts})")
            time.sleep(delay)
        
        return self.current_attempt
    
    def should_retry(self, exception: Exception) -> bool:
        """
        Check if the exception should trigger a retry.
        
        Args:
            exception: The exception that occurred
            
        Returns:
            True if should retry, False otherwise
        """
        if self.current_attempt >= self.max_attempts:
            logger.error(f"Max attempts ({self.max_attempts}) reached")
            return False
        
        if isinstance(exception, self.exceptions):
            logger.warning(
                f"Retryable exception on attempt {self.current_attempt}: {exception}"
            )
            return True
        
        return False
