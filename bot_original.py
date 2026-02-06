import os
import time
import json
import pandas as pd
from datetime import datetime, timedelta
import upstox_client
from upstox_client.rest import ApiException
from dotenv import load_dotenv

# Load credentials from .env
load_dotenv()

class UpstoxZeroHeroBot:
    def __init__(self):
        self.api_key = os.getenv("UPSTOX_API_KEY")
        self.api_secret = os.getenv("UPSTOX_API_SECRET")
        self.redirect_uri = os.getenv("UPSTOX_REDIRECT_URI")
        self.access_token = os.getenv("UPSTOX_ACCESS_TOKEN")
        self.paper_trading = os.getenv("PAPER_TRADING", "True") == "True"
        
        self.configuration = upstox_client.Configuration()
        self.configuration.access_token = self.access_token
        self.option_chain_api = upstox_client.OptionsApi(upstox_client.ApiClient(self.configuration))
        
        # HYPER-GROWTH CONFIG (15x TARGET)
        self.hyper_mode = True
        self.rsi_buy_threshold = 51 if self.hyper_mode else 55
        self.rsi_sell_threshold = 49 if self.hyper_mode else 45
        self.gamma_multiplier = 1.6 if self.hyper_mode else 2.5
        self.loop_speed = 5 # Rapid 5s scanning for hyper scaling
        
        # Dynamic Capital Scaling
        self.total_capital = 5000 
        self.used_capital = 0
        self.risk_per_trade_pct = 0.40 # 40% of TOTAL account per trade for exponential growth
        
        self.indices = {
            "MIDCAP": "NSE_INDEX|NIFTY MID SELECT",
            "FINNIFTY": "NSE_INDEX|Nifty Fin Service",
            "BANKNIFTY": "NSE_INDEX|Nifty Bank",
            "NIFTY": "NSE_INDEX|Nifty 50",
            "SENSEX": "BSE_INDEX|SENSEX"
        }
        
        self.interval = "1minute"
        self.trade_start_time = "10:00" 
        self.trade_end_time = "15:20"
        self.force_exit_time = "15:26"
        
        self.option_rr_targets = [1, 2, 5, 10, 50, 100] # Targetting massive Zero Hero moves
        self.stock_tp_targets = [0.01, 0.02, 0.03, 0.05, 0.10] 
        
        self.api_instance = upstox_client.HistoryApi(upstox_client.ApiClient(self.configuration))
        self.order_instance = upstox_client.OrderApi(upstox_client.ApiClient(self.configuration))
        
        self.positions = {}
        self.sl_percentage = 0.25 # Tight SL to protect compounding engine
        self.trade_history = []
        
        self.momentum_stocks = ["NSE_EQ|INE101A01026", "NSE_EQ|INE752E01010", "NSE_EQ|INE002A01018", "NSE_EQ|INE081A01020", "NSE_EQ|INE018A01030"]
        self.symbol_names = {
            "NSE_EQ|INE101A01026": "M&M", "NSE_EQ|INE752E01010": "POWERGRID", "NSE_EQ|INE002A01018": "RELIANCE",
            "NSE_EQ|INE081A01020": "TATASTEEL", "NSE_EQ|INE018A01030": "L&T",
            "NSE_INDEX|Nifty 50": "NIFTY 50", "NSE_INDEX|Nifty Bank": "BANKNIFTY",
            "NSE_INDEX|Nifty Fin Service": "FINNIFTY", "NSE_INDEX|NIFTY MID SELECT": "MIDCAP",
            "BSE_INDEX|SENSEX": "SENSEX"
        }

    def get_historical_data(self, instrument_key):
        try:
            api_response = self.api_instance.get_intra_day_candle_data(instrument_key, self.interval, api_version='2.0')
            if not api_response.data or not api_response.data.candles: return None
            df = pd.DataFrame(api_response.data.candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'oi'])
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            return self.add_technical_indicators(df)
        except Exception: return None

    def add_technical_indicators(self, df):
        if df is None or df.empty: return df
        df = df.sort_values('timestamp')
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        df['rsi'] = 100 - (100 / (1 + (gain / loss)))
        df['vwap'] = (df['close'] * df['volume']).cumsum() / df['volume'].cumsum()
        return df.sort_values('timestamp', ascending=False)

    def resample_data(self, df, timeframe):
        if df is None or df.empty: return None
        temp_df = df.copy().set_index('timestamp').sort_index()
        res = temp_df.resample(timeframe).agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum', 'oi': 'last'}).dropna().reset_index()
        return self.add_technical_indicators(res)

    def check_signal_for_tf(self, df, timeframe):
        st = datetime.strptime("09:15", "%H:%M").time()
        et = datetime.strptime(self.trade_start_time, "%H:%M").time()
        m_data = df[(df['timestamp'].dt.time >= st) & (df['timestamp'].dt.time < et)]
        if m_data.empty: return None, 0, 0
        rh, rl = m_data['high'].max(), m_data['low'].min()
        if df.empty: return None, rh, rl
        cur = df.iloc[0] 
        if cur['close'] > rh: return "BUY", rh, rl
        elif cur['close'] < rl: return "SELL", rh, rl
        return None, rh, rl

    def analyze_patterns(self, df):
        if df is None or len(df) < 20: return None, None
        c, p = df.iloc[0], df.iloc[1]
        bull_e = c['close'] > p['open'] and p['close'] < p['open'] and c['open'] < p['close']
        bear_e = c['close'] < p['open'] and p['close'] > p['open'] and c['open'] > p['close']
        body = abs(c['close'] - c['open']); lw = min(c['open'], c['close']) - c['low']; uw = c['high'] - max(c['open'], c['close'])
        ham = lw > (1.5 * body) and uw < (1 * body) # Hyper Sensitive Hammer
        star = uw > (1.5 * body) and lw < (1 * body)
        rh, rl = df['high'].iloc[1:20].max(), df['low'].iloc[1:20].min()
        if (bull_e or ham or (abs(c['low']-rl)/rl < 0.002)) and c['close'] > p['high']: return "BUY", "PA_BULL"
        if (bear_e or star or (abs(c['high']-rh)/rh < 0.002)) and c['close'] < p['low']: return "SELL", "PA_BEAR"
        return None, None

    def detect_gamma_blast(self, df_5m):
        if df_5m is None or len(df_5m) < 10: return False
        c, rec = df_5m.iloc[0], df_5m.iloc[1:6]
        vol_check = c['volume'] > (rec['volume'].mean() * self.gamma_multiplier)
        range_check = abs(c['close'] - c['open']) > ((rec['high'] - rec['low']).mean() * 1.2)
        return vol_check and range_check

    def get_otm_option(self, side, spot_price, gamma_mode=False, symbol=None):
        try:
            exp_resp = self.option_chain_api.get_option_contracts(symbol, api_version='2.0')
            if not exp_resp.data: return None
            target_exp = sorted([exp.expiry_date for exp in exp_resp.data])[0]
            chain = self.option_chain_api.get_put_call_option_chain(symbol, target_exp, api_version='2.0')
            if not chain.data: return None
            buf = 100 if gamma_mode else 50 
            best = None; m_diff = float('inf')
            for d in chain.data:
                strike = float(d.strike_price)
                opt = d.call_options if side == "BUY" else d.put_options
                if opt:
                    diff = strike - spot_price if side == "BUY" else spot_price - strike
                    if diff >= buf and diff < m_diff: m_diff = diff; best = opt
            return {"instrument_key": best.instrument_key, "strike": best.strike_price} if best else None
        except Exception: return None

    def detect_breakout(self, df_1m, symbol, is_index=True):
        now_t = datetime.now().time()
        if now_t < datetime.strptime(self.trade_start_time, "%H:%M").time() or now_t > datetime.strptime(self.trade_end_time, "%H:%M").time(): return None
        df_5m = self.resample_data(df_1m, "5min")
        if df_5m is None or df_5m.empty: return None
        side, _, _ = self.check_signal_for_tf(df_5m, "5min")
        pa_sig, pa_type = self.analyze_patterns(df_5m)
        gamma = self.detect_gamma_blast(df_5m)
        cur_p, rsi, vwap = df_5m.iloc[0]['close'], df_5m.iloc[0]['rsi'], df_5m.iloc[0]['vwap']
        
        if gamma: # Pulse Entry
            if pa_sig: side = pa_sig
            elif rsi > 51: side = "BUY"
            elif rsi < 49: side = "SELL"
        
        sig = False; f_pa = pa_type or ("GAMMA" if gamma else "BREAKOUT")
        if side == "BUY" and (pa_sig == "BUY" or gamma) and rsi > self.rsi_buy_threshold: sig = True
        elif side == "SELL" and (pa_sig == "SELL" or gamma) and rsi < self.rsi_sell_threshold: sig = True
        
        if sig:
            if is_index:
                opt = self.get_otm_option(side, cur_p, gamma_mode=gamma, symbol=symbol)
                if opt: return {"side": side, "symbol": opt['instrument_key'], "price": cur_p, "reason": f_pa, "type": "OPTION"}
            else: return {"side": side, "symbol": symbol, "price": cur_p, "reason": f_pa, "type": "STOCK"}
        return None

    def execute_order(self, action, trade_price):
        side, sym, t_type = action["side"], action["symbol"], action["type"]
        
        # HYPER-GROWTH: Scalable Cap Utilization
        available_fund = self.total_capital - self.used_capital
        cap = self.total_capital * self.risk_per_trade_pct 
        
        # Scaling limits: Allow up to 3 trades if capital permits
        active_cnt = len(self.positions)
        if active_cnt >= 3: return False
        if cap > available_fund: cap = available_fund # Use remaining if less than 40%
        if cap < 500: return False # Minimum trade for F&O overhead
        
        qty = int(cap / (100 if t_type == "OPTION" else trade_price)) # Proxy qty
        if t_type == "OPTION": qty = 50 if "NIFTY" in sym else 15
        
        if self.paper_trading:
            sl = trade_price * (1 - self.sl_percentage) if side == "BUY" else trade_price * (1 + self.sl_percentage)
            print(f"🐉 [HYPER-GROWTH] {side} {sym} | Alloc: {cap:.0f}")
            self.positions[sym] = {"side": side, "symbol": sym, "entry": trade_price, "stop_loss": sl, "highest_mult": 0, "last_target": 0, "reason": action["reason"], "type": t_type, "qty": qty, "capital": cap}
            self.used_capital += cap; return True
        return False

    def check_and_exit_all(self):
        to_remove = []; now = datetime.now()
        force = now.time() >= datetime.strptime(self.force_exit_time, "%H:%M").time()
        for sym, pos in self.positions.items():
            df = self.get_historical_data(sym)
            if (df is None or df.empty) and not force: continue
            cur_p = df.iloc[0]['close'] if df is not None else pos["entry"]
            e, sl, side = pos["entry"], pos["stop_loss"], pos["side"]
            m = cur_p / e if pos["type"] == "OPTION" else 1.0 + ((cur_p - e)/e if side == "BUY" else (e - cur_p)/e)
            exit_f, r = False, ""
            if force: exit_f, r = True, "HYPER EXIT"
            elif (side == "BUY" and cur_p <= sl) or (side == "SELL" and cur_p >= sl): exit_f, r = True, "SL PROTECT"
            
            if pos["type"] == "OPTION":
                for t in self.option_rr_targets:
                    if m >= t and t > pos["highest_mult"]:
                        pos["highest_mult"] = t; new_sl = e * 1.05 if t == 1 else e * (t * 0.85) # Aggressive Lock
                        pos["stop_loss"] = max(sl, new_sl)
            else:
                for t in self.stock_tp_targets:
                    if (m - 1.0) >= t and t > pos["last_target"]:
                        pos["last_target"] = t; n_sl = (e + e*t*0.7) if side == "BUY" else (e - e*t*0.7)
                        pos["stop_loss"] = n_sl if side == "BUY" else min(sl, n_sl)
            
            if exit_f:
                pnl = (cur_p - e) * pos["qty"] if side == "BUY" else (e - cur_p) * pos["qty"]
                self.trade_history.append({
                    "time": now.strftime("%Y-%m-%d %H:%M:%S"),
                    "symbol": sym, 
                    "type": pos["type"],
                    "qty": pos["qty"],
                    "entry": round(e, 2),
                    "exit": round(cur_p, 2),
                    "pnl": round(pnl, 2), 
                    "reason": r
                })
                self.used_capital -= pos["capital"]; self.total_capital += pnl # COMPOUNDING MOTHERLOAD
                to_remove.append(sym)
                self.save_trade_history()
        for s in to_remove: del self.positions[s]

    def save_trade_history(self):
        if not self.trade_history: return
        df = pd.DataFrame(self.trade_history)
        df.to_csv("trade_history.csv", index=False)
        print("📁 [LOG] Trade history exported to trade_history.csv")

    def display_dashboard(self):
        os.system('cls' if os.name == 'nt' else 'clear')
        print("="*75); print(f"🐉 COMPOUNDING MONSTER | Growth: {self.total_capital:.0f} | Target: 80,000"); print("="*75)
        if self.positions:
            print(f"{'NAME':<15} {'TYPE':<8} {'ENTRY':<10} {'SL':<10} {'PL'}")
            for s, p in self.positions.items():
                name = self.symbol_names.get(s, s.split('|')[-1][:15])
                pl = f"{p['highest_mult']}x" if p['type'] == "OPTION" else f"{(p['last_target']*100):.1f}%"
                print(f"{name:<15} {p['type']:<8} {p['entry']:<10.2f} {p['stop_loss']:<10.2f} {pl}")
        else:
            for ik in list(self.indices.values())[:3]:
                df = self.get_historical_data(ik); 
                if df is not None:
                    cur = df.iloc[0]; d5 = self.resample_data(df, "5min"); s, _, _ = self.check_signal_for_tf(d5, "5min") if d5 is not None else (None,0,0)
                    print(f"⚪ {self.symbol_names.get(ik):<12} | {cur['close']:.2f} | RSI: {cur['rsi']:.0f} | {'SCANNING' if not s else s}")
        print("-" * 75); total_pnl = sum([t['pnl'] for t in self.trade_history])
        print(f"💰 PERIOD P&L: {total_pnl:.2f} | Open: {len(self.positions)} | Closed: {len(self.trade_history)}"); print("="*75)

    def run(self):
        while True:
            t = datetime.now()
            if t.hour < 9 or (t.hour == 15 and t.minute > 40) or t.hour > 15:
                time.sleep(60); continue
            self.display_dashboard()
            for ik in self.indices.values():
                if any(p['symbol'] == ik or ik in p['symbol'] for p in self.positions.values()): continue
                df = self.get_historical_data(ik)
                if df is not None:
                    act = self.detect_breakout(df, ik, True)
                    if act: self.execute_order(act, df.iloc[0]['close'])
            for stk in self.momentum_stocks:
                if stk in self.positions: continue
                df_s = self.get_historical_data(stk)
                if df_s is not None:
                    act = self.detect_breakout(df_s, stk, False)
                    if act: self.execute_order(act, df_s.iloc[0]['close'])
            self.check_and_exit_all(); time.sleep(self.loop_speed)

if __name__ == "__main__":
    bot = UpstoxZeroHeroBot(); bot.run()
