"""
Main backtesting engine.

Replays historical data through the bot's strategy logic
and tracks performance.
"""

import pandas as pd
import numpy as np
from datetime import datetime, time
from typing import Optional, Dict, List
from utils.logger import get_logger
from utils.config_loader import load_config
from .data_loader import HistoricalDataLoader
from .metrics import calculate_metrics, BacktestMetrics

logger = get_logger(__name__)


class BacktestEngine:
    """
    Historical backtesting engine.
    
    Replays market data through strategy logic and tracks performance.
    """
    
    def __init__(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        initial_capital: float = 50000.0
    ):
        """
        Initialize backtest engine.
        
        Args:
            symbol: Instrument key to backtest
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            initial_capital: Starting capital
        """
        self.symbol = symbol
        self.start_date = start_date
        self.end_date = end_date
        self.initial_capital = initial_capital
        
        # Load configuration
        self.config = load_config()
        
        # Initialize data loader
        self.data_loader = HistoricalDataLoader()
        
        # Trading state
        self.capital = initial_capital
        self.positions = {}
        self.trades = []
        self.equity_curve = []
        
        # Strategy parameters from config
        self.rsi_buy_threshold = 51
        self.rsi_sell_threshold = 49
        self.stop_loss_pct = self.config.risk.stop_loss_pct / 100.0
        self.risk_per_trade = self.config.risk.risk_per_trade_pct / 100.0
        
        logger.info(
            f"Backtest initialized: {symbol}",
            extra={
                'action': 'INIT',
                'symbol': symbol,
                'start_date': start_date,
                'end_date': end_date,
                'initial_capital': initial_capital
            }
        )
    
    def run(self) -> Dict:
        """
        Run the backtest.
        
        Returns:
            Dictionary with results and metrics
        """
        logger.info(f"Starting backtest for {self.symbol}")
        
        # Load historical data
        df = self.data_loader.load_symbol_data(
            self.symbol,
            self.start_date,
            self.end_date
        )
        
        if df is None or df.empty:
            logger.error(f"No data available for {self.symbol}")
            return self._empty_results()
        
        logger.info(f"Loaded {len(df)} candles for backtesting")
        
        # Run simulation
        self._simulate(df)
        
        # Calculate metrics
        metrics = self._calculate_metrics()
        
        # Prepare results
        results = {
            'symbol': self.symbol,
            'start_date': self.start_date,
            'end_date': self.end_date,
            'metrics': metrics,
            'trades': pd.DataFrame(self.trades),
            'equity_curve': pd.Series(self.equity_curve)
        }
        
        logger.info(
            f"Backtest complete: {len(self.trades)} trades",
            extra={
                'total_trades': len(self.trades),
                'final_capital': self.capital,
                'return_pct': metrics.total_return_pct
            }
        )
        
        return results
    
    def _simulate(self, df: pd.DataFrame):
        """
        Simulate trading on historical data.
        
        Args:
            df: Historical OHLCV data with indicators
        """
        # Group by trading day
        df['date'] = df['timestamp'].dt.date
        trading_days = df['date'].unique()
        
        for day in trading_days:
            day_data = df[df['date'] == day].copy()
            
            # Skip if insufficient data
            if len(day_data) < 100:
                continue
            
            # Calculate morning range (before 10:00 AM)
            morning_cutoff = time(10, 0)
            morning_data = day_data[day_data['timestamp'].dt.time < morning_cutoff]
            
            if morning_data.empty:
                continue
            
            range_high = morning_data['high'].max()
            range_low = morning_data['low'].min()
            
            # Trading window (13:30 - 15:20)
            trading_start = time(13, 30)
            trading_end = time(15, 20)
            
            trading_window = day_data[
                (day_data['timestamp'].dt.time >= trading_start) &
                (day_data['timestamp'].dt.time <= trading_end)
            ]
            
            # Process each candle in trading window
            for idx, candle in trading_window.iterrows():
                # Update equity curve
                self._update_equity(candle)
                
                # Check for exits first
                self._check_exits(candle)
                
                # Check for new entries (if no position)
                if not self.positions:
                    self._check_entry(candle, range_high, range_low)
    
    def _check_entry(self, candle: pd.Series, range_high: float, range_low: float):
        """Check for entry signals."""
        price = candle['close']
        rsi = candle['rsi']
        
        # Breakout signals
        if price > range_high and rsi > self.rsi_buy_threshold:
            self._enter_trade('BUY', candle, 'BREAKOUT_HIGH')
        elif price < range_low and rsi < self.rsi_sell_threshold:
            self._enter_trade('SELL', candle, 'BREAKOUT_LOW')
    
    def _enter_trade(self, side: str, candle: pd.Series, reason: str):
        """Enter a new trade."""
        entry_price = candle['close']
        
        # Calculate position size based on risk
        risk_amount = self.capital * self.risk_per_trade
        stop_distance = entry_price * self.stop_loss_pct
        quantity = int(risk_amount / stop_distance)
        
        if quantity <= 0:
            return
        
        # Calculate stop loss
        if side == 'BUY':
            stop_loss = entry_price * (1 - self.stop_loss_pct)
        else:
            stop_loss = entry_price * (1 + self.stop_loss_pct)
        
        # Create position
        position = {
            'side': side,
            'entry_price': entry_price,
            'entry_time': candle['timestamp'],
            'quantity': quantity,
            'stop_loss': stop_loss,
            'reason': reason
        }
        
        self.positions[self.symbol] = position
        
        logger.debug(
            f"Entered {side} position",
            extra={
                'price': entry_price,
                'quantity': quantity,
                'reason': reason
            }
        )
    
    def _check_exits(self, candle: pd.Series):
        """Check for exit conditions."""
        if self.symbol not in self.positions:
            return
        
        position = self.positions[self.symbol]
        current_price = candle['close']
        
        # Check stop loss
        should_exit = False
        exit_reason = None
        
        if position['side'] == 'BUY':
            if current_price <= position['stop_loss']:
                should_exit = True
                exit_reason = 'STOP_LOSS'
        else:  # SELL
            if current_price >= position['stop_loss']:
                should_exit = True
                exit_reason = 'STOP_LOSS'
        
        # Check end of day (15:20)
        if candle['timestamp'].time() >= time(15, 20):
            should_exit = True
            exit_reason = 'EOD'
        
        if should_exit:
            self._exit_trade(candle, exit_reason)
    
    def _exit_trade(self, candle: pd.Series, reason: str):
        """Exit current position."""
        if self.symbol not in self.positions:
            return
        
        position = self.positions[self.symbol]
        exit_price = candle['close']
        
        # Calculate P&L
        if position['side'] == 'BUY':
            pnl_pct = ((exit_price - position['entry_price']) / position['entry_price']) * 100
        else:  # SELL
            pnl_pct = ((position['entry_price'] - exit_price) / position['entry_price']) * 100
        
        pnl_amount = (pnl_pct / 100) * (position['entry_price'] * position['quantity'])
        
        # Update capital
        self.capital += pnl_amount
        
        # Record trade
        trade = {
            'entry_time': position['entry_time'],
            'exit_time': candle['timestamp'],
            'side': position['side'],
            'entry_price': position['entry_price'],
            'exit_price': exit_price,
            'quantity': position['quantity'],
            'pnl_pct': pnl_pct,
            'pnl_amount': pnl_amount,
            'exit_reason': reason,
            'entry_reason': position['reason']
        }
        
        self.trades.append(trade)
        
        # Remove position
        del self.positions[self.symbol]
        
        logger.debug(
            f"Exited position: {reason}",
            extra={
                'pnl_pct': pnl_pct,
                'pnl_amount': pnl_amount
            }
        )
    
    def _update_equity(self, candle: pd.Series):
        """Update equity curve."""
        # Calculate unrealized P&L
        unrealized_pnl = 0
        if self.symbol in self.positions:
            position = self.positions[self.symbol]
            current_price = candle['close']
            
            if position['side'] == 'BUY':
                unrealized_pnl = (current_price - position['entry_price']) * position['quantity']
            else:
                unrealized_pnl = (position['entry_price'] - current_price) * position['quantity']
        
        total_equity = self.capital + unrealized_pnl
        self.equity_curve.append(total_equity)
    
    def _calculate_metrics(self) -> BacktestMetrics:
        """Calculate performance metrics."""
        if not self.trades:
            logger.warning("No trades executed in backtest")
            return BacktestMetrics(
                total_return_pct=0, annualized_return_pct=0, sharpe_ratio=0,
                max_drawdown_pct=0, max_drawdown_duration_days=0,
                total_trades=0, winning_trades=0, losing_trades=0, win_rate_pct=0,
                avg_win_pct=0, avg_loss_pct=0, largest_win_pct=0, largest_loss_pct=0,
                profit_factor=0, expectancy_pct=0, avg_trade_duration_minutes=0,
                starting_capital=self.initial_capital, ending_capital=self.capital,
                peak_capital=self.initial_capital
            )
        
        trades_df = pd.DataFrame(self.trades)
        equity_series = pd.Series(self.equity_curve)
        
        return calculate_metrics(trades_df, equity_series, self.initial_capital)
    
    def _empty_results(self) -> Dict:
        """Return empty results."""
        return {
            'symbol': self.symbol,
            'start_date': self.start_date,
            'end_date': self.end_date,
            'metrics': None,
            'trades': pd.DataFrame(),
            'equity_curve': pd.Series()
        }
