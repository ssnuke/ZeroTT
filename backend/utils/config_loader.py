"""
Configuration management system for the Upstox Trading Bot.

Loads and validates configuration from YAML files with support for
environment-specific overrides and runtime validation.

Usage:
    from utils.config_loader import load_config
    
    config = load_config()
    risk_per_trade = config.risk.risk_per_trade_pct
"""

import os
import yaml
import logging
from pathlib import Path
from typing import Any, Dict, Optional, List
from pydantic import BaseModel, Field, validator, ValidationError
from enum import Enum

logger = logging.getLogger(__name__)


class Environment(str, Enum):
    """Deployment environment types."""
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class TradingConfig(BaseModel):
    """Trading strategy configuration."""
    
    # Paper trading
    paper_trading: bool = Field(True, description="Enable paper trading mode")
    initial_capital: float = Field(50000.0, description="Initial capital in INR")
    
    # Trading hours
    power_hour_start: str = Field("14:15", description="Power hour start time (HH:MM)")
    power_hour_end: str = Field("15:30", description="Power hour end time (HH:MM)")
    market_close: str = Field("15:30", description="Market close time (HH:MM)")
    
    # Expiry settings
    trade_only_expiry: bool = Field(True, description="Trade only on expiry days")
    expiry_day: str = Field("Thursday", description="Weekly expiry day")
    
    # Technical indicators
    rsi_period: int = Field(14, description="RSI calculation period")
    rsi_overbought: float = Field(70.0, description="RSI overbought threshold")
    rsi_oversold: float = Field(30.0, description="RSI oversold threshold")
    vwap_enabled: bool = Field(True, description="Enable VWAP indicator")
    
    # Pattern recognition
    pattern_recognition_enabled: bool = Field(True, description="Enable candlestick patterns")
    min_pattern_strength: float = Field(0.6, description="Minimum pattern strength (0-1)")
    
    # Gamma blast detection
    gamma_blast_enabled: bool = Field(True, description="Enable gamma blast detection")
    gamma_volume_multiplier: float = Field(2.0, description="Volume spike multiplier")
    gamma_price_change_pct: float = Field(1.5, description="Price change % for gamma blast")
    
    # OTM option selection
    otm_percentage: float = Field(2.0, description="OTM percentage from spot")
    gamma_otm_percentage: float = Field(3.0, description="OTM % for gamma mode")
    
    # Trailing stop-loss
    trailing_stop_enabled: bool = Field(True, description="Enable trailing stop-loss")
    initial_stop_loss_pct: float = Field(25.0, description="Initial stop-loss %")
    trailing_activation_pct: float = Field(10.0, description="Profit % to activate trailing")
    trailing_step_pct: float = Field(5.0, description="Trailing step %")
    
    # Capital compounding
    compounding_enabled: bool = Field(True, description="Enable capital compounding")
    
    # Timeframes
    analysis_timeframes: List[str] = Field(
        ["1m", "5m", "15m"],
        description="Timeframes for multi-timeframe analysis"
    )
    
    # Bot operation settings
    bot: Optional[Dict[str, Any]] = Field(
        None,
        description="Bot-specific operation settings"
    )
    
    # Momentum stocks
    momentum_stocks: Optional[Dict[str, Any]] = Field(
        None,
        description="Momentum stock scanning configuration"
    )
    
    @validator('power_hour_start', 'power_hour_end', 'market_close')
    def validate_time_format(cls, v):
        """Validate time format is HH:MM."""
        try:
            hours, minutes = v.split(':')
            if not (0 <= int(hours) < 24 and 0 <= int(minutes) < 60):
                raise ValueError
            return v
        except:
            raise ValueError(f"Invalid time format: {v}. Expected HH:MM")


