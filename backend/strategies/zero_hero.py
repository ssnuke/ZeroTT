from typing import Dict, Any, Optional
import pandas as pd
import numpy as np
from datetime import datetime, time
from .base import BaseStrategy
from utils.logger import get_logger

logger = get_logger(__name__)

class ZeroHeroStrategy(BaseStrategy):
    """
    Zero Hero Strategy: Targets institutional power hour breakouts on expiry days.
    Uses Pattern Analysis, Gamma Blast detection, and RSI/VWAP confirmation.
    """
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.rsi_buy_threshold = config.get('rsi_buy', 51)
        self.rsi_sell_threshold = config.get('rsi_sell', 49)
        self.gamma_multiplier = config.get('gamma_multiplier', 2.0)
        self.option_rr_targets = config.get('option_rr_targets', [1, 2, 5, 10, 50, 100])
        self.stock_tp_targets = config.get('stock_tp_targets', [0.01, 0.02, 0.03, 0.05, 0.10])
        self.trade_start_time = datetime.strptime(config.get('start_time', "09:15"), "%H:%M").time()
        self.trade_end_time = datetime.strptime(config.get('end_time', "15:15"), "%H:%M").time()
        
    def _add_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add RSI and VWAP to dataframe."""
        if df.empty: return df
        df = df.copy()
        df = df.sort_values('timestamp')
        
        # RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        df['rsi'] = 100 - (100 / (1 + (gain / loss)))
        
        # VWAP
        df['vwap'] = (df['close'] * df['volume']).cumsum() / df['volume'].cumsum()
        
        return df.sort_values('timestamp', ascending=False)

    def _resample(self, df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
        """Resample 1min data to higher timeframe."""
        if df.empty: return df
        temp_df = df.copy().set_index('timestamp').sort_index()
        res = temp_df.resample(timeframe).agg({
            'open': 'first', 
            'high': 'max', 
            'low': 'min', 
            'close': 'last', 
            'volume': 'sum', 
            'oi': 'last'
        }).dropna().reset_index()
        return self._add_indicators(res)

    def _analyze_patterns(self, df: pd.DataFrame) -> tuple:
        """Detect candlestick patterns."""
        if len(df) < 2: return None, None
        c, p = df.iloc[0], df.iloc[1]
        
        body = abs(c['close'] - c['open'])
        lower_wick = min(c['open'], c['close']) - c['low']
        upper_wick = c['high'] - max(c['open'], c['close'])
        
        # Hyper Sensitive Hammer / Shooting Star
        hammer = lower_wick > (1.5 * body) and upper_wick < (1 * body)
        shooting_star = upper_wick > (1.5 * body) and lower_wick < (1 * body)
        
        # Engulfing (Simplified)
        bullish_engulfing = c['close'] > p['open'] and c['open'] < p['close']
        bearish_engulfing = c['close'] < p['open'] and c['open'] > p['close']

        if bullish_engulfing or hammer: return "BUY", "PA_BULL"
        if bearish_engulfing or shooting_star: return "SELL", "PA_BEAR"
        
        return None, None

    def _detect_gamma_blast(self, df: pd.DataFrame) -> bool:
        """Detect high volume volatility expansion."""
        if len(df) < 6: return False
        c, recent = df.iloc[0], df.iloc[1:6]
        
        vol_spike = c['volume'] > (recent['volume'].mean() * self.gamma_multiplier)
        range_expansion = abs(c['close'] - c['open']) > ((recent['high'] - recent['low']).mean() * 1.2)
        
        return vol_spike and range_expansion

    def calculate_signal(self, df: pd.DataFrame, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Generate signal based on 5-minute breakout logic.
        """
        now = datetime.now().time()
        if not (self.trade_start_time <= now <= self.trade_end_time):
            return None

        # Resample to 5min
        df_5m = self._resample(df, "5min")
        if df_5m.empty or len(df_5m) < 20: return None
        
        # Analysis
        current = df_5m.iloc[0]
        pa_signal, pa_type = self._analyze_patterns(df_5m)
        gamma = self._detect_gamma_blast(df_5m)
        
        # Logic
        side = pa_signal
        
        # RSI Filter
        if gamma:
            if not side: # If no pattern but gamma exists, check RSI
                if current['rsi'] > 51: side = "BUY"
                elif current['rsi'] < 49: side = "SELL"
        
        final_signal = False
        reason = pa_type or ("GAMMA" if gamma else "BREAKOUT")
        
        if side == "BUY" and (pa_signal == "BUY" or gamma) and current['rsi'] > self.rsi_buy_threshold:
            final_signal = True
        elif side == "SELL" and (pa_signal == "SELL" or gamma) and current['rsi'] < self.rsi_sell_threshold:
            final_signal = True
            
        if final_signal:
            return {
                "side": side,
                "price": current['close'],
                "reason": reason,
                "strategy": self.name,
                "gamma_mode": gamma
            }
            
        return None

    def should_exit(self, position: Dict[str, Any], current_price: float, current_time: Any) -> Optional[Dict[str, Any]]:
        """
        Check for stop-loss or trailing stop updates.
        """
        entry = position['entry']
        sl = position['stop_loss']
        side = position['side']
        qty = position['qty']
        
        # Calculate current multiplier (for options) or gain
        if position['type'] == 'OPTION':
            mult = current_price / entry
        else:
            mult = 1.0 + ((current_price - entry) / entry) if side == "BUY" else 1.0 + ((entry - current_price) / entry)
            
        # 1. Stop Loss Check
        if (side == "BUY" and current_price <= sl) or (side == "SELL" and current_price >= sl):
            pnl = (current_price - entry) * qty if side == "BUY" else (entry - current_price) * qty
            return {
                "decision": "EXIT",
                "reason": "STOP_LOSS",
                "pnl": pnl,
                "price": current_price
            }
            
        # 2. Trailing Stop Logic (Update state)
        # Note: In a real "pure" strategy, we might return an "UPDATE_SL" signal.
        # For now, we'll return an info dict if SL changes, but the method signature asks for Exit...
        # We will mutate the position dictionary in place for state (dirty but effective for now)
        # or return a state update.
        
        updated_sl = sl
        
        if position['type'] == 'OPTION':
            for t in self.option_rr_targets:
                if mult >= t and t > position.get('highest_mult', 0):
                    position['highest_mult'] = t
                    new_sl = entry * 1.05 if t == 1 else entry * (t * 0.85)
                    updated_sl = max(sl, new_sl)
        else:
            for t in self.stock_tp_targets:
                if (mult - 1.0) >= t and t > position.get('last_target', 0):
                    position['last_target'] = t
                    n_sl = (entry + entry*t*0.7) if side == "BUY" else (entry - entry*t*0.7)
                    updated_sl = n_sl if side == "BUY" else min(sl, n_sl)
        
        if updated_sl != sl:
            return {
                "decision": "UPDATE_SL",
                "new_sl": updated_sl,
                "reason": "TRAILING_STOP"
            }
            
        return None
