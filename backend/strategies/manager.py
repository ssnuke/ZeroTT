from typing import Dict, List, Any
import pandas as pd
from .base import BaseStrategy
from .zero_hero import ZeroHeroStrategy
from utils.logger import get_logger

logger = get_logger(__name__)

class StrategyManager:
    """
    Manages multiple trading strategies.
    Routes data to strategies and collects signals.
    """
    
    def __init__(self, config: Dict[str, Any]):
        self.config = self._normalize_config(config)
        self.strategies: List[BaseStrategy] = []
        self._initialize_strategies()

    def _normalize_config(self, config: Any) -> Dict[str, Any]:
        """Normalize config to a dict for strategy consumption."""
        if hasattr(config, "model_dump"):
            return config.model_dump()
        if hasattr(config, "dict"):
            return config.dict()
        return config or {}
        
    def _initialize_strategies(self):
        """Initialize strategies based on configuration."""
        # For now, we manually initialize ZeroHero if not disabled
        # In a more dynamic system, we could use reflection or a registry
        
        # Check if ZeroHero is enabled in config (default True)
        zero_hero_config = self.config.get('strategies', {}).get('zero_hero', {})
        if zero_hero_config.get('enabled', True):
            # Pass the entire config or just strategy specific config
            # Here passing entire config for flexibility, but merged with specific overrides
            strategy_config = {**self.config.get('trading', {}), **zero_hero_config}
            self.register_strategy(ZeroHeroStrategy(strategy_config))
            
    def register_strategy(self, strategy: BaseStrategy):
        """Add a strategy to the manager."""
        self.strategies.append(strategy)
        logger.info(f"Registered strategy: {strategy.name}")
        
    def calculate_signals(self, df: pd.DataFrame, symbol: str) -> List[Dict[str, Any]]:
        """
        Pass data to all strategies and collect signals.
        """
        signals = []
        for strategy in self.strategies:
            try:
                signal = strategy.calculate_signal(df, symbol)
                if signal:
                    logger.info(f"Signal from {strategy.name}: {signal}")
                    signals.append(signal)
            except Exception as e:
                logger.error(f"Error in strategy {strategy.name}: {e}", exc_info=True)
        return signals

    def check_exits(self, positions: Dict[str, Any], current_prices: Dict[str, float]) -> List[Dict[str, Any]]:
        """
        Check exit conditions for all strategies/positions.
        """
        exits = []
        # Group positions by strategy? Or let all strategies check all positions?
        # Ideally, a position is tagged with the strategy that opened it.
        
        for symbol, pos in positions.items():
            strategy_name = pos.get('strategy', 'ZeroHero') # Default to ZeroHero for legacy
            price = current_prices.get(symbol)
            if not price: continue
            
            # Find the strategy instance
            strategy = next((s for s in self.strategies if s.name == "ZeroHeroStrategy"), None)
            
            # If strategy name matches simply (e.g. "ZeroHero" vs "ZeroHeroStrategy"), handle it
            # For now, simplified matching
            
            if strategy:
                try:
                    exit_signal = strategy.should_exit(pos, price, None)
                    if exit_signal:
                        exit_signal['symbol'] = symbol
                        exits.append(exit_signal)
                except Exception as e:
                    logger.error(f"Error checking exit for {symbol}: {e}")
                    
        return exits
