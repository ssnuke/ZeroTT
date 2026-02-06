"""
Performance metrics calculation module.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Any

class PerformanceMetrics:
    """Calculates trading performance metrics."""
    
    @staticmethod
    def calculate_summary(trades: List[Any], initial_capital: float) -> Dict[str, Any]:
        """
        Calculate comprehensive performance summary.
        
        Args:
            trades: List of Trade objects (SQLAlchemy models)
            initial_capital: Starting capital
            
        Returns:
            Dictionary of metrics
        """
        if not trades:
            return {
                "total_trades": 0,
                "win_rate": 0.0,
                "total_pnl": 0.0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0
            }
            
        df = pd.DataFrame([{
            'pnl': t.pnl,
            'timestamp': t.exit_time
        } for t in trades if t.pnl is not None])
        
        if df.empty:
            return {
                "total_trades": len(trades),
                "win_rate": 0.0,
                "total_pnl": 0.0
            }
            
        # Basic Metrics
        total_pnl = df['pnl'].sum()
        wins = df[df['pnl'] > 0]
        losses = df[df['pnl'] <= 0]
        
        win_rate = (len(wins) / len(df)) * 100
        
        # Advanced Metrics need time-series of equity
        # For now, approximate using trade sequence
        df = df.sort_values('timestamp')
        df['equity'] = initial_capital + df['pnl'].cumsum()
        
        # Max Drawdown
        df['peak'] = df['equity'].cummax()
        df['drawdown'] = (df['equity'] - df['peak']) / df['peak']
        max_drawdown = df['drawdown'].min() * 100
        
        # Sharpe Ratio (Daily simplified)
        # Resample to daily PnL if possible, else use per-trade
        # Taking per-trade Sharpe for simplicity in this context
        avg_pnl = df['pnl'].mean()
        std_pnl = df['pnl'].std()
        sharpe = (avg_pnl / std_pnl) * np.sqrt(252) if std_pnl != 0 else 0
        
        return {
            "total_trades": len(df),
            "win_rate": round(win_rate, 2),
            "total_pnl": round(total_pnl, 2),
            "sharpe_ratio": round(sharpe, 2),
            "max_drawdown": round(max_drawdown, 2),
            "current_equity": round(initial_capital + total_pnl, 2),
            "avg_win": round(wins['pnl'].mean(), 2) if not wins.empty else 0,
            "avg_loss": round(losses['pnl'].mean(), 2) if not losses.empty else 0
        }
