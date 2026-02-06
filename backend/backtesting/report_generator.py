"""
Backtest report generator.

Generates comprehensive reports from backtest results including
console output, CSV exports, and database storage.
"""

import pandas as pd
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional
from utils.logger import get_logger
from .metrics import BacktestMetrics

logger = get_logger(__name__)


class ReportGenerator:
    """Generate backtest reports in various formats."""
    
    def __init__(self, output_dir: str = "backtest_results"):
        """
        Initialize report generator.
        
        Args:
            output_dir: Directory to save reports
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
    
    def generate_console_report(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        metrics: BacktestMetrics
    ):
        """
        Print backtest results to console.
        
        Args:
            symbol: Instrument symbol
            start_date: Backtest start date
            end_date: Backtest end date
            metrics: Calculated metrics
        """
        print("\n" + "=" * 70)
        print(f"BACKTEST RESULTS: {symbol}")
        print(f"Period: {start_date} to {end_date}")
        print("=" * 70)
        
        # Return metrics
        print("\n📈 RETURN METRICS")
        print("-" * 70)
        print(f"  Total Return:        {metrics.total_return_pct:>10.2f}%")
        print(f"  Annualized Return:   {metrics.annualized_return_pct:>10.2f}%")
        print(f"  Starting Capital:    ₹{metrics.starting_capital:>10,.2f}")
        print(f"  Ending Capital:      ₹{metrics.ending_capital:>10,.2f}")
        print(f"  Peak Capital:        ₹{metrics.peak_capital:>10,.2f}")
        
        # Risk metrics
        print("\n⚠️  RISK METRICS")
        print("-" * 70)
        print(f"  Sharpe Ratio:        {metrics.sharpe_ratio:>10.2f}")
        print(f"  Max Drawdown:        {metrics.max_drawdown_pct:>10.2f}%")
        print(f"  Max DD Duration:     {metrics.max_drawdown_duration_days:>10} days")
        
        # Trade statistics
        print("\n📊 TRADE STATISTICS")
        print("-" * 70)
        print(f"  Total Trades:        {metrics.total_trades:>10}")
        print(f"  Winning Trades:      {metrics.winning_trades:>10}")
        print(f"  Losing Trades:       {metrics.losing_trades:>10}")
        print(f"  Win Rate:            {metrics.win_rate_pct:>10.2f}%")
        
        # P&L metrics
        print("\n💰 P&L METRICS")
        print("-" * 70)
        print(f"  Average Win:         {metrics.avg_win_pct:>10.2f}%")
        print(f"  Average Loss:        {metrics.avg_loss_pct:>10.2f}%")
        print(f"  Largest Win:         {metrics.largest_win_pct:>10.2f}%")
        print(f"  Largest Loss:        {metrics.largest_loss_pct:>10.2f}%")
        print(f"  Profit Factor:       {metrics.profit_factor:>10.2f}")
        print(f"  Expectancy:          {metrics.expectancy_pct:>10.2f}%")
        
        # Duration
        print("\n⏱️  DURATION METRICS")
        print("-" * 70)
        print(f"  Avg Trade Duration:  {metrics.avg_trade_duration_minutes:>10.2f} minutes")
        
        print("=" * 70 + "\n")
    
    def export_to_csv(
        self,
        symbol: str,
        trades_df: pd.DataFrame,
        metrics: BacktestMetrics
    ) -> str:
        """
        Export backtest results to CSV.
        
        Args:
            symbol: Instrument symbol
            trades_df: DataFrame with all trades
            metrics: Calculated metrics
            
        Returns:
            Path to saved CSV file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"backtest_{symbol.replace('|', '_')}_{timestamp}.csv"
        filepath = self.output_dir / filename
        
        # Add metrics as first row
        metrics_row = pd.DataFrame([{
            'entry_time': 'METRICS',
            'total_return_pct': metrics.total_return_pct,
            'sharpe_ratio': metrics.sharpe_ratio,
            'max_drawdown_pct': metrics.max_drawdown_pct,
            'win_rate_pct': metrics.win_rate_pct,
            'total_trades': metrics.total_trades,
            'profit_factor': metrics.profit_factor
        }])
        
        # Combine with trades
        output_df = pd.concat([metrics_row, trades_df], ignore_index=True)
        
        # Save to CSV
        output_df.to_csv(filepath, index=False)
        
        logger.info(f"Backtest results exported to {filepath}")
        return str(filepath)
    
    def generate_markdown_report(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        metrics: BacktestMetrics,
        trades_df: pd.DataFrame
    ) -> str:
        """
        Generate markdown report.
        
        Args:
            symbol: Instrument symbol
            start_date: Backtest start date
            end_date: Backtest end date
            metrics: Calculated metrics
            trades_df: DataFrame with all trades
            
        Returns:
            Path to saved markdown file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"backtest_{symbol.replace('|', '_')}_{timestamp}.md"
        filepath = self.output_dir / filename
        
        # Generate markdown content
        content = f"""# Backtest Report: {symbol}

