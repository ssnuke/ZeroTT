"""
Central Notification Manager.

Dispatches notifications to all enabled channels (Telegram, Email, etc.).
"""

from typing import Dict, Any, Optional
from utils.logger import get_logger
from .telegram_bot import TelegramBotNotifier

logger = get_logger(__name__)


class NotificationManager:
    """Manages multi-channel notifications."""
    
    def __init__(self):
        """Initialize notification channels."""
        self.telegram = TelegramBotNotifier()
        # Email notifier will be added later
        
    def notify_trade(self, trade_data: Dict[str, Any]) -> None:
        """
        Send trade notification to all channels.
        
        Args:
            trade_data: Dictionary with trade details
        """
        try:
            # Telegram
            self.telegram.send_trade_alert(trade_data)
            
            # Log successful dispatch
            logger.debug("Trade notification dispatched")
            
        except Exception as e:
            logger.error(f"Error dispatching trade notification: {e}")

    def notify_error(self, error_message: str) -> None:
        """
        Send error alert to all channels.
        
        Args:
            error_message: Error description
        """
        try:
            self.telegram.send_error_alert(error_message)
            logger.debug("Error notification dispatched")
        except Exception as e:
            logger.error(f"Error dispatching error notification: {e}")
            
    def notify_status(self, message: str) -> None:
        """
        Send general status update.
        
        Args:
            message: Status message
        """
        try:
            self.telegram.send_message(message)
        except Exception as e:
            logger.error(f"Error dispatching status notification: {e}")
            
    def notify_pnl(self, daily_pnl: float, capital: float) -> None:
        """
        Send daily P&L summary.
        
        Args:
            daily_pnl: Daily Profit/Loss amount
            capital: Current total capital
        """
        emoji = "💰" if daily_pnl >= 0 else "📉"
        msg = (
            f"{emoji} *DAILY SUMMARY*\n\n"
            f"P&L: ₹{daily_pnl:.2f}\n"
            f"Capital: ₹{capital:.2f}"
        )
        self.notify_status(msg)
