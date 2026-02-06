"""
Initial database schema migration.

Creates all tables for the trading bot database.
"""

from sqlalchemy import create_engine
from database.models import Base
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def upgrade(engine):
    """Create all tables."""
    logger.info("Creating database tables...")
    Base.metadata.create_all(engine)
    logger.info("Database tables created successfully")


def downgrade(engine):
    """Drop all tables."""
    logger.info("Dropping database tables...")
    Base.metadata.drop_all(engine)
    logger.info("Database tables dropped successfully")


if __name__ == "__main__":
    # This script can be run standalone for manual migrations
    import sys
    from pathlib import Path
    
    # Add parent directory to path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    
    from utils.config_loader import load_config
    
    config = load_config()
    
    if config.database.type == 'sqlite':
        db_url = f'sqlite:///{config.database.sqlite_path}'
    else:
        db_url = (
            f'postgresql://{config.database.pg_user}:{config.database.pg_password}'
            f'@{config.database.pg_host}:{config.database.pg_port}/{config.database.pg_database}'
        )
    
    engine = create_engine(db_url)
    
    # Run upgrade
    upgrade(engine)
    
    print("Migration completed successfully!")
