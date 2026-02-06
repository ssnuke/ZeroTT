"""
Database manager for the Upstox Trading Bot.

Handles database connections, session management, and common operations
for both SQLite and PostgreSQL databases.

Usage:
    from database import DatabaseManager
    
    db = DatabaseManager()
    with db.session() as session:
        trade = Trade(symbol="NIFTY", ...)
        session.add(trade)
        session.commit()
"""

import os
import logging
import shutil
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager
from typing import Optional, List, Dict, Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session, scoped_session
from sqlalchemy.pool import StaticPool, QueuePool
from sqlalchemy.exc import SQLAlchemyError

from .models import Base, Trade, Position, Signal, DailyMetrics
from utils.error_handler import DatabaseError

logger = logging.getLogger(__name__)


class DatabaseManager:
    """
    Database connection and session manager.
    
    Supports both SQLite (development) and PostgreSQL (production)
    with automatic schema creation and migration support.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize database manager.
        
        Args:
            config: Database configuration dict. If None, loads from config file.
        """
        if config is None:
            # Load from config file
            from utils.config_loader import load_config
            full_config = load_config()
            config = {
                'type': full_config.database.type,
                'sqlite_path': full_config.database.sqlite_path,
                'pg_host': full_config.database.pg_host,
                'pg_port': full_config.database.pg_port,
                'pg_database': full_config.database.pg_database,
                'pg_user': full_config.database.pg_user,
                'pg_password': full_config.database.pg_password,
                'pool_size': full_config.database.pool_size,
                'max_overflow': full_config.database.max_overflow,
            }
        
        self.config = config
        self.engine = None
        self.session_factory = None
        self._initialize_engine()
        
    def _initialize_engine(self) -> None:
        """Initialize database engine based on configuration."""
        db_type = self.config.get('type', 'sqlite').lower()
        
        if db_type == 'sqlite':
            self._initialize_sqlite()
        elif db_type == 'postgresql':
            self._initialize_postgresql()
        else:
            raise DatabaseError(
                f"Unsupported database type: {db_type}",
                details={'supported_types': ['sqlite', 'postgresql']}
            )
        
        # Create session factory
        self.session_factory = scoped_session(
            sessionmaker(bind=self.engine, expire_on_commit=False)
        )
        
        # Create tables if they don't exist
        self._create_tables()
        
        logger.info(f"Database initialized: {db_type}")
    
    def _initialize_sqlite(self) -> None:
        """Initialize SQLite database."""
        db_path = self.config.get('sqlite_path', 'data/trading_bot.db')
        
        # Create directory if it doesn't exist
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Create engine
        self.engine = create_engine(
            f'sqlite:///{db_path}',
            connect_args={'check_same_thread': False},
            poolclass=StaticPool,
            echo=False  # Set to True for SQL debugging
        )
        
        # Enable foreign keys for SQLite
        @event.listens_for(self.engine, "connect")
        def set_sqlite_pragma(dbapi_conn, connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        
        logger.info(f"SQLite database initialized at: {db_path}")
    
    def _initialize_postgresql(self) -> None:
        """Initialize PostgreSQL database."""
        host = self.config.get('pg_host', 'localhost')
        port = self.config.get('pg_port', 5432)
        database = self.config.get('pg_database', 'trading_bot')
        user = self.config.get('pg_user', 'postgres')
        password = self.config.get('pg_password', '')
        pool_size = self.config.get('pool_size', 5)
        max_overflow = self.config.get('max_overflow', 10)
        
        # Create connection URL
        url = f'postgresql://{user}:{password}@{host}:{port}/{database}'
        
        # Create engine with connection pooling
        self.engine = create_engine(
            url,
            poolclass=QueuePool,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_pre_ping=True,  # Verify connections before using
            echo=False
        )
        
        logger.info(f"PostgreSQL database initialized: {host}:{port}/{database}")
    
    def _create_tables(self) -> None:
        """Create all tables if they don't exist."""
        try:
            Base.metadata.create_all(self.engine)
            logger.info("Database tables created/verified")
        except SQLAlchemyError as e:
            raise DatabaseError(
                "Failed to create database tables",
                operation="create_tables",
                details={'error': str(e)}
            )
    
    @contextmanager
    def session(self) -> Session:
        """
        Context manager for database sessions.
        
        Automatically commits on success and rolls back on error.
        
        Yields:
            SQLAlchemy Session object
            
        Example:
            with db.session() as session:
                trade = Trade(...)
                session.add(trade)
                # Automatically commits on exit
        """
        session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {e}", exc_info=True)
            raise DatabaseError(
                "Database operation failed",
                operation="session",
                details={'error': str(e)}
            )
        finally:
            session.close()
    
    def get_session(self) -> Session:
        """
        Get a new database session.
        
        Note: Caller is responsible for closing the session.
        Prefer using the session() context manager instead.
        
        Returns:
            SQLAlchemy Session object
        """
        return self.session_factory()
    
    def close(self) -> None:
        """Close all database connections."""
        if self.session_factory:
            self.session_factory.remove()
        if self.engine:
            self.engine.dispose()
        logger.info("Database connections closed")
    
    # Convenience methods for common operations
    
    def save_trade(self, trade: Trade) -> Trade:
        """
        Save a trade to the database.
        
        Args:
            trade: Trade object to save
            
        Returns:
            Saved Trade object with ID
        """
        with self.session() as session:
            session.add(trade)
            session.flush()  # Get the ID
            session.refresh(trade)
            return trade
    
    def get_trades(
        self,
        symbol: Optional[str] = None,
        strategy: Optional[str] = None,
        limit: int = 100
    ) -> List[Trade]:
        """
        Get trades with optional filtering.
        
        Args:
            symbol: Filter by symbol
            strategy: Filter by strategy
            limit: Maximum number of trades to return
            
        Returns:
            List of Trade objects
        """
        with self.session() as session:
            query = session.query(Trade)
            
            if symbol:
                query = query.filter(Trade.symbol == symbol)
            if strategy:
                query = query.filter(Trade.strategy == strategy)
            
            query = query.order_by(Trade.timestamp.desc()).limit(limit)
            return query.all()
    
    def get_open_positions(self, symbol: Optional[str] = None) -> List[Position]:
        """
        Get all open positions.
        
        Args:
            symbol: Filter by symbol (optional)
            
        Returns:
            List of open Position objects
        """
        with self.session() as session:
            from .models import PositionStatus
            
            query = session.query(Position).filter(
                Position.status == PositionStatus.OPEN
            )
            
            if symbol:
                query = query.filter(Position.symbol == symbol)
            
            return query.all()
    
    def save_signal(self, signal: Signal) -> Signal:
        """
        Save a trading signal to the database.
        
        Args:
            signal: Signal object to save
            
        Returns:
            Saved Signal object with ID
        """
        with self.session() as session:
            session.add(signal)
            session.flush()
            session.refresh(signal)
            return signal
    
    def save_daily_metrics(self, metrics: DailyMetrics) -> DailyMetrics:
        """
        Save daily metrics to the database.
        
        Args:
            metrics: DailyMetrics object to save
            
        Returns:
            Saved DailyMetrics object with ID
        """
        with self.session() as session:
            session.add(metrics)
            session.flush()
            session.refresh(metrics)
            return metrics
    
    def backup_database(self, backup_dir: str = "backups") -> Optional[str]:
        """
        Create a backup of the SQLite database.
        
        Only works for SQLite databases.
        
        Args:
            backup_dir: Directory to store backups
            
        Returns:
            Path to backup file, or None if not SQLite
        """
        if self.config.get('type') != 'sqlite':
            logger.warning("Database backup only supported for SQLite")
            return None
        
        try:
            # Create backup directory
            backup_path = Path(backup_dir)
            backup_path.mkdir(parents=True, exist_ok=True)
            
            # Create backup filename with timestamp
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            db_path = self.config.get('sqlite_path')
            backup_file = backup_path / f"trading_bot_{timestamp}.db"
            
            # Copy database file
            shutil.copy2(db_path, backup_file)
            
            logger.info(f"Database backed up to: {backup_file}")
            return str(backup_file)
            
        except Exception as e:
            logger.error(f"Database backup failed: {e}", exc_info=True)
            raise DatabaseError(
                "Database backup failed",
                operation="backup",
                details={'error': str(e)}
            )
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with table counts and other stats
        """
        with self.session() as session:
            stats = {
                'total_trades': session.query(Trade).count(),
                'open_positions': session.query(Position).filter(
                    Position.status == 'open'
                ).count(),
                'total_signals': session.query(Signal).count(),
                'executed_signals': session.query(Signal).filter(
                    Signal.executed == True
                ).count(),
            }
            
            return stats


# Global database instance
_db_instance: Optional[DatabaseManager] = None


def get_db(config: Optional[Dict[str, Any]] = None) -> DatabaseManager:
    """
    Get or create global database instance.
    
    Args:
        config: Database configuration (optional)
        
    Returns:
        DatabaseManager instance
    """
    global _db_instance
    
    if _db_instance is None:
        _db_instance = DatabaseManager(config)
    
    return _db_instance


def close_db() -> None:
    """Close global database instance."""
    global _db_instance
    
    if _db_instance is not None:
        _db_instance.close()
        _db_instance = None
