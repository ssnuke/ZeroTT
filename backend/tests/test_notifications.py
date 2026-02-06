import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import unittest
from unittest.mock import patch, MagicMock
from notifications.telegram_bot import TelegramBotNotifier
from notifications.notification_manager import NotificationManager

class TestNotificationSystem(unittest.TestCase):
    
    @patch('os.getenv')
    def test_telegram_init_no_creds(self, mock_getenv):
        """Test initialization without credentials."""
        mock_getenv.return_value = None
        bot = TelegramBotNotifier()
        self.assertFalse(bot.enabled)
        self.assertFalse(bot.send_message("Test"))

    @patch('os.getenv')
    @patch('requests.post')
    def test_telegram_send_success(self, mock_post, mock_getenv):
        """Test sending message with valid credentials."""
        mock_getenv.side_effect = lambda key: "test_token" if key == "TELEGRAM_BOT_TOKEN" else "12345"
        
        bot = TelegramBotNotifier()
        self.assertTrue(bot.enabled)
        
        # Test send (async) - verifying it returns True (accepted)
        result = bot.send_message("Test Message")
        self.assertTrue(result)
        
    @patch('notifications.telegram_bot.TelegramBotNotifier.send_message')
    def test_manager_dispatch(self, mock_send):
        """Test NotificationManager dispatches to Telegram."""
        manager = NotificationManager()
        # Mock enabled check
        manager.telegram.enabled = True
        
        manager.notify_status("Test Status")
        mock_send.assert_called_with("Test Status")
        
        manager.notify_error("Test Error")
        # notify_error calls send_error_alert which calls send_message with format
        self.assertTrue(mock_send.called)

if __name__ == '__main__':
    unittest.main()
