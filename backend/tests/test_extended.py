#!/usr/bin/env python3
"""
Extended infrastructure testing script.

Tests additional scenarios and edge cases for Phase 1 components.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_config_environment_override():
    """Test configuration with environment variable overrides."""
    print("✓ Testing configuration environment overrides...")
    import os
    from utils.config_loader import load_config

    # Set environment variable
    os.environ['RISK_PER_TRADE_PCT'] = '3.5'
    os.environ['LOG_LEVEL'] = 'DEBUG'

    config = load_config()

    # Verify override worked
    assert config.risk.risk_per_trade_pct == 3.5
    assert config.logging.log_level == 'DEBUG'

    # Clean up
    del os.environ['RISK_PER_TRADE_PCT']
    del os.environ['LOG_LEVEL']

    print("  ✓ Environment overrides working")
    print(f"    - Risk per trade overridden to: 3.5%")
    print(f"    - Log level overridden to: DEBUG")


def test_database_queries():
    """Test database query operations."""
    print("✓ Testing database queries...")
    from database import DatabaseManager, Trade, Position, Signal
    from database.models import TradeSide, TradeStatus, SignalType, PositionStatus

    db = DatabaseManager()

    # Create multiple trades
    with db.session() as session:
        for i in range(5):
            trade = Trade(
                symbol="NIFTY" if i % 2 == 0 else "BANKNIFTY",
                side=TradeSide.BUY if i % 2 == 0 else TradeSide.SELL,
                entry_price=21500.0 + (i * 100),
                exit_price=21600.0 + (i * 100),
                quantity=50,
                pnl=5000.0 - (i * 500),
                strategy="zero_hero",
                status=TradeStatus.EXECUTED
            )
            session.add(trade)

    # Query trades
    nifty_trades = db.get_trades(symbol="NIFTY")
    all_trades = db.get_trades(limit=10)

    print("  ✓ Database queries working")
    print(f"    - NIFTY trades: {len(nifty_trades)}")
    print(f"    - Total trades: {len(all_trades)}")

    # Test position tracking
    with db.session() as session:
        position = Position(
            symbol="NIFTY",
            side=TradeSide.BUY,
            entry_price=21500.0,
            current_price=21550.0,
            quantity=50,
            stop_loss=21375.0,
            status=PositionStatus.OPEN
        )
        session.add(position)

    open_positions = db.get_open_positions()
    print(f"    - Open positions: {len(open_positions)}")

    if open_positions:
        pos = open_positions[0]
        print(f"    - Position P&L: ₹{pos.calculate_pnl()}")

    # Test signal tracking
    signal = Signal(
        symbol="NIFTY",
        signal_type=SignalType.BREAKOUT,
        side=TradeSide.BUY,
        price=21500.0,
        strength=0.85,
        indicators={'rsi': 65, 'vwap': 21480},
        executed=True,
        strategy="zero_hero"
    )
    db.save_signal(signal)

    stats = db.get_statistics()
    print(f"    - Total signals: {stats['total_signals']}")
    print(f"    - Executed signals: {stats['executed_signals']}")

    db.close()


def test_circuit_breaker_recovery():
    """Test circuit breaker recovery mechanism."""
    print("✓ Testing circuit breaker recovery...")
    from utils.error_handler import CircuitBreaker
    import time

    breaker = CircuitBreaker(failure_threshold=3, timeout=2, name="test_breaker")

    call_count = 0

    @breaker
    def sometimes_failing_function():
        nonlocal call_count
        call_count += 1
        if call_count <= 3:
            raise Exception("Simulated failure")
        return "Success"

    # Trigger failures to open circuit
    for _ in range(3):
        try:
            sometimes_failing_function()
        except Exception:
            pass

    state = breaker.get_state()
    assert state['state'] == 'open', "Circuit should be open"
    print(f"    - Circuit opened after {state['failure_count']} failures")

    # Wait for timeout
    print(f"    - Waiting {breaker.timeout}s for recovery timeout...")
    time.sleep(breaker.timeout + 0.5)

    # Should enter half-open and succeed
    result = sometimes_failing_function()
    assert result == "Success"

    state = breaker.get_state()
    assert state['state'] == 'closed', "Circuit should be closed after recovery"
    print("  ✓ Circuit breaker recovery working")


def test_logging_context():
    """Test logging with trading context."""
    print("✓ Testing logging with context...")
    from utils.logger import get_logger

    # Logger with context
    logger = get_logger(__name__, context={'strategy': 'zero_hero', 'capital': 50000})

    logger.info("Trade signal detected", extra={
        'symbol': 'NIFTY',
        'action': 'BUY',
        'price': 21500
    })

    logger.warning("Stop loss triggered", extra={
        'symbol': 'BANKNIFTY',
        'action': 'SELL',
        'price': 47800,
        'pnl': -1250
    })

    print("  ✓ Contextual logging working")


def test_config_validation():
    """Test configuration validation."""
    print("✓ Testing configuration validation...")
    from utils.config_loader import TradingConfig, RiskConfig
    from pydantic import ValidationError

    # Valid config
    valid_config = TradingConfig(
        paper_trading=True,
        initial_capital=50000.0,
        power_hour_start="14:15"
    )
    assert valid_config.paper_trading is True

    # Invalid time format should raise error
    try:
        TradingConfig(
            power_hour_start="25:00"  # Invalid hour
        )
        assert False, "Should have raised validation error"
    except ValidationError:
        pass

    # Risk validation
    risk_config = RiskConfig(risk_per_trade_pct=2.0)
    assert risk_config.risk_per_trade_pct == 2.0

    # Test bounds
    try:
        RiskConfig(risk_per_trade_pct=15.0)  # Above max
        assert False, "Should have raised validation error"
    except ValidationError:
        pass

    print("  ✓ Configuration validation working")


def test_database_backup():
    """Test database backup functionality."""
    print("✓ Testing database backup...")
    from database import DatabaseManager
    from pathlib import Path

    db = DatabaseManager()

    # Create backup
    backup_file = db.backup_database(backup_dir="backups")

    if backup_file:
        assert Path(backup_file).exists()
        print(f"  ✓ Database backup created: {Path(backup_file).name}")
    else:
        print("  ⚠ Backup only supported for SQLite")

    db.close()


def test_retry_with_different_exceptions():
    """Test retry decorator with different exception types."""
    print("✓ Testing retry with exception filtering...")
    from utils.retry_decorator import retry_with_backoff

    attempt_count = 0

    # Only retry on ValueError
    @retry_with_backoff(
        max_attempts=3,
        base_delay=0.1,
        exceptions=(ValueError,)
    )
    def selective_retry():
        nonlocal attempt_count
        attempt_count += 1
        if attempt_count < 2:
            raise ValueError("Retryable error")
        return "Success"

    result = selective_retry()
    assert result == "Success"
    assert attempt_count == 2

    # Test non-retryable exception
    @retry_with_backoff(
        max_attempts=3,
        exceptions=(ValueError,)
    )
    def non_retryable():
        raise TypeError("Non-retryable error")

    try:
        non_retryable()
        assert False, "Should have raised TypeError"
    except TypeError:
        pass

    print("  ✓ Selective retry working")


def main():
    """Run extended tests."""
    print("\n" + "="*60)
    print("Extended Phase 1 Infrastructure Testing")
    print("="*60 + "\n")

    try:
        test_config_environment_override()
        test_database_queries()
        test_circuit_breaker_recovery()
        test_logging_context()
        test_config_validation()
        test_database_backup()
        test_retry_with_different_exceptions()

        print("\n" + "="*60)
        print("✅ All extended tests passed!")
        print("="*60 + "\n")

        print("📊 Summary:")
        print("  - Configuration: Environment overrides, validation ✅")
        print("  - Database: Queries, positions, signals, backup ✅")
        print("  - Circuit Breaker: Failure detection, recovery ✅")
        print("  - Logging: Contextual logging ✅")
        print("  - Retry: Selective exception handling ✅")

        return 0

    except Exception as e:
        print(f"\n❌ Extended tests failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
