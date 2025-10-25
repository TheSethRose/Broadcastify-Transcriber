"""
database/db.py
==============
Database Layer - CRUD Operations and Session Management

Provides connection pooling, session management, and CRUD operations for:
- Feed management (get active feeds, find by name, etc.)
- Transcription persistence (save, query, retrieve)
- Alert logging (save, filter by severity, list recent)
- Database initialization and statistics

Core Functions:
- init_db(): Initialize database schema from models
- get_session(): Context manager for database sessions
- save_transcription(): Store transcribed audio with metadata
- save_alert(): Record keyword match with severity
- get_active_feeds(): Query all monitored feeds
- get_recent_transcriptions(): Retrieve recent segments
- get_alerts_by_level(): Filter alerts by severity
- get_database_stats(): Retrieve DB statistics
"""

import os
from contextlib import contextmanager
from typing import List, Optional, Generator, Dict, Any
from datetime import datetime, timedelta
import uuid

import structlog
from sqlalchemy import create_engine, func, desc, and_, event
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from database.models import Base, Feed, Transcription, Alert, AlertLevel

# Configure structured logging
logger = structlog.get_logger()

# Database connection settings (from environment or defaults)
DB_HOST: str = os.getenv("DB_HOST", "localhost")
DB_PORT: str = os.getenv("DB_PORT", "5432")
DB_NAME: str = os.getenv("DB_NAME", "broadcastify")
DB_USER: str = os.getenv("DB_USER", "broadcastify_user")
DB_PASSWORD: str = os.getenv("DB_PASSWORD", "change_me_in_production")

# Construct PostgreSQL database URL
DATABASE_URL: str = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Global session factory and engine
_SessionLocal: Optional[sessionmaker] = None
_engine: Optional[Any] = None


def get_engine() -> Any:
    """
    Create or retrieve SQLAlchemy engine with connection pooling.

    Uses QueuePool for thread-safe connection pooling with:
    - pool_size=5: Initial connections
    - max_overflow=10: Additional connections under load
    - pool_recycle=3600: Recycle connections after 1 hour
    - pool_pre_ping=True: Test connections before use

    Returns:
        Engine: SQLAlchemy engine instance with configured pooling

    Raises:
        SQLAlchemyError: If database connection fails
    """
    global _engine

    if _engine is not None:
        return _engine

    try:
        _engine = create_engine(
            DATABASE_URL,
            poolclass=QueuePool,
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600,
            pool_pre_ping=True,
            echo=False,
        )
        logger.info(
            "database_engine_created",
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            pool_size=5,
            max_overflow=10,
        )
        return _engine
    except SQLAlchemyError as e:
        logger.error(
            "database_engine_creation_failed",
            error=str(e),
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
        )
        raise


