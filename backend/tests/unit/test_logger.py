"""
Unit tests for the logger module.

Tests logging configuration, output formats, and context management.
"""

import pytest
import logging
import tempfile
import json
from pathlib import Path
from utils.logger import setup_logging, get_logger, TradingLoggerAdapter


class TestLogging:
    """Test suite for logging functionality."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        
    def teardown_method(self):
        """Clean up after tests."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        
        # Reset logging
        root_logger = logging.getLogger()
        root_logger.handlers.clear()
    
    def test_setup_logging_creates_log_directory(self):
        """Test that setup_logging creates log directory."""
        log_dir = Path(self.temp_dir) / "logs"
        setup_logging(log_dir=str(log_dir), enable_console=False)
        
        assert log_dir.exists()
        assert log_dir.is_dir()
    
    def test_setup_logging_creates_log_files(self):
        """Test that log files are created."""
        log_dir = Path(self.temp_dir) / "logs"
        setup_logging(
            log_dir=str(log_dir),
            enable_console=False,
            enable_file=True
        )
        
        # Log something
        logger = get_logger(__name__)
        logger.info("Test message")
        
        # Check log file exists
        log_file = log_dir / "trading_bot.log"
        assert log_file.exists()
    
    def test_get_logger_returns_logger(self):
        """Test that get_logger returns a logger instance."""
        logger = get_logger(__name__)
        assert isinstance(logger, logging.Logger)
    
    def test_get_logger_with_context(self):
        """Test logger with context returns adapter."""
        logger = get_logger(__name__, context={'strategy': 'test'})
        assert isinstance(logger, TradingLoggerAdapter)
    
    def test_log_levels(self):
        """Test different log levels."""
        log_dir = Path(self.temp_dir) / "logs"
        setup_logging(log_dir=str(log_dir), enable_console=False, log_level="DEBUG")
        
        logger = get_logger(__name__)
        logger.debug("Debug message")
        logger.info("Info message")
        logger.warning("Warning message")
        logger.error("Error message")
        
        # Read log file
        log_file = log_dir / "trading_bot.log"
        content = log_file.read_text()
        
        assert "Debug message" in content
        assert "Info message" in content
        assert "Warning message" in content
        assert "Error message" in content
    
    def test_json_logging(self):
        """Test JSON structured logging."""
        log_dir = Path(self.temp_dir) / "logs"
        setup_logging(
            log_dir=str(log_dir),
            enable_console=False,
            enable_file=False,
            enable_json=True
        )
        
        logger = get_logger(__name__)
        logger.info("Test JSON log", extra={'symbol': 'NIFTY', 'price': 21500})
        
        # Read JSON log file
        json_file = log_dir / "trading_bot.json"
        assert json_file.exists()
        
        content = json_file.read_text().strip()
        log_entry = json.loads(content)
        
        assert log_entry['message'] == "Test JSON log"
        assert log_entry['level'] == "INFO"
        assert 'timestamp' in log_entry


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
