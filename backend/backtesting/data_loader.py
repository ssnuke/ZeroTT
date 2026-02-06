"""
Historical data loader for backtesting.

Loads cached historical data from the history/ directory and
provides utilities for data preparation and resampling.
"""

import os
import pandas as pd
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)


class HistoricalDataLoader:
    """Load and prepare historical market data for backtesting."""
    
    def __init__(self, history_dir: str = "history"):
        """
        Initialize data loader.
        
        Args:
            history_dir: Directory containing cached historical data
        """
        self.history_dir = Path(history_dir)
        if not self.history_dir.exists():
            raise FileNotFoundError(f"History directory not found: {history_dir}")
    
    def load_symbol_data(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        """
        Load historical data for a symbol.
        
        Args:
            symbol: Instrument key (e.g., "NSE_INDEX|Nifty 50")
            start_date: Start date (YYYY-MM-DD), optional
            end_date: End date (YYYY-MM-DD), optional
            
        Returns:
            DataFrame with OHLCV data and indicators, or None if not found
        """
        # Convert symbol to filename format
        filename = f"{symbol.replace('|', '_')}_1y.csv"
        filepath = self.history_dir / filename
        
        if not filepath.exists():
            logger.warning(f"Historical data not found for {symbol}: {filepath}")
            return None
        
        try:
            logger.info(f"Loading historical data for {symbol}")
            df = pd.read_csv(filepath)
            
            # Parse timestamp
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            
            # Filter by date range if provided
            if start_date:
                start_dt = pd.to_datetime(start_date)
                if df['timestamp'].dt.tz is not None and start_dt.tz is None:
                    # If data is tz-aware but input is not, localize input to match data's timezone
                    start_dt = start_dt.tz_localize(df['timestamp'].dt.tz)
                df = df[df['timestamp'] >= start_dt]
                
            if end_date:
                end_dt = pd.to_datetime(end_date)
                # Set time to end of day for end_date
                end_dt = end_dt.replace(hour=23, minute=59, second=59)
                if df['timestamp'].dt.tz is not None and end_dt.tz is None:
                    end_dt = end_dt.tz_localize(df['timestamp'].dt.tz)
                df = df[df['timestamp'] <= end_dt]            
            # Sort by timestamp
            df = df.sort_values('timestamp').reset_index(drop=True)
            
            # Add indicators if not present
            if 'rsi' not in df.columns or 'vwap' not in df.columns:
                df = self.add_indicators(df)
            
            logger.info(
                f"Loaded {len(df)} candles for {symbol}",
                extra={
                    'action': 'LOAD_DATA',
                    'symbol': symbol,
                    'start': df['timestamp'].min(),
                    'end': df['timestamp'].max(),
                    'candles': len(df)
                }
            )
            
            return df
            
        except Exception as e:
            logger.error(f"Error loading data for {symbol}: {e}", exc_info=True)
            return None
    
    def load_multiple_symbols(
        self,
        symbols: List[str],
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> dict:
        """
        Load historical data for multiple symbols.
        
        Args:
            symbols: List of instrument keys
            start_date: Start date (YYYY-MM-DD), optional
            end_date: End date (YYYY-MM-DD), optional
            
        Returns:
            Dictionary mapping symbol to DataFrame
        """
        data = {}
        for symbol in symbols:
            df = self.load_symbol_data(symbol, start_date, end_date)
            if df is not None:
                data[symbol] = df
        
        logger.info(f"Loaded data for {len(data)}/{len(symbols)} symbols")
        return data
    
    @staticmethod
    def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
        """
        Add technical indicators to DataFrame.
        
        Args:
            df: DataFrame with OHLCV data
            
        Returns:
            DataFrame with RSI and VWAP added
        """
        df = df.copy()
        
        # RSI calculation
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['rsi'] = 100 - (100 / (1 + rs))
        
        # VWAP calculation
        df['vwap'] = (df['close'] * df['volume']).cumsum() / df['volume'].cumsum()
        
        # Fill NaN values
        df['rsi'] = df['rsi'].fillna(50)
        df['vwap'] = df['vwap'].fillna(df['close'])
        
        return df
    
    @staticmethod
    def resample_timeframe(
        df: pd.DataFrame,
        timeframe: str = '5min'
    ) -> pd.DataFrame:
        """
        Resample data to different timeframe.
        
        Args:
            df: DataFrame with 1-minute data
            timeframe: Target timeframe (e.g., '5min', '15min', '1H')
            
        Returns:
            Resampled DataFrame
        """
        df = df.set_index('timestamp')
        
        resampled = df.resample(timeframe).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum',
            'oi': 'last'
        }).dropna()
        
        resampled = resampled.reset_index()
        
        # Recalculate indicators for resampled data
        return HistoricalDataLoader.add_indicators(resampled)
    
    def get_available_symbols(self) -> List[str]:
        """
        Get list of symbols with cached data.
        
        Returns:
            List of available symbol keys
        """
        symbols = []
        for file in self.history_dir.glob("*_1y.csv"):
            # Convert filename back to symbol format
            symbol = file.stem.replace('_1y', '').replace('_', '|', 1)
            symbols.append(symbol)
        
        return sorted(symbols)
    
    def get_date_range(self, symbol: str) -> tuple:
        """
        Get available date range for a symbol.
        
        Args:
            symbol: Instrument key
            
        Returns:
            Tuple of (start_date, end_date) as datetime objects
        """
        df = self.load_symbol_data(symbol)
        if df is None or df.empty:
            return None, None
        
        return df['timestamp'].min(), df['timestamp'].max()