**Period**: {start_date} to {end_date}  
**Generated**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---

## 📈 Return Metrics

| Metric | Value |
|--------|-------|
| Total Return | {metrics.total_return_pct:.2f}% |
| Annualized Return | {metrics.annualized_return_pct:.2f}% |
| Starting Capital | ₹{metrics.starting_capital:,.2f} |
| Ending Capital | ₹{metrics.ending_capital:,.2f} |
| Peak Capital | ₹{metrics.peak_capital:,.2f} |

---

## ⚠️ Risk Metrics

| Metric | Value |
|--------|-------|
| Sharpe Ratio | {metrics.sharpe_ratio:.2f} |
| Max Drawdown | {metrics.max_drawdown_pct:.2f}% |
| Max DD Duration | {metrics.max_drawdown_duration_days} days |

---

## 📊 Trade Statistics

| Metric | Value |
|--------|-------|
| Total Trades | {metrics.total_trades} |
| Winning Trades | {metrics.winning_trades} |
| Losing Trades | {metrics.losing_trades} |
| Win Rate | {metrics.win_rate_pct:.2f}% |

---

## 💰 P&L Metrics

| Metric | Value |
|--------|-------|
| Average Win | {metrics.avg_win_pct:.2f}% |
| Average Loss | {metrics.avg_loss_pct:.2f}% |
| Largest Win | {metrics.largest_win_pct:.2f}% |
| Largest Loss | {metrics.largest_loss_pct:.2f}% |
| Profit Factor | {metrics.profit_factor:.2f} |
| Expectancy | {metrics.expectancy_pct:.2f}% |

---

## ⏱️ Duration Metrics

| Metric | Value |
|--------|-------|
| Avg Trade Duration | {metrics.avg_trade_duration_minutes:.2f} minutes |

---

## 📋 Trade Log

### Top 10 Winning Trades

{self._format_trades_table(trades_df.nlargest(10, 'pnl_pct') if not trades_df.empty and 'pnl_pct' in trades_df.columns else pd.DataFrame())}

### Top 10 Losing Trades

{self._format_trades_table(trades_df.nsmallest(10, 'pnl_pct') if not trades_df.empty and 'pnl_pct' in trades_df.columns else pd.DataFrame())}

---

## 📊 Summary

- **Strategy Performance**: {"✅ Profitable" if metrics.total_return_pct > 0 else "❌ Unprofitable"}
- **Risk-Adjusted Return**: {"✅ Good" if metrics.sharpe_ratio > 1 else "⚠️ Needs Improvement"}
- **Consistency**: {"✅ Consistent" if metrics.win_rate_pct > 50 else "⚠️ Inconsistent"}
"""
        
        # Write to file
        with open(filepath, 'w') as f:
            f.write(content)
        
        logger.info(f"Markdown report generated: {filepath}")
        return str(filepath)
    
    def _format_trades_table(self, trades_df: pd.DataFrame) -> str:
        """Format trades as markdown table."""
        if trades_df.empty:
            return "*No trades*"
        
        table = "| Entry Time | Side | Entry | Exit | P&L % | Reason |\n"
        table += "|------------|------|-------|------|-------|--------|\n"
        
        for _, trade in trades_df.iterrows():
            entry_time = trade['entry_time'].strftime("%Y-%m-%d %H:%M") if pd.notna(trade['entry_time']) else "N/A"
            table += f"| {entry_time} | {trade['side']} | {trade['entry_price']:.2f} | {trade['exit_price']:.2f} | {trade['pnl_pct']:.2f}% | {trade['exit_reason']} |\n"
        
        return table
