"""
Performance metrics calculator for backtesting.

Calculates comprehensive trading performance metrics including
returns, risk metrics, and trade statistics.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class BacktestMetrics:
    """Container for backtest performance metrics."""
    
    # Return metrics
    total_return_pct: float
    annualized_return_pct: float
    
    # Risk metrics
    sharpe_ratio: float
    max_drawdown_pct: float
    max_drawdown_duration_days: int
    
    # Trade statistics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    
    # P&L metrics
    avg_win_pct: float
    avg_loss_pct: float
    largest_win_pct: float
    largest_loss_pct: float
    profit_factor: float
    expectancy_pct: float
    
    # Duration metrics
    avg_trade_duration_minutes: float
    
    # Capital metrics
    starting_capital: float
    ending_capital: float
    peak_capital: float
    
    def to_dict(self) -> dict:
        """Convert metrics to dictionary."""
        return {
            'total_return_pct': round(self.total_return_pct, 2),
            'annualized_return_pct': round(self.annualized_return_pct, 2),
            'sharpe_ratio': round(self.sharpe_ratio, 2),
            'max_drawdown_pct': round(self.max_drawdown_pct, 2),
            'max_drawdown_duration_days': self.max_drawdown_duration_days,
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'win_rate_pct': round(self.win_rate_pct, 2),
            'avg_win_pct': round(self.avg_win_pct, 2),
            'avg_loss_pct': round(self.avg_loss_pct, 2),
            'largest_win_pct': round(self.largest_win_pct, 2),
            'largest_loss_pct': round(self.largest_loss_pct, 2),
            'profit_factor': round(self.profit_factor, 2),
            'expectancy_pct': round(self.expectancy_pct, 2),
            'avg_trade_duration_minutes': round(self.avg_trade_duration_minutes, 2),
            'starting_capital': round(self.starting_capital, 2),
            'ending_capital': round(self.ending_capital, 2),
            'peak_capital': round(self.peak_capital, 2)
        }


def calculate_metrics(
    trades_df: pd.DataFrame,
    equity_curve: pd.Series,
    initial_capital: float
) -> BacktestMetrics:
    """
    Calculate comprehensive backtest metrics.
    
    Args:
        trades_df: DataFrame with trade results
        equity_curve: Series with equity over time
        initial_capital: Starting capital
        
    Returns:
        BacktestMetrics object with all calculated metrics
    """
    if trades_df.empty:
        logger.warning("No trades to calculate metrics")
        return _empty_metrics(initial_capital)
    
    # Return metrics
    final_capital = equity_curve.iloc[-1]
    total_return = ((final_capital - initial_capital) / initial_capital) * 100
    
    # Calculate annualized return
    days = (trades_df['exit_time'].max() - trades_df['entry_time'].min()).days
    years = max(days / 365.0, 1/365.0)  # Avoid division by zero
    annualized_return = ((final_capital / initial_capital) ** (1 / years) - 1) * 100
    
    # Risk metrics
    returns = equity_curve.pct_change().dropna()
    sharpe = calculate_sharpe_ratio(returns)
    max_dd, max_dd_duration = calculate_max_drawdown(equity_curve)
    
    # Trade statistics
    total_trades = len(trades_df)
    wins = trades_df[trades_df['pnl_pct'] > 0]
    losses = trades_df[trades_df['pnl_pct'] <= 0]
    
    winning_trades = len(wins)
    losing_trades = len(losses)
    win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
    
    # P&L metrics
    avg_win = wins['pnl_pct'].mean() if not wins.empty else 0
    avg_loss = losses['pnl_pct'].mean() if not losses.empty else 0
    largest_win = wins['pnl_pct'].max() if not wins.empty else 0
    largest_loss = losses['pnl_pct'].min() if not losses.empty else 0
    
    # Profit factor
    gross_profit = wins['pnl_pct'].sum() if not wins.empty else 0
    gross_loss = abs(losses['pnl_pct'].sum()) if not losses.empty else 0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else 0
    
    # Expectancy
    expectancy = (win_rate/100 * avg_win) + ((1 - win_rate/100) * avg_loss)
    
    # Duration metrics
    trades_df['duration'] = (trades_df['exit_time'] - trades_df['entry_time']).dt.total_seconds() / 60
    avg_duration = trades_df['duration'].mean()
    
    # Capital metrics
    peak_capital = equity_curve.max()
    
    return BacktestMetrics(
        total_return_pct=total_return,
        annualized_return_pct=annualized_return,
        sharpe_ratio=sharpe,
        max_drawdown_pct=max_dd,
        max_drawdown_duration_days=max_dd_duration,
        total_trades=total_trades,
        winning_trades=winning_trades,
        losing_trades=losing_trades,
        win_rate_pct=win_rate,
        avg_win_pct=avg_win,
        avg_loss_pct=avg_loss,
        largest_win_pct=largest_win,
        largest_loss_pct=largest_loss,
        profit_factor=profit_factor,
        expectancy_pct=expectancy,
        avg_trade_duration_minutes=avg_duration,
        starting_capital=initial_capital,
        ending_capital=final_capital,
        peak_capital=peak_capital
    )


def calculate_sharpe_ratio(returns: pd.Series, risk_free_rate: float = 0.05) -> float:
    """
    Calculate Sharpe ratio.
    
    Args:
        returns: Series of returns
        risk_free_rate: Annual risk-free rate (default 5%)
        
    Returns:
        Sharpe ratio
    """
    if returns.empty or returns.std() == 0:
        return 0.0
    
    # Annualize returns and volatility
    annual_return = returns.mean() * 252  # Trading days
    annual_vol = returns.std() * np.sqrt(252)
    
    sharpe = (annual_return - risk_free_rate) / annual_vol
    return sharpe


def calculate_max_drawdown(equity_curve: pd.Series) -> tuple:
    """
    Calculate maximum drawdown and its duration.
    
    Args:
        equity_curve: Series with equity over time
        
    Returns:
        Tuple of (max_drawdown_pct, duration_in_days)
    """
    if equity_curve.empty:
        return 0.0, 0
    
    # Calculate running maximum
    running_max = equity_curve.expanding().max()
    
    # Calculate drawdown
    drawdown = (equity_curve - running_max) / running_max * 100
    
    # Maximum drawdown
    max_dd = drawdown.min()
    
    # Calculate duration
    # Find periods where we're in drawdown
    in_drawdown = drawdown < 0
    
    if not in_drawdown.any():
        return 0.0, 0
    
    # Find longest consecutive drawdown period
    drawdown_periods = []
    current_period = 0
    
    for is_dd in in_drawdown:
        if is_dd:
            current_period += 1
        else:
            if current_period > 0:
                drawdown_periods.append(current_period)
            current_period = 0
    
    if current_period > 0:
        drawdown_periods.append(current_period)
    
    max_duration = max(drawdown_periods) if drawdown_periods else 0
    
    # Convert to days (assuming 1-minute data)
    max_duration_days = max_duration // (60 * 24)
    
    return abs(max_dd), max_duration_days


def _empty_metrics(initial_capital: float) -> BacktestMetrics:
    """Return empty metrics when no trades."""
    return BacktestMetrics(
        total_return_pct=0.0,
        annualized_return_pct=0.0,
        sharpe_ratio=0.0,
        max_drawdown_pct=0.0,
        max_drawdown_duration_days=0,
        total_trades=0,
        winning_trades=0,
        losing_trades=0,
        win_rate_pct=0.0,
        avg_win_pct=0.0,
        avg_loss_pct=0.0,
        largest_win_pct=0.0,
        largest_loss_pct=0.0,
        profit_factor=0.0,
        expectancy_pct=0.0,
        avg_trade_duration_minutes=0.0,
        starting_capital=initial_capital,
        ending_capital=initial_capital,
        peak_capital=initial_capital
    )