class RiskConfig(BaseModel):
    """Risk management configuration."""
    
    # Position sizing
    risk_per_trade_pct: float = Field(
        2.0,
        description="Risk per trade as % of capital",
        ge=0.1,
        le=10.0
    )
    position_sizing_method: str = Field(
        "fixed_percentage",
        description="Position sizing method: fixed_percentage, atr_based, kelly"
    )
    
    # Portfolio limits
    max_portfolio_heat_pct: float = Field(
        10.0,
        description="Maximum total portfolio risk %",
        ge=1.0,
        le=50.0
    )
    max_concurrent_positions: int = Field(
        3,
        description="Maximum number of concurrent positions",
        ge=1,
        le=10
    )
    max_positions_per_symbol: int = Field(
        1,
        description="Maximum positions per symbol",
        ge=1,
        le=5
    )
    
    # Loss limits
    daily_loss_limit_pct: float = Field(
        5.0,
        description="Daily loss limit as % of capital",
        ge=1.0,
        le=20.0
    )
    weekly_loss_limit_pct: float = Field(
        10.0,
        description="Weekly loss limit as % of capital",
        ge=2.0,
        le=30.0
    )
    max_drawdown_pct: float = Field(
        15.0,
        description="Maximum drawdown before stopping",
        ge=5.0,
        le=50.0
    )
    
    # Stop-loss
    stop_loss_pct: float = Field(
        25.0,
        description="Stop-loss percentage",
        ge=5.0,
        le=50.0
    )
    use_atr_stop: bool = Field(
        False,
        description="Use ATR-based stop-loss"
    )
    atr_multiplier: float = Field(
        2.0,
        description="ATR multiplier for stop-loss",
        ge=1.0,
        le=5.0
    )
    
    # Capital allocation
    max_capital_per_trade_pct: float = Field(
        40.0,
        description="Maximum capital allocation per trade %",
        ge=10.0,
        le=100.0
    )
    
    @validator('risk_per_trade_pct')
    def validate_risk_per_trade(cls, v):
        """Warn if risk per trade is too high."""
        if v > 5.0:
            logger.warning(
                f"Risk per trade is {v}%, which is higher than recommended (2-5%). "
                "This may lead to significant losses."
            )
        return v


class SymbolConfig(BaseModel):
    """Individual symbol configuration."""
    
    name: str = Field(..., description="Symbol name")
    instrument_key: str = Field(..., description="Upstox instrument key")
    lot_size: int = Field(1, description="Lot size for options", ge=1)
    tick_size: float = Field(0.05, description="Minimum price movement", gt=0)
    enabled: bool = Field(True, description="Enable trading for this symbol")
    is_index: bool = Field(True, description="Is this an index")


class SymbolsConfig(BaseModel):
    """Configuration for all tradeable symbols."""
    
    symbols: List[SymbolConfig] = Field(
        default_factory=list,
        description="List of tradeable symbols"
    )
    
    symbol_names: Optional[Dict[str, str]] = Field(
        None,
        description="Display names for symbols"
    )
    
    def get_enabled_symbols(self) -> List[SymbolConfig]:
        """Get list of enabled symbols."""
        return [s for s in self.symbols if s.enabled]
    
    def get_symbol(self, name: str) -> Optional[SymbolConfig]:
        """Get symbol configuration by name."""
        for symbol in self.symbols:
            if symbol.name == name:
                return symbol
        return None


class DatabaseConfig(BaseModel):
    """Database configuration."""
    
    type: str = Field("sqlite", description="Database type: sqlite or postgresql")
    sqlite_path: str = Field("data/trading_bot.db", description="SQLite database path")
    
    # PostgreSQL settings
    pg_host: str = Field("localhost", description="PostgreSQL host")
    pg_port: int = Field(5432, description="PostgreSQL port")
    pg_database: str = Field("trading_bot", description="PostgreSQL database name")
    pg_user: str = Field("postgres", description="PostgreSQL user")
    pg_password: str = Field("", description="PostgreSQL password")
    
    # Connection pool
    pool_size: int = Field(5, description="Connection pool size", ge=1, le=20)
    max_overflow: int = Field(10, description="Max overflow connections", ge=0, le=50)
    
    # Backup
    backup_enabled: bool = Field(True, description="Enable automatic backups")
    backup_interval_hours: int = Field(24, description="Backup interval in hours", ge=1)
    backup_retention_days: int = Field(30, description="Backup retention in days", ge=1)


class LoggingConfig(BaseModel):
    """Logging configuration."""
    
    log_level: str = Field("INFO", description="Log level: DEBUG, INFO, WARNING, ERROR")
    log_dir: str = Field("logs", description="Log directory path")
    enable_console: bool = Field(True, description="Enable console logging")
    enable_file: bool = Field(True, description="Enable file logging")
    enable_json: bool = Field(False, description="Enable JSON structured logging")
    max_file_size_mb: int = Field(10, description="Max log file size in MB", ge=1, le=100)
    backup_count: int = Field(5, description="Number of backup log files", ge=1, le=20)
    
    @validator('log_level')
    def validate_log_level(cls, v):
        """Validate log level."""
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if v.upper() not in valid_levels:
            raise ValueError(f"Invalid log level: {v}. Must be one of {valid_levels}")
        return v.upper()