def get_session_factory() -> sessionmaker:
    """
    Get or create SQLAlchemy session factory.

    Returns:
        sessionmaker: Configured session factory bound to engine
    """
    global _SessionLocal

    if _SessionLocal is None:
        engine = get_engine()
        _SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
        )
        logger.debug("session_factory_created")

    return _SessionLocal


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Context manager for database sessions with automatic commit/rollback.

    Usage:
        with get_session() as session:
            feed = session.query(Feed).first()
            session.add(transcription)  # Committed automatically on exit

    Yields:
        Session: SQLAlchemy session bound to engine

    Raises:
        SQLAlchemyError: On database errors (auto-rolled back)
    """
    SessionLocal = get_session_factory()
    session: Session = SessionLocal()

    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(
            "database_session_error",
            error=str(e),
            error_type=type(e).__name__,
        )
        raise
    finally:
        session.close()


def init_db() -> bool:
    """
    Initialize database schema by creating all ORM tables.

    Creates tables from SQLAlchemy models if they don't exist.
    Idempotent: safe to call multiple times.

    Returns:
        bool: True if successful, False if initialization failed

    Example:
        if not init_db():
            logger.error('Failed to initialize database')
            sys.exit(1)
    """
    try:
        engine = get_engine()

        # Create all tables from ORM models
        Base.metadata.create_all(bind=engine)
        logger.info(
            "database_schema_initialized",
            action="create_all_tables",
            tables=["feeds", "transcriptions", "alerts"],
        )

        return True
    except Exception as e:
        logger.error(
            "database_initialization_failed",
            error=str(e),
            error_type=type(e).__name__,
        )
        return False


def save_transcription(
    session: Session,
    feed_id: uuid.UUID,
    text: str,
    confidence: float,
    duration: float,
    start_time: datetime,
    end_time: datetime,
) -> Optional[Transcription]:
    """
    Save transcription record to database.

    Args:
        session: Database session
        feed_id: UUID of source feed
        text: Transcribed text from ASR
        confidence: ASR confidence score (0.0-1.0)
        duration: Segment duration in seconds
        start_time: When audio segment started
        end_time: When audio segment ended

    Returns:
        Transcription: Saved transcription object, or None if failed

    Raises:
        IntegrityError: If feed_id doesn't exist (FK constraint)
    """
    try:
        transcription = Transcription(
            feed_id=feed_id,
            text=text,
            confidence=confidence,
            duration=duration,
            start_time=start_time,
            end_time=end_time,
        )
        session.add(transcription)
        session.flush()  # Generate ID without committing

        logger.info(
            "transcription_saved",
            transcription_id=str(transcription.id),
            feed_id=str(feed_id),
            confidence=f"{confidence:.2f}",
            duration=f"{duration:.2f}",
            text_length=len(text),
        )

        return transcription
    except IntegrityError as e:
        logger.error(
            "transcription_save_integrity_error",
            error=str(e),
            feed_id=str(feed_id),
            text_length=len(text),
        )
        session.rollback()
        return None
    except Exception as e:
        logger.error(
            "transcription_save_failed",
            error=str(e),
            error_type=type(e).__name__,
            feed_id=str(feed_id),
        )
        session.rollback()
        return None


def save_alert(
    session: Session,
    transcription_id: uuid.UUID,
    feed_id: uuid.UUID,
    keyword: str,
    alert_level: str,
    confidence: float,
) -> Optional[Alert]:
    """
    Save alert record to database.

    Args:
        session: Database session
        transcription_id: UUID of transcription that triggered alert
        feed_id: UUID of source feed (denormalized for speed)
        keyword: Keyword that was matched
        alert_level: Severity level ('CRITICAL', 'WARNING', 'INFO')
        confidence: Keyword match confidence (0.0-1.0)

    Returns:
        Alert: Saved alert object, or None if failed

    Raises:
        ValueError: If alert_level is invalid
        IntegrityError: If IDs don't exist (FK constraint)
    """
    try:
        # Validate alert level
        if alert_level not in [level.value for level in AlertLevel]:
            logger.warning(
                "alert_invalid_level",
                keyword=keyword,
                alert_level=alert_level,
                valid_levels=[level.value for level in AlertLevel],
            )
            return None

        alert = Alert(
            transcription_id=transcription_id,
            feed_id=feed_id,
            keyword=keyword,
            alert_level=alert_level,
            confidence=confidence,
        )
        session.add(alert)
        session.flush()

        logger.info(
            "alert_saved",
            alert_id=str(alert.id),
            transcription_id=str(transcription_id),
            feed_id=str(feed_id),
            keyword=keyword,
            alert_level=alert_level,
            confidence=f"{confidence:.2f}",
        )

        return alert
    except IntegrityError as e:
        logger.error(
            "alert_save_integrity_error",
            error=str(e),
            transcription_id=str(transcription_id),
            keyword=keyword,
        )
        session.rollback()
        return None
    except Exception as e:
        logger.error(
            "alert_save_failed",
            error=str(e),
            error_type=type(e).__name__,
            keyword=keyword,
            alert_level=alert_level,
        )
        session.rollback()
        return None


def get_active_feeds(session: Session) -> List[Feed]:
    """
    Query all active feeds from database.

    Args:
        session: Database session

    Returns:
        List[Feed]: List of active Feed objects, empty list if query fails
    """
    try:
        feeds: List[Feed] = session.query(Feed).filter(Feed.active).all()  # type: ignore
        logger.debug("active_feeds_retrieved", count=len(feeds))
        return feeds
    except Exception as e:
        logger.error(
            "active_feeds_query_failed",
            error=str(e),
            error_type=type(e).__name__,
        )
        return []


def get_recent_transcriptions(
    session: Session,
    limit: int = 100,
    hours: int = 24,
) -> List[Transcription]:
    """
    Get recent transcriptions from last N hours, newest first.

    Args:
        session: Database session
        limit: Maximum number of results (default 100)
        hours: Look back N hours (default 24)

    Returns:
        List[Transcription]: Recent transcriptions, ordered by newest first
    """
    try:
        cutoff_time: datetime = datetime.utcnow() - timedelta(hours=hours)
        transcriptions: List[Transcription] = (
            session.query(Transcription)
            .filter(Transcription.created_at > cutoff_time)  # type: ignore
            .order_by(desc(Transcription.created_at))  # type: ignore
            .limit(limit)
            .all()
        )
        logger.debug(
            "recent_transcriptions_retrieved",
            count=len(transcriptions),
            hours=hours,
            limit=limit,
        )
        return transcriptions
    except Exception as e:
        logger.error(
            "recent_transcriptions_query_failed",
            error=str(e),
            hours=hours,
            limit=limit,
        )
        return []


def get_alerts_by_level(
    session: Session,
    alert_level: str,
    hours: int = 24,
    limit: int = 100,
) -> List[Alert]:
    """
    Get alerts by severity level from last N hours, newest first.

    Args:
        session: Database session
        alert_level: Severity level ('CRITICAL', 'WARNING', 'INFO')
        hours: Look back N hours (default 24)
        limit: Maximum number of results (default 100)

    Returns:
        List[Alert]: Alerts matching criteria, empty if query fails
    """
    try:
        # Validate alert level
        valid_levels = [level.value for level in AlertLevel]
        if alert_level not in valid_levels:
            logger.warning(
                "alerts_invalid_level_query",
                alert_level=alert_level,
                valid_levels=valid_levels,
            )
            return []

        cutoff_time: datetime = datetime.utcnow() - timedelta(hours=hours)
        alerts: List[Alert] = (
            session.query(Alert)
            .filter(  # type: ignore
                and_(  # type: ignore
                    Alert.alert_level == alert_level,
                    Alert.created_at > cutoff_time,
                )
            )
            .order_by(desc(Alert.created_at))  # type: ignore
            .limit(limit)
            .all()
        )
        logger.debug(
            "alerts_by_level_retrieved",
            alert_level=alert_level,
            count=len(alerts),
            hours=hours,
        )
        return alerts
    except Exception as e:
        logger.error(
            "alerts_by_level_query_failed",
            error=str(e),
            alert_level=alert_level,
        )
        return []


def get_transcription_by_id(
    session: Session,
    transcription_id: uuid.UUID,
) -> Optional[Transcription]:
    """
    Get specific transcription by UUID.

    Args:
        session: Database session
        transcription_id: UUID of transcription to retrieve

    Returns:
        Transcription: Transcription object, or None if not found
    """
    try:
        transcription: Optional[Transcription] = (
            session.query(Transcription).filter(Transcription.id == transcription_id).first()  # type: ignore
        )

        if transcription:
            logger.debug(
                "transcription_retrieved",
                transcription_id=str(transcription_id),
            )
        else:
            logger.warning(
                "transcription_not_found",
                transcription_id=str(transcription_id),
            )

        return transcription
    except Exception as e:
        logger.error(
            "transcription_retrieval_failed",
            error=str(e),
            transcription_id=str(transcription_id),
        )
        return None


def get_transcriptions_by_feed(
    session: Session,
    feed_id: uuid.UUID,
    limit: int = 100,
    hours: int = 24,
) -> List[Transcription]:
    """
    Get transcriptions for specific feed, newest first.

    Args:
        session: Database session
        feed_id: UUID of feed
        limit: Maximum number of results (default 100)
        hours: Look back N hours (default 24)

    Returns:
        List[Transcription]: Transcriptions for feed, empty if query fails
    """
    try:
        cutoff_time: datetime = datetime.utcnow() - timedelta(hours=hours)
        transcriptions: List[Transcription] = (
            session.query(Transcription)
            .filter(  # type: ignore
                and_(  # type: ignore
                    Transcription.feed_id == feed_id,
                    Transcription.created_at > cutoff_time,
                )
            )
            .order_by(desc(Transcription.created_at))  # type: ignore
            .limit(limit)
            .all()
        )
        logger.debug(
            "feed_transcriptions_retrieved",
            feed_id=str(feed_id),
            count=len(transcriptions),
        )
        return transcriptions
    except Exception as e:
        logger.error(
            "feed_transcriptions_query_failed",
            error=str(e),
            feed_id=str(feed_id),
        )
        return []


def get_feed_by_name(
    session: Session,
    name: str,
) -> Optional[Feed]:
    """
    Get feed by name.

    Args:
        session: Database session
        name: Feed name (unique)

    Returns:
        Feed: Feed object, or None if not found
    """
    try:
        feed: Optional[Feed] = session.query(Feed).filter(Feed.name == name).first()  # type: ignore

        if feed:
            logger.debug("feed_retrieved_by_name", feed_name=name)
        else:
            logger.warning("feed_not_found_by_name", feed_name=name)

        return feed
    except Exception as e:
        logger.error(
            "feed_retrieval_failed",
            error=str(e),
            feed_name=name,
        )
        return None


def get_database_stats(session: Session) -> Dict[str, int]:
    """
    Get database statistics.

    Args:
        session: Database session

    Returns:
        dict: Statistics with keys: feeds, active_feeds, transcriptions, alerts
    """
    try:
        feed_count: int = session.query(func.count(Feed.id)).scalar() or 0  # type: ignore
        active_feed_count: int = (
            session.query(func.count(Feed.id)).filter(Feed.active).scalar() or 0  # type: ignore
        )
        transcription_count: int = session.query(func.count(Transcription.id)).scalar() or 0  # type: ignore
        alert_count: int = session.query(func.count(Alert.id)).scalar() or 0  # type: ignore

        stats: Dict[str, int] = {
            "feeds": feed_count,
            "active_feeds": active_feed_count,
            "transcriptions": transcription_count,
            "alerts": alert_count,
        }

        logger.debug("database_stats_retrieved", stats=stats)
        return stats
    except Exception as e:
        logger.error("database_stats_query_failed", error=str(e))
        return {
            "feeds": 0,
            "active_feeds": 0,
            "transcriptions": 0,
            "alerts": 0,
        }


def health_check() -> bool:
    """
    Check database connection health.

    Returns:
        bool: True if database is reachable and responsive

    Example:
        if not health_check():
            logger.error('Database is unavailable')
            sys.exit(1)
    """
    try:
        with get_session() as session:
            session.execute("SELECT 1")
            logger.debug("database_health_check_passed")
            return True
    except Exception as e:
        logger.error("database_health_check_failed", error=str(e))
        return False


__all__ = [
    "get_engine",
    "get_session_factory",
    "get_session",
    "init_db",
    "save_transcription",
    "save_alert",
    "get_active_feeds",
    "get_recent_transcriptions",
    "get_alerts_by_level",
    "get_transcription_by_id",
    "get_transcriptions_by_feed",
    "get_feed_by_name",
    "get_database_stats",
    "health_check",
]
