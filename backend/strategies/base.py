from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import pandas as pd
from utils.logger import get_logger

logger = get_logger(__name__)

class BaseStrategy(ABC):
    """
    Abstract base class for all trading strategies.
    Enforces a standard interface for signal generation and execution logic.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize the strategy with configuration.
        
        Args:
            config: Dictionary containing strategy-specific parameters
        """
        self.config = config
        self.name = self.__class__.__name__
        logger.info(f"Initialized strategy: {self.name}")

    @abstractmethod
    def calculate_signal(self, df: pd.DataFrame, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Analyze market data and generate a trading signal.
        
        Args:
            df: DataFrame containing historical candle data (OHLCV)
            symbol: The instrument symbol being analyzed
            
        Returns:
            Dict containing signal details (side, price, reason) or None if no signal
        """
        pass

    @abstractmethod
    def should_exit(self, position: Dict[str, Any], current_price: float, current_time: Any) -> Optional[Dict[str, Any]]:
        """
        Check if an open position should be exited.
        
        Args:
            position: Dictionary containing position details
            current_price: Current market price of the instrument
            current_time: Current timestamp
            
        Returns:
            Dict containing exit details (reason, pnl) or None if holding
        """
        pass
        
    def validate_config(self) -> bool:
        """
        Validate that necessary configuration parameters are present.
        Override this in subclasses for specific validation.
        """
        return True
