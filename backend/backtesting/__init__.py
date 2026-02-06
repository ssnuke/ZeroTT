"""
Backtesting module for the Upstox Trading Bot.

This module provides historical backtesting capabilities using
the bot's actual strategy logic with cached historical data.
"""

from .backtest_engine import BacktestEngine
from .metrics import BacktestMetrics, calculate_metrics
from .data_loader import HistoricalDataLoader

__all__ = [
    'BacktestEngine',
    'BacktestMetrics',
    'calculate_metrics',
    'HistoricalDataLoader'
]