class Config(BaseModel):
    """Main configuration container."""
    
    environment: Environment = Field(Environment.DEVELOPMENT, description="Deployment environment")
    trading: TradingConfig = Field(default_factory=TradingConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    symbols: SymbolsConfig = Field(default_factory=SymbolsConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


class ConfigLoader:
    """
    Configuration loader with environment-specific overrides.
    
    Loads configuration in the following order (later overrides earlier):
    1. Default values (in Pydantic models)
    2. Base config file (config/trading_config.yaml)
    3. Environment-specific config (config/trading_config.production.yaml)
    4. Environment variables
    """
    
    def __init__(self, config_dir: str = "config", environment: Optional[str] = None):
        self.config_dir = Path(config_dir)
        self.environment = environment or os.getenv("TRADING_ENV", "development")
        
    def load(self) -> Config:
        """
        Load and validate configuration.
        
        Returns:
            Validated Config object
            
        Raises:
            ConfigurationError: If configuration is invalid
        """
        from .error_handler import ConfigurationError
        
        try:
            # Start with empty config dict
            config_data: Dict[str, Any] = {
                'environment': self.environment
            }
            
            # Load base configs
            config_data['trading'] = self._load_yaml('trading_config.yaml')
            config_data['risk'] = self._load_yaml('risk_config.yaml')
            config_data['symbols'] = self._load_yaml('symbols_config.yaml')
            
            # Load environment-specific overrides
            env_suffix = f".{self.environment}"
            trading_env = self._load_yaml(f'trading_config{env_suffix}.yaml', required=False)
            if trading_env:
                config_data['trading'].update(trading_env)
            
            risk_env = self._load_yaml(f'risk_config{env_suffix}.yaml', required=False)
            if risk_env:
                config_data['risk'].update(risk_env)
            
            # Apply environment variable overrides
            self._apply_env_overrides(config_data)
            
            # Validate and create Config object
            config = Config(**config_data)
            
            logger.info(
                f"Configuration loaded successfully for environment: {self.environment}"
            )
            
            return config
            
        except ValidationError as e:
            raise ConfigurationError(
                f"Configuration validation failed: {e}",
                details={'errors': e.errors()}
            )
        except Exception as e:
            raise ConfigurationError(
                f"Failed to load configuration: {e}",
                details={'error': str(e)}
            )
    
    def _load_yaml(self, filename: str, required: bool = True) -> Dict[str, Any]:
        """Load YAML configuration file."""
        filepath = self.config_dir / filename
        
        if not filepath.exists():
            if required:
                raise FileNotFoundError(f"Required config file not found: {filepath}")
            return {}
        
        try:
            with open(filepath, 'r') as f:
                data = yaml.safe_load(f)
                return data or {}
        except yaml.YAMLError as e:
            raise ValueError(f"Invalid YAML in {filepath}: {e}")
    
    def _apply_env_overrides(self, config_data: Dict[str, Any]) -> None:
        """Apply environment variable overrides."""
        # Example: TRADING_PAPER_TRADING=false
        # Maps to config_data['trading']['paper_trading'] = False
        
        env_mappings = {
            'TRADING_PAPER_TRADING': ('trading', 'paper_trading', bool),
            'TRADING_INITIAL_CAPITAL': ('trading', 'initial_capital', float),
            'RISK_PER_TRADE_PCT': ('risk', 'risk_per_trade_pct', float),
            'MAX_POSITIONS': ('risk', 'max_concurrent_positions', int),
            'DB_TYPE': ('database', 'type', str),
            'LOG_LEVEL': ('logging', 'log_level', str),
            # PostgreSQL keys
            'POSTGRES_HOST': ('database', 'pg_host', str),
            'POSTGRES_PORT': ('database', 'pg_port', int),
            'POSTGRES_DB': ('database', 'pg_database', str),
            'POSTGRES_USER': ('database', 'pg_user', str),
            'POSTGRES_PASSWORD': ('database', 'pg_password', str),
        }
        
        for env_var, (section, key, type_func) in env_mappings.items():
            value = os.getenv(env_var)
            if value is not None:
                if section not in config_data:
                    config_data[section] = {}
                
                # Convert string to appropriate type
                if type_func == bool:
                    config_data[section][key] = value.lower() in ('true', '1', 'yes')
                else:
                    config_data[section][key] = type_func(value)
                
                logger.info(f"Applied environment override: {env_var}={value}")


def load_config(config_dir: str = "config", environment: Optional[str] = None) -> Config:
    """
    Convenience function to load configuration.
    
    Args:
        config_dir: Directory containing config files
        environment: Environment name (development, staging, production)
        
    Returns:
        Validated Config object
        
    Example:
        config = load_config()
        print(config.trading.paper_trading)
    """
    loader = ConfigLoader(config_dir, environment)
    return loader.load()
