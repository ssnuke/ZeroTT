from typing import Dict, Any, Optional
from datetime import datetime, date
from utils.logger import get_logger
from utils.error_handler import TradingError
from database import DatabaseManager

logger = get_logger(__name__)

class RiskManager:
    """
    Centralized Risk Management System.
    Validates orders against portfolio limits and safety rules.
    """
    
    def __init__(self, config: Dict[str, Any], db: DatabaseManager):
        self.config = self._normalize_config(config)
        self.db = db
        
        # Load Risk Rules
        risk_conf = self.config.get('risk', {})
        self.max_portfolio_heat = risk_conf.get('max_portfolio_heat_pct', 10.0) / 100.0
        self.max_daily_loss_pct = risk_conf.get('max_daily_loss_pct', 5.0) / 100.0
        self.max_concurrent_positions = risk_conf.get('max_concurrent_positions', 3)
        self.risk_per_trade_pct = risk_conf.get('risk_per_trade_pct', 2.0) / 100.0
        
        self.daily_pnl = 0.0
        self.is_circuit_breaker_active = False
        
        # Initialize daily stats
        self._calculate_daily_stats()

    def _normalize_config(self, config: Any) -> Dict[str, Any]:
        """Normalize config to a dict for risk manager usage."""
        if hasattr(config, "model_dump"):
            return config.model_dump()
        if hasattr(config, "dict"):
            return config.dict()
        return config or {}
        
    def _calculate_daily_stats(self):
        """Calculate daily P&L from database on startup."""
        # This is a placeholder. In a real implementation we would query 
        # the database for all trades executed today.
        # For now, we rely on the bot to update us or simple fetch logic.
        try:
            # Future: db.get_daily_pnl(date.today())
            self.daily_pnl = 0.0 
        except Exception as e:
            logger.error(f"Failed to calculate daily stats: {e}")

    def update_pnl(self, pnl: float):
        """Update P&L accumulator."""
        self.daily_pnl += pnl
        logger.info(f"Risk Manager: Daily P&L updated to {self.daily_pnl}")
        
        # Check Circuit Breaker
        total_capital = self.config.get('trading', {}).get('initial_capital', 100000)
        daily_loss_pct = (self.daily_pnl / total_capital)
        
        if daily_loss_pct < -self.max_daily_loss_pct:
            self.is_circuit_breaker_active = True
            logger.critical(f"📉 CIRCUIT BREAKER TRIGGERED! Daily loss {daily_loss_pct:.2%} exceeds limit {self.max_daily_loss_pct:.2%}")

    def validate_trade(self, 
                       symbol: str, 
                       side: str, 
                       current_capital: float, 
                       used_capital: float, 
                       active_positions_count: int) -> bool:
        """
        Validate a proposed trade against risk rules.
        Raises TradingError if invalid.
        """
        
        # 1. Circuit Breaker Check
        if self.is_circuit_breaker_active:
            raise TradingError(f"Circuit breaker active. Daily loss exceeded.")
            
        # 2. Max Positions Check
        if active_positions_count >= self.max_concurrent_positions:
            raise TradingError(f"Max concurrent positions reached ({active_positions_count}/{self.max_concurrent_positions})")
            
        # 3. Portfolio Heat Check (Total Capital Exposure)
        total_capital = current_capital + used_capital
        # Assumes the next trade uses risk_per_trade_pct of CAPITAL (allocation)
        # Note: 'risk_per_trade' usually means amount to lose, but here we treat it as allocation for simplicity 
        # or we calculate allocation.
        # Let's assume standard allocation = 20k or calculated based on risk.
        
        # Simple Check: Is there enough free capital?
        # Enhanced Check: Is total exposure too high?
        if (used_capital / total_capital) > self.max_portfolio_heat:
            raise TradingError(f"Max portfolio heat reached ({used_capital/total_capital:.1%})")
            
        return True

    def calculate_position_size(self, total_capital: float, entry_price: float, stop_loss: float) -> int:
        """
        Calculate safe position size based on risk per trade.
        """
        risk_amount = total_capital * self.risk_per_trade_pct
        risk_per_share = abs(entry_price - stop_loss)
        
        if risk_per_share == 0:
            return 0
            
        qty = int(risk_amount / risk_per_share)
        return qty
