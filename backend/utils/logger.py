"""
Structured logging system for the Upstox Trading Bot.

Provides multiple output formats:
- Console: Color-coded, human-readable logs
- File: Rotating file logs with daily rotation
- JSON: Structured logs for production monitoring

Usage:
    from utils.logger import get_logger
    
    logger = get_logger(__name__)
    logger.info("Trade executed", extra={"symbol": "NIFTY", "price": 21500})
"""

import logging
import logging.handlers
import sys
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any
import colorlog


class JSONFormatter(logging.Formatter):
    """Format log records as JSON for structured logging."""
    
    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as a JSON string."""
        log_data = {
            'timestamp': datetime.fromtimestamp(record.created).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # Add extra fields if present
        if hasattr(record, 'symbol'):
            log_data['symbol'] = record.symbol
        if hasattr(record, 'action'):
            log_data['action'] = record.action
        if hasattr(record, 'price'):
            log_data['price'] = record.price
        if hasattr(record, 'pnl'):
            log_data['pnl'] = record.pnl
            
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
            
        return json.dumps(log_data)


class TradingLoggerAdapter(logging.LoggerAdapter):
    """Logger adapter that adds trading context to log records."""
    
    def process(self, msg: str, kwargs: Dict[str, Any]) -> tuple:
        """Add context information to the log record."""
        extra = kwargs.get('extra', {})
        
        # Merge adapter context with log-specific extra data
        if self.extra:
            extra.update(self.extra)
            
        kwargs['extra'] = extra
        return msg, kwargs


def setup_logging(
    log_dir: str = "logs",
    log_level: str = "INFO",
    enable_console: bool = True,
    enable_file: bool = True,
    enable_json: bool = False,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5
) -> None:
    """
    Set up the logging configuration for the application.
    
    Args:
        log_dir: Directory to store log files
        log_level: Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        enable_console: Enable colored console output
        enable_file: Enable file logging with rotation
        enable_json: Enable JSON structured logging
        max_bytes: Maximum size of log file before rotation
        backup_count: Number of backup log files to keep
    """
    # Create log directory if it doesn't exist
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    
    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # Remove existing handlers
    root_logger.handlers.clear()
    
    # Console handler with color coding
    if enable_console:
        console_handler = colorlog.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)
        
        console_format = colorlog.ColoredFormatter(
            '%(log_color)s%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
            log_colors={
                'DEBUG': 'cyan',
                'INFO': 'green',
                'WARNING': 'yellow',
                'ERROR': 'red',
                'CRITICAL': 'red,bg_white',
            }
        )
        console_handler.setFormatter(console_format)
        root_logger.addHandler(console_handler)
    
    # File handler with rotation
    if enable_file:
        file_handler = logging.handlers.RotatingFileHandler(
            log_path / 'trading_bot.log',
            maxBytes=max_bytes,
            backupCount=backup_count
        )
        file_handler.setLevel(logging.DEBUG)
        
        file_format = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        root_logger.addHandler(file_handler)
    
    # JSON handler for structured logging
    if enable_json:
        json_handler = logging.handlers.RotatingFileHandler(
            log_path / 'trading_bot.json',
            maxBytes=max_bytes,
            backupCount=backup_count
        )
        json_handler.setLevel(logging.INFO)
        json_handler.setFormatter(JSONFormatter())
        root_logger.addHandler(json_handler)
    
    # Trade-specific log file
    trade_handler = logging.handlers.RotatingFileHandler(
        log_path / 'trades.log',
        maxBytes=max_bytes,
        backupCount=backup_count
    )
    trade_handler.setLevel(logging.INFO)
    trade_handler.addFilter(lambda record: hasattr(record, 'symbol'))
    
    trade_format = logging.Formatter(
        '%(asctime)s | %(symbol)s | %(action)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    trade_handler.setFormatter(trade_format)
    root_logger.addHandler(trade_handler)


def get_logger(name: str, context: Optional[Dict[str, Any]] = None) -> logging.Logger:
    """
    Get a logger instance with optional context.
    
    Args:
        name: Logger name (typically __name__)
        context: Optional context dictionary to add to all log messages
        
    Returns:
        Logger instance or LoggerAdapter with context
        
    Example:
        logger = get_logger(__name__, {'strategy': 'zero_hero'})
        logger.info("Signal detected", extra={'symbol': 'NIFTY'})
    """
    logger = logging.getLogger(name)
    
    if context:
        return TradingLoggerAdapter(logger, context)
    
    return logger


# Initialize logging on module import with default settings
setup_logging()
