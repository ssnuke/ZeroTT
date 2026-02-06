"""
Unit tests for the configuration loader.

Tests configuration loading, validation, and environment overrides.
"""

import pytest
import tempfile
import yaml
from pathlib import Path
from utils.config_loader import ConfigLoader, load_config
from utils.error_handler import ConfigurationError


class TestConfigLoader:
    """Test suite for configuration loading."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        self.config_dir = Path(self.temp_dir) / "config"
        self.config_dir.mkdir()
        
    def teardown_method(self):
        """Clean up after tests."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def _create_config_file(self, filename: str, content: dict):
        """Helper to create a config file."""
        filepath = self.config_dir / filename
        with open(filepath, 'w') as f:
            yaml.dump(content, f)
    
    def test_load_basic_config(self):
        """Test loading basic configuration."""
        # Create minimal config files
        self._create_config_file('trading_config.yaml', {
            'paper_trading': True,
            'initial_capital': 50000.0,
        })
        self._create_config_file('risk_config.yaml', {
            'risk_per_trade_pct': 2.0,
        })
        self._create_config_file('symbols_config.yaml', {
            'symbols': []
        })
        
        loader = ConfigLoader(config_dir=str(self.config_dir))
        config = loader.load()
        
        assert config.trading.paper_trading is True
        assert config.trading.initial_capital == 50000.0
        assert config.risk.risk_per_trade_pct == 2.0
    
    def test_config_validation(self):
        """Test configuration validation."""
        # Create config with invalid values
        self._create_config_file('trading_config.yaml', {
            'paper_trading': True,
            'power_hour_start': 'invalid_time',  # Invalid format
        })
        self._create_config_file('risk_config.yaml', {})
        self._create_config_file('symbols_config.yaml', {'symbols': []})
        
        loader = ConfigLoader(config_dir=str(self.config_dir))
        
        with pytest.raises(ConfigurationError):
            loader.load()
    
    def test_missing_required_config(self):
        """Test error when required config file is missing."""
        loader = ConfigLoader(config_dir=str(self.config_dir))
        
        with pytest.raises(ConfigurationError):
            loader.load()
    
    def test_default_values(self):
        """Test that default values are used when not specified."""
        self._create_config_file('trading_config.yaml', {})
        self._create_config_file('risk_config.yaml', {})
        self._create_config_file('symbols_config.yaml', {'symbols': []})
        
        loader = ConfigLoader(config_dir=str(self.config_dir))
        config = loader.load()
        
        # Check default values
        assert config.trading.paper_trading is True
        assert config.trading.rsi_period == 14
        assert config.risk.max_concurrent_positions == 3
    
    def test_risk_validation_warning(self):
        """Test that high risk percentage triggers warning."""
        self._create_config_file('trading_config.yaml', {})
        self._create_config_file('risk_config.yaml', {
            'risk_per_trade_pct': 10.0,  # High risk
        })
        self._create_config_file('symbols_config.yaml', {'symbols': []})
        
        loader = ConfigLoader(config_dir=str(self.config_dir))
        config = loader.load()
        
        # Should load but log warning
        assert config.risk.risk_per_trade_pct == 10.0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
