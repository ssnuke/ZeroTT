#!/usr/bin/env python3
"""
Backtest CLI Runner.

Usage:
    python run_backtest.py --symbol "NSE_INDEX|Nifty 50"
    python run_backtest.py --all
    python run_backtest.py --help
"""

import argparse
from datetime import datetime, timedelta
from typing import List
from utils.logger import setup_logging, get_logger
from utils.config_loader import load_config
from backtesting import BacktestEngine
from backtesting.report_generator import ReportGenerator

# Setup logging
setup_logging()
logger = get_logger(__name__)


def run_single_backtest(symbol: str, start_date: str, end_date: str, generate_reports: bool = True):
    """Run backtest for a single symbol."""
    print(f"\n🚀 Starting backtest for {symbol}...")
    
    engine = BacktestEngine(symbol, start_date, end_date)
    results = engine.run()
    
    if not results['metrics']:
        print(f"❌ No trades generated for {symbol}")
        return
    
    # Generate reports
    if generate_reports:
        reporter = ReportGenerator()
        
        # Console output
        reporter.generate_console_report(
            symbol, start_date, end_date, results['metrics']
        )
        
        # CSV Export
        csv_path = reporter.export_to_csv(
            symbol, results['trades'], results['metrics']
        )
        
        # Markdown Report
        md_path = reporter.generate_markdown_report(
            symbol, start_date, end_date, results['metrics'], results['trades']
        )
        
        print(f"✅ Reports generated:")
        print(f"   - CSV: {csv_path}")
        print(f"   - Report: {md_path}")


def main():
    parser = argparse.ArgumentParser(description="Upstox Bot Backtester")
    
    parser.add_argument(
        "--symbol", 
        type=str, 
        help="Instrument symbol (e.g., 'NSE_INDEX|Nifty 50')"
    )
    
    parser.add_argument(
        "--all", 
        action="store_true", 
        help="Run backtest for all configured symbols"
    )
    
    parser.add_argument(
        "--days", 
        type=int, 
        default=30, 
        help="Number of days to backtest (default: 30)"
    )
    
    parser.add_argument(
        "--start", 
        type=str, 
        help="Start date (YYYY-MM-DD)"
    )
    
    parser.add_argument(
        "--end", 
        type=str, 
        help="End date (YYYY-MM-DD)"
    )
    
    args = parser.parse_args()
    
    # Load config to get symbols if needed
    config = load_config()
    
    # Determine date range
    end_date = args.end if args.end else datetime.now().strftime("%Y-%m-%d")
    
    if args.start:
        start_date = args.start
    else:
        start_dt = datetime.strptime(end_date, "%Y-%m-%d") - timedelta(days=args.days)
        start_date = start_dt.strftime("%Y-%m-%d")
    
    # Run backtests
    if args.all:
        from backtesting.data_loader import HistoricalDataLoader
        loader = HistoricalDataLoader()
        symbols = loader.get_available_symbols()
        
        print(f"Running backtests for {len(symbols)} symbols...")
        for symbol in symbols:
            try:
                run_single_backtest(symbol, start_date, end_date)
            except Exception as e:
                logger.error(f"Failed to backtest {symbol}: {e}")
                
    elif args.symbol:
        run_single_backtest(args.symbol, start_date, end_date)
        
    else:
        # Default behavior: Backtest NIFTY 50 if available, else warn
        default_symbol = "NSE_INDEX|Nifty 50"
        print("No symbol specified. Running default test for Nifty 50...")
        run_single_backtest(default_symbol, start_date, end_date)


if __name__ == "__main__":
    main()
