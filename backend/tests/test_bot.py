#!/usr/bin/env python3
"""
Test script for refactored bot.

This script tests the bot initialization and basic functionality
without actually running the trading loop.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_bot_initialization():
    """Test that the bot initializes correctly."""
    print("✓ Testing bot initialization...")

    from bot import UpstoxZeroHeroBot

    try:
        bot = UpstoxZeroHeroBot()
        print("  ✓ Bot initialized successfully")

        # Check configuration loaded
        assert bot.config is not None, "Config not loaded"
        print(f"    - Paper trading: {bot.paper_trading}")
        print(f"    - Initial capital: ₹{bot.total_capital}")
        print(f"    - Risk per trade: {bot.config.risk.risk_per_trade_pct}%")
        print(f"    - Loop speed: {bot.loop_speed}s")

        # Check database initialized
        assert bot.db is not None, "Database not initialized"
        print("    - Database initialized")

        # Check indices loaded from config
        assert len(bot.indices) > 0, "No indices loaded"
        print(f"    - Indices loaded: {len(bot.indices)}")

        # Check momentum stocks loaded
        print(f"    - Momentum stocks: {len(bot.momentum_stocks)}")

        # Check circuit breaker
        assert bot.circuit_breaker is not None, "Circuit breaker not initialized"
        print("    - Circuit breaker initialized")

        # Cleanup
        bot._cleanup()
        print("  ✓ Bot cleanup successful")

        return True

    except Exception as e:
        print(f"  ❌ Bot initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_configuration():
    """Test configuration loading."""
    print("\n✓ Testing configuration...")

    from utils.config_loader import load_config

    try:
        config = load_config()

        # Check bot config
        assert hasattr(config.trading, 'bot'), "Bot config not found"
        assert config.trading.bot.get('loop_speed') == 5, "Loop speed not correct"
        assert config.trading.bot.get('hyper_mode') is True, "Hyper mode not enabled"
        print("  ✓ Bot configuration loaded")

        # Check momentum stocks
        assert hasattr(config.trading, 'momentum_stocks'), "Momentum stocks config not found"
        assert config.trading.momentum_stocks.get('enabled') is True, "Momentum stocks not enabled"
        print(f"    - Momentum stocks configured: {len(config.trading.momentum_stocks.get('stocks', []))}")

        # Check symbol names
        assert hasattr(config.symbols, 'symbol_names'), "Symbol names not found"
        print(f"    - Symbol names configured: {len(config.symbols.symbol_names or {})}")

        return True

    except Exception as e:
        print(f"  ❌ Configuration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_database_operations():
    """Test database operations."""
    print("\n✓ Testing database operations...")

    from database import DatabaseManager, Trade, Position
    from database.models import TradeSide, TradeStatus, PositionStatus

    try:
        db = DatabaseManager()

        # Test trade creation
        with db.session() as session:
            trade = Trade(
                symbol="TEST_SYMBOL",
                side=TradeSide.BUY,
                entry_price=100.0,
                quantity=50,
                strategy="zero_hero",
                status=TradeStatus.PENDING,
                reason="Test trade"
            )
            session.add(trade)

        print("  ✓ Trade saved to database")

        # Test position creation
        with db.session() as session:
            position = Position(
                symbol="TEST_SYMBOL",
                side=TradeSide.BUY,
                entry_price=100.0,
                current_price=100.0,
                quantity=50,
                stop_loss=75.0,
                status=PositionStatus.OPEN,
                notes="Test position"
            )
            session.add(position)

        print("  ✓ Position saved to database")

        # Test retrieval
        open_positions = db.get_open_positions()
        print(f"    - Open positions: {len(open_positions)}")

        # Cleanup test data
        with db.session() as session:
            session.query(Trade).filter_by(symbol="TEST_SYMBOL").delete()
            session.query(Position).filter_by(symbol="TEST_SYMBOL").delete()

        db.close()
        print("  ✓ Database operations successful")

        return True

    except Exception as e:
        print(f"  ❌ Database test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("Refactored Bot Testing")
    print("="*60 + "\n")

    results = []

    results.append(("Configuration", test_configuration()))
    results.append(("Database Operations", test_database_operations()))
    results.append(("Bot Initialization", test_bot_initialization()))

    print("\n" + "="*60)
    print("Test Results")
    print("="*60)

    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name}: {status}")

    all_passed = all(result for _, result in results)

    if all_passed:
        print("\n✅ All tests passed! Bot is ready to run.")
        print("\nTo start the bot:")
        print("  python3 bot.py")
    else:
        print("\n❌ Some tests failed. Please review the errors above.")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
