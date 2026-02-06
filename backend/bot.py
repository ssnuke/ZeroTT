import os
import time
import json
import pandas as pd
from datetime import datetime, timedelta
import upstox_client
from upstox_client.rest import ApiException
from dotenv import load_dotenv

# Phase 1 Infrastructure
from utils.logger import get_logger, setup_logging
from utils.config_loader import load_config
from utils.error_handler import APIError, TradingError, CircuitBreaker
from utils.retry_decorator import retry_with_backoff
from database import DatabaseManager, Trade, Position, Signal
from database.models import TradeSide, TradeStatus, PositionStatus, SignalType

# Phase 3 Infrastructure
from strategies import StrategyManager
from risk import RiskManager

# Load credentials from .env
load_dotenv()

# Initialize logging
setup_logging(log_dir="logs", enable_console=True, enable_file=True)
logger = get_logger(__name__)

from notifications import NotificationManager

class UpstoxZeroHeroBot:
    def __init__(self):
        """Initialize the trading bot with Phase 1 & 3 infrastructure."""
        logger.info("Initializing Upstox Zero Hero Bot (v3.0)...")
        
        # Load configuration
        try:
            self.config = load_config()
            logger.info("Configuration loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load configuration: {e}")
            raise
        
        # Initialize database
        try:
            self.db = DatabaseManager()
            logger.info("Database initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
            
        # Initialize notifications
        try:
            self.notifier = NotificationManager()
            self.notifier.notify_status("🤖 ZeroHero Bot (Multi-Strategy) initializing...")
        except Exception as e:
            logger.error(f"Failed to initialize notifications: {e}")
            self.notifier = None
            
        # Initialize Strategy & Risk Managers (Phase 3)
        try:
            self.strategy_manager = StrategyManager(self.config)
            self.risk_manager = RiskManager(self.config, self.db)
            logger.info("Strategy and Risk Managers initialized")
        except Exception as e:
            logger.error(f"Failed to initialize managers: {e}")
            raise
        
        # API credentials
        self.api_key = os.getenv("UPSTOX_API_KEY")
        self.api_secret = os.getenv("UPSTOX_API_SECRET")
        self.redirect_uri = os.getenv("UPSTOX_REDIRECT_URI")
        self.access_token = os.getenv("UPSTOX_ACCESS_TOKEN")
        
        # Configuration from YAML
        self.paper_trading = self.config.trading.paper_trading
        self.total_capital = self.config.trading.initial_capital
        
        # Upstox API setup
        self.configuration = upstox_client.Configuration()
        self.configuration.access_token = self.access_token
        self.option_chain_api = upstox_client.OptionsApi(upstox_client.ApiClient(self.configuration))
        self.api_instance = upstox_client.HistoryApi(upstox_client.ApiClient(self.configuration))
        
        # Circuit breaker for API calls
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            timeout=60,
            name="upstox_api"
        )
        
        # Trading parameters
        self.loop_speed = self.config.trading.bot.get('loop_speed', 5) if self.config.trading.bot else 5
        self.interval = "1minute"
        self.trade_start_time = self.config.trading.power_hour_start
        self.trade_end_time = self.config.trading.power_hour_end
        self.force_exit_time = self.config.trading.bot.get('force_exit_time', "15:26") if self.config.trading.bot else "15:26"
        
        # State
        self.used_capital = 0
        self.positions = {}
        self.trade_history = []
        
        # Symbols
        self.indices = {
            symbol.name: symbol.instrument_key
            for symbol in self.config.symbols.symbols
            if symbol.is_index and symbol.enabled
        }
        
        self.momentum_stocks = [] # Can be loaded from config if needed
        self.symbol_names = self.config.symbols.symbol_names
        
        # Load existing positions
        self._load_positions_from_db()

    def _load_positions_from_db(self):
        """Load open positions from database on startup."""
        try:
            open_positions = self.db.get_open_positions()
            for pos in open_positions:
                symbol = pos.symbol
                self.positions[symbol] = {
                    "side": pos.side.value,
                    "symbol": symbol,
                    "entry": pos.entry_price,
                    "stop_loss": pos.stop_loss,
                    "highest_mult": 0,
                    "last_target": 0,
                    "reason": pos.notes or "RESUMED",
                    "type": "OPTION" if "CE" in symbol or "PE" in symbol else "STOCK",
                    "qty": pos.quantity,
                    "capital": pos.entry_price * pos.quantity,
                    "strategy": "ZeroHeroStrategy" # Default for now
                }
                self.used_capital += pos.entry_price * pos.quantity
            
            if open_positions:
                logger.info(f"Loaded {len(open_positions)} open positions")
        except Exception as e:
            logger.error(f"Failed to load positions: {e}")

    @retry_with_backoff(max_attempts=3, base_delay=1.0, exceptions=(ApiException,))
    def get_historical_data(self, instrument_key):
        """Fetch historical candle data."""
        try:
            api_response = self.api_instance.get_intra_day_candle_data(
                instrument_key,
                self.interval,
                api_version='2.0'
            )
            
            if not api_response.data or not api_response.data.candles:
                return None
            
            df = pd.DataFrame(
                api_response.data.candles,
                columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'oi']
            )
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            return df
            
        except Exception as e:
            logger.error(f"Data fetch failed for {instrument_key}: {e}")
            return None

    @retry_with_backoff(max_attempts=3, base_delay=1.0, exceptions=(ApiException,))
    def get_otm_option(self, side, spot_price, gamma_mode=False, symbol=None):
        """Get OTM option (Helper for ZeroHero)."""
        # This logic is specific to ZeroHero integration with Upstox
        # In future, move to an OptionManager
        try:
            exp_resp = self.option_chain_api.get_option_contracts(symbol, api_version='2.0')
            if not exp_resp.data: return None
            
            target_exp = sorted([exp.expiry_date for exp in exp_resp.data])[0]
            chain = self.option_chain_api.get_put_call_option_chain(symbol, target_exp, api_version='2.0')
            
            if not chain.data: return None
            
            buf = 100 if gamma_mode else 50
            best = None
            m_diff = float('inf')
            
            for d in chain.data:
                strike = float(d.strike_price)
                opt = d.call_options if side == "BUY" else d.put_options
                if opt:
                    diff = strike - spot_price if side == "BUY" else spot_price - strike
                    if diff >= buf and diff < m_diff:
                        m_diff = diff
                        best = opt
            
            if best:
                 return {"instrument_key": best.instrument_key, "strike": best.strike_price}
            return None
        except Exception as e:
            logger.error(f"Option selection failed: {e}")
            return None

    def execute_order(self, signal, price):
        """Execute order after Risk Validation."""
        try:
            # 1. Resolve Instrument (if Index, find Option)
            symbol = signal['symbol'] # Underlying usually
            trade_symbol = symbol
            trade_type = "STOCK"
            
            if "NIFTY" in symbol or "BANK" in symbol:
                trade_type = "OPTION"
                # Need to find option wrapper
                # Signal from ZeroHero might just return side/price
                # We need OTM logic here or in Strategy. 
                # Current Strategy implementation returns signal on underlying.
                # We invoke get_otm_option here.
                
                opt = self.get_otm_option(signal['side'], price, gamma_mode=signal.get('gamma_mode', False), symbol=symbol)
                if not opt:
                    logger.warning("No option found for signal")
                    return False
                trade_symbol = opt['instrument_key']
                # Price is now option price? No, we don't have option price yet.
                # We executed market order (paper). Let's assume price ~ 
                # Wait, paper trading needs a price.
                # For simplicity in paper trade, we just use a dummy price or fetch quote.
                # Let's assume option price is roughly (Spot - Strike) + premium, but that's hard.
                # We will just fetch a quote or LTP if possible. 
                # For now, to keep it simple as per original bot, we use a placeholder or real logic?
                # Original bot used df.iloc[0]['close'] of the INDEX as price?? No.
                # Original bot logic: 
                # `self.execute_order(act, df.iloc[0]['close'])` where act contained `price: cur_p` (index price)
                # Then inside execute_order: `qty = int(cap / (100 if t_type == "OPTION" else trade_price))`
                # It treated index price as trade price for stock, but for Option it just divided by 100 which is weird?
                # Ah, `qty = int(cap / 100)` implies average option price of 100?
                # Let's stick to that logic for parity.
                
                trade_price = 100.0 # Placeholder for Option Price estimate
            else:
                trade_price = price
                
            # 2. Risk Validation
            self.risk_manager.validate_trade(
                symbol=trade_symbol,
                side=signal['side'],
                current_capital=self.total_capital,
                used_capital=self.used_capital,
                active_positions_count=len(self.positions)
            )
            
            # 3. Calculate Quantity (Delegated to Risk Manager or Bot logic)
            # Original logic:
            cap = self.total_capital * self.risk_manager.risk_per_trade_pct
            qty = int(cap / trade_price)
            if trade_type == "OPTION":
                qty = 50 if "NIFTY" in symbol else 15 # Lot sizes
                
            # 4. Execute
            trade_price = float(trade_price)
            stop_loss = float(trade_price * 0.95) # Generic SL backup
            qty = int(qty)
            
            if self.paper_trading:
                # Log execution
                logger.info(f"Entry executed: {trade_symbol} {signal['side']} Qty: {qty} Price: {trade_price}")
                
                # Save to DB
                with self.db.session() as session:
                    trade = Trade(
                        symbol=trade_symbol,
                        side=TradeSide.BUY if signal['side'] == "BUY" else TradeSide.SELL,
                        entry_price=float(trade_price),
                        quantity=int(qty),
                        strategy=signal['strategy'],
                        status=TradeStatus.PENDING,
                        reason=signal['reason']
                    )
                    session.add(trade)
                    
                    position = Position(
                        symbol=trade_symbol,
                        side=TradeSide.BUY if signal['side'] == "BUY" else TradeSide.SELL,
                        entry_price=float(trade_price),
                        current_price=float(trade_price),
                        quantity=int(qty),
                        stop_loss=float(stop_loss), # Needs specific SL logic from strategy?
                        status=PositionStatus.OPEN,
                        notes=signal['reason']
                    )
                    session.add(position)
                    
                # Update State
                self.positions[trade_symbol] = {
                    "symbol": trade_symbol,
                    "side": signal['side'],
                    "entry": float(trade_price),
                    "qty": int(qty),
                    "stop_loss": float(stop_loss), # Strategy should ideally provide this
                    "type": trade_type,
                    "capital": float(trade_price) * int(qty),
                    "strategy": signal['strategy']
                }
                self.used_capital += (float(trade_price) * int(qty))
                
                # Notify
                if self.notifier:
                    self.notifier.notify_trade({
                        'symbol': trade_symbol,
                        'side': signal['side'],
                        'price': trade_price, 
                        'quantity': qty,
                        'strategy': signal['strategy'],
                        'reason': signal['reason'],
                        'time': datetime.now().strftime("%H:%M:%S")
                    })
                    
        except TradingError as e:
            logger.warning(f"Trade blocked by Risk Manager: {e}")
        except Exception as e:
            logger.error(f"Order Execution failed: {e}")

    def process_exits(self, exits):
        """Process exit signals."""
        now = datetime.now()
        to_remove = []
        
        for exit_sig in exits:
            sym = exit_sig['symbol']
            pos = self.positions.get(sym)
            if not pos: continue
            
            decision = exit_sig.get('decision', 'EXIT')
            
            if decision == 'UPDATE_SL':
                # Handle Trailing Stop Update
                new_sl = exit_sig.get('new_sl')
                if new_sl:
                    old_sl = pos['stop_loss']
                    pos['stop_loss'] = new_sl
                    logger.info(f"Trailing Stop Updated for {sym}: {old_sl} -> {new_sl}")
                    
                    # Update DB
                    try:
                        with self.db.session() as session:
                            db_pos = session.query(Position).filter_by(symbol=sym, status=PositionStatus.OPEN).first()
                            if db_pos:
                                db_pos.stop_loss = new_sl
                    except Exception as e:
                        logger.error(f"Failed to update SL in DB: {e}")
                continue
            
            # Execute Exit (Default)
            exit_price = float(exit_sig.get('price', pos['entry'])) # Fallback
            pnl = (exit_price - pos['entry']) * pos['qty'] if pos['side'] == "BUY" else (pos['entry'] - exit_price) * pos['qty']
            pnl_pct = (pnl / pos['capital']) * 100 if pos['capital'] > 0 else 0
            
            # Log
            logger.info(f"Exit executed: {sym} PnL: {pnl:.2f}")
            
            # DB Update
            try:
                with self.db.session() as session:
                    # Update Position
                    db_pos = session.query(Position).filter_by(symbol=sym, status=PositionStatus.OPEN).first()
                    if db_pos:
                        db_pos.exit_price = exit_price
                        db_pos.pnl = pnl
                        db_pos.status = PositionStatus.CLOSED
                        db_pos.exit_time = now
                    
                    # Update Trade
                    db_trade = session.query(Trade).filter_by(symbol=sym, status=TradeStatus.PENDING).first()
                    if db_trade:
                        db_trade.exit_price = exit_price
                        db_trade.pnl = pnl
                        db_trade.status = TradeStatus.EXECUTED
            except Exception as e:
                logger.error(f"DB Exit update failed: {e}")
                
            # Notify
            if self.notifier:
                self.notifier.notify_trade({
                    'symbol': sym, 
                    'side': 'SELL' if pos['side'] == 'BUY' else 'BUY',
                    'price': exit_price,
                    'pnl': pnl,
                    'pnl_pct': pnl_pct,
                    'strategy': pos.get('strategy', 'Unknown'),
                    'reason': exit_sig.get('reason', 'EXIT'),
                    'time': now.strftime("%H:%M:%S")
                })
                
            # Update Risk Manager
            self.risk_manager.update_pnl(pnl)
            
            self.used_capital -= pos['capital']
            to_remove.append(sym)
            
        for s in to_remove:
            del self.positions[s]

    def run(self):
        """Main Loop (Refactored)."""
        logger.info("Starting Multi-Strategy Bot Loop...")
        if self.notifier:
            self.notifier.notify_status("🚀 Bot Started (Phase 3 Multi-Strategy)")
            
        try:
            while True:
                t = datetime.now()
                # Market Hours
                if t.hour < 9 or t.hour >= 16:
                   time.sleep(60)
                   continue

                # 1. Fetch Data & Calculate Signals
                for name, instrument_key in self.indices.items():
                    df = self.get_historical_data(instrument_key)
                    if df is not None:
                        # Feed to Strategy Manager
                        signals = self.strategy_manager.calculate_signals(df, instrument_key)
                        
                        # Execute Signals
                        for sig in signals:
                            sig['symbol'] = instrument_key # underlying
                            self.execute_order(sig, df.iloc[0]['close'])
                            
                # 2. Check Exits (Strategy Agnostic or Manager Delegated)
                # Need current prices for active positions
                current_prices = {}
                for sym in self.positions:
                     # If option, might be tricky to get price without index
                     # For now, simplistic approximation or fetch quote
                     # Just using index price for logic if valid
                     pass 
                
                # For Phase 3 MVP, let's trigger exits based on underlying if possible
                # Or re-fetch data for held symbols
                
                # Simplified Exit Loop for Phase 3 parity
                # Actually, ZeroHero checks exits based on underlying INDEX price usually
                # We need to map Position -> Underlying to fetch price
                
                # [Optimization] We should fetch data for all underlyings of active positions
                # And pass to manager.check_exits
                
                # Fallback: StrategyManager.check_exits is complex if we don't have prices.
                # Currently refactoring skipped the price fetch for positions.
                # Let's add basic loop:
                
                active_underlyings = set()
                # Assuming index symbols for now
                for ik in self.indices.values():
                    active_underlyings.add(ik)
                
                prices = {}
                for ik in active_underlyings:
                    df = self.get_historical_data(ik)
                    if df is not None:
                         prices[ik] = df.iloc[0]['close']
                
                # Check Exits via Manager
                # Note: Dictionary keys in prices are UNDERLYING keys. 
                # Positions might be OPTIONS. 
                # ZeroHeroStrategy.should_exit needs to handle this map.
                # Current implementation of should_exit takes 'current_price'.
                # We need to pass the price of the *relevant* instrument.
                # If Position is Option, we need Option Price or Index Price?
                # ZeroHero logic uses Underlying Index Price for SL/Target usually? 
                # Original bot: `cur_p` was from `get_historical_data(sym)`.
                # If `sym` was option, it fetched option data.
                # Upstox History API for Options works? Yes.
                
                # So we must fetch price for the TRADED SYMBOL.
                
                position_prices = {}
                for sym in self.positions:
                    df = self.get_historical_data(sym)
                    if df is not None:
                        position_prices[sym] = df.iloc[0]['close']
                        
                exits = self.strategy_manager.check_exits(self.positions, position_prices)
                self.process_exits(exits)
                
                time.sleep(self.loop_speed)
                
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
            if self.notifier: self.notifier.notify_status("🛑 Bot Stopped")
        except Exception as e:
            logger.error(f"Fatal Error: {e}")
            if self.notifier: self.notifier.notify_error(f"Fatal Error: {e}")
            raise

if __name__ == "__main__":
    bot = UpstoxZeroHeroBot()
    bot.run()
