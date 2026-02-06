"""
Telegram Bot Integration for Trading Notifications.

Sends real-time alerts to a Telegram chat.
"""

import os
import requests
import threading
from typing import Optional
from utils.logger import get_logger

logger = get_logger(__name__)


class TelegramBotNotifier:
    """Sends notifications via Telegram."""
    
    def __init__(self):
        """Initialize Telegram notifier."""
        self.token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID")
        self.enabled = False
        
        if self.token and self.chat_id:
            self.enabled = True
            logger.info("Telegram notification system ready")
            self.send_message("🤖 ZeroHero Bot: Notification system online")
        else:
            logger.warning("Telegram credentials not found. Notifications disabled.")
            
    def send_message(self, message: str) -> bool:
        """
        Send a text message to the configured chat.
        
        Args:
            message: Text to send
            
        Returns:
            True if successful, False otherwise
        """
        if not self.enabled:
            return False
            
        # Run in separate thread to avoid blocking the trading loop
        threading.Thread(target=self._send_request, args=(message,), daemon=True).start()
        return True
        
    def _send_request(self, message: str) -> None:
        """Internal method to send HTTP request."""
        try:
            url = f"https://api.telegram.org/bot{self.token}/sendMessage"
            payload = {
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": "Markdown"
            }
            
            response = requests.post(url, json=payload, timeout=5)
            if response.status_code != 200:
                logger.error(
                    f"Failed to send Telegram message: {response.text}",
                    extra={'status': response.status_code}
                )
        except Exception as e:
            logger.error(f"Telegram connection error: {e}")

    def send_trade_alert(self, trade_data: dict) -> None:
        """
        Send a formatted trade alert.
        
        Args:
            trade_data: Dictionary containing trade details
        """
        if not self.enabled:
            return
            
        emoji = "🟢" if trade_data.get('side') == 'BUY' else "🔴"
        
        msg = (
            f"{emoji} *TRADE EXECUTED*\n\n"
            f"Symbol: `{trade_data.get('symbol')}`\n"
            f"Side: *{trade_data.get('side')}*\n"
            f"Price: ₹{trade_data.get('price')}\n"
            f"Qty: {trade_data.get('quantity')}\n"
            f"Strategy: {trade_data.get('strategy', 'ZeroHero')}\n"
            f"Time: {trade_data.get('time', '')}"
        )
        
        self.send_message(msg)

    def send_error_alert(self, error_msg: str) -> None:
        """Send a critical error alert."""
        if not self.enabled:
            return
            
        msg = f"⚠️ *CRITICAL ERROR*\n\n`{error_msg}`"
        self.send_message(msg)
