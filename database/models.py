"""
database/models.py
==================
SQLAlchemy ORM Models for Broadcastify Transcriber MVP

Defines three core models:
- Feed: Monitored Broadcastify feed metadata
- Transcription: Transcribed audio segments
- Alert: Detected keyword alerts

All models use UUID primary keys, timezone-aware timestamps,
include full type hints and comprehensive docstrings.
"""

from sqlalchemy import (
    Column,
    String,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
    Enum as SQLEnum,
    text,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from datetime import datetime
from typing import List, Optional, Dict, Any
import uuid
import enum

# Base class for all models
Base = declarative_base()


class AlertLevel(str, enum.Enum):
    """Alert severity levels."""

    CRITICAL = "CRITICAL"
    WARNING = "WARNING"
    INFO = "INFO"


class Feed(Base):
    """Broadcastify feed metadata.

    Represents a monitored radio feed from Broadcastify with its URL,
    keywords to detect, and active status. One feed produces many
    transcription segments and many alerts.

    Attributes:
        id: Unique feed identifier (UUID)
        name: Human-readable feed name (unique)
        url: Broadcastify stream URL
        keywords: JSON array of keywords to monitor
        active: Whether feed is currently being monitored
        created_at: Timestamp when feed was added
        updated_at: Timestamp of last modification
        transcriptions: Relationship to Transcription records (one-to-many)
        alerts: Relationship to Alert records (one-to-many)

    Example:
        >>> feed = Feed(
        ...     name="Chicago_Fire_Dept",
        ...     url="https://broadcastify.com/listen/feed/1234",
        ...     keywords=["structure fire", "tornado"],
        ...     active=True
        ... )
    """

    __tablename__ = "feeds"

    id: uuid.UUID = Column(  # type: ignore
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        doc="Unique feed identifier (UUID)",
    )

    name: str = Column(  # type: ignore
        String(255), nullable=False, unique=True, doc="Human-readable feed name (must be unique)"
    )

    url: str = Column(  # type: ignore
        String(2048), nullable=False, doc="Broadcastify stream URL"
    )

    keywords: List[str] = Column(  # type: ignore
        JSON,
        default=[],
        nullable=False,
        doc="JSON array of keywords to monitor (e.g., ['tornado', 'fire'])",
    )

    active: bool = Column(  # type: ignore
        Boolean, default=True, nullable=False, doc="Is this feed currently monitored?"
    )

    created_at: datetime = Column(  # type: ignore
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
        doc="When feed was added to system",
    )

    updated_at: datetime = Column(  # type: ignore
        DateTime(timezone=True),
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
        doc="When feed was last modified",
    )

    # Relationships
    transcriptions: List["Transcription"] = relationship(  # type: ignore
        "Transcription",
        back_populates="feed",
        cascade="all, delete-orphan",
        lazy="select",
        doc="Transcriptions from this feed (one-to-many)",
    )

    alerts: List["Alert"] = relationship(  # type: ignore
        "Alert",
        back_populates="feed",
        cascade="all, delete-orphan",
        lazy="select",
        doc="Alerts from this feed (one-to-many, denormalized)",
    )

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"<Feed(id={self.id}, name={self.name!r}, "
            f"active={self.active}, keywords={len(self.keywords)})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization.

        Returns:
            Dictionary with all feed attributes in JSON-serializable format
        """
        return {
            "id": str(self.id) if self.id else None,
            "name": self.name,
            "url": self.url,
            "keywords": self.keywords,
            "active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Transcription(Base):
    """Transcribed audio segment from a feed.

    Represents one transcribed chunk of audio from a Broadcastify feed.
    Typically 0.5-2 seconds of audio, transcribed by the Parakeet ASR model.
    Includes confidence score and timing information.

    Attributes:
        id: Unique transcription identifier (UUID)
        feed_id: Foreign key to source Feed
        text: Transcribed text (ASR output)
        confidence: ASR confidence score (0-1)
        duration: Segment duration in seconds
        start_time: When audio segment started
        end_time: When audio segment ended
        created_at: When transcription was stored in database
        feed: Relationship to parent Feed
        alerts: Relationship to Alert records (one-to-many)

    Example:
        >>> trans = Transcription(
        ...     feed_id=feed_id,
        ...     text="Severe weather warning",
        ...     confidence=0.94,
        ...     duration=1.2,
        ...     start_time=datetime.now(timezone.utc),
        ...     end_time=datetime.now(timezone.utc)
        ... )
    """

    __tablename__ = "transcriptions"

    id: uuid.UUID = Column(  # type: ignore
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        doc="Unique transcription identifier (UUID)",
    )

    feed_id: uuid.UUID = Column(  # type: ignore
        PG_UUID(as_uuid=True),
        ForeignKey("feeds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Foreign key to source feed (indexes for common queries)",
    )

    text: str = Column(  # type: ignore
        String(5000), nullable=False, doc="Transcribed text from ASR model"
    )

    confidence: float = Column(  # type: ignore
        Float, nullable=False, doc="ASR confidence score (0-1, e.g., 0.92)"
    )

    duration: float = Column(  # type: ignore
        Float, nullable=False, doc="Segment duration in seconds (must be > 0)"
    )

    start_time: datetime = Column(  # type: ignore
        DateTime(timezone=True), nullable=False, doc="When audio segment started"
    )

    end_time: datetime = Column(  # type: ignore
        DateTime(timezone=True), nullable=False, doc="When audio segment ended"
    )

    created_at: datetime = Column(  # type: ignore
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
        index=True,
        doc="When transcription was stored (may differ from start_time)",
    )

    # Relationships
    feed: Feed = relationship(  # type: ignore
        "Feed", back_populates="transcriptions", lazy="select", doc="Parent feed (many-to-one)"
    )

    alerts: List["Alert"] = relationship(  # type: ignore
        "Alert",
        back_populates="transcription",
        cascade="all, delete-orphan",
        lazy="select",
        doc="Alerts triggered by this transcription (one-to-many)",
    )

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"<Transcription(id={self.id}, feed_id={self.feed_id}, "
            f"confidence={self.confidence:.2f}, len={len(self.text)})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization.

        Returns:
            Dictionary with all transcription attributes in JSON-serializable format
        """
        return {
            "id": str(self.id) if self.id else None,
            "feed_id": str(self.feed_id) if self.feed_id else None,
            "text": self.text,
            "confidence": self.confidence,
            "duration": self.duration,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Alert(Base):
    """Detected keyword alert from a transcription.

    Represents a keyword match detected in a transcribed segment.
    Links to both the transcription (for context) and feed (denormalized
    for query efficiency).

    Attributes:
        id: Unique alert identifier (UUID)
        transcription_id: Foreign key to source Transcription
        feed_id: Foreign key to source Feed (denormalized for speed)
        keyword: Detected keyword (e.g., "tornado")
        alert_level: Severity level (CRITICAL, WARNING, INFO)
        confidence: Confidence in keyword match (0-1)
        created_at: When alert was recorded
        transcription: Relationship to parent Transcription
        feed: Relationship to parent Feed

    Example:
        >>> alert = Alert(
        ...     transcription_id=trans_id,
        ...     feed_id=feed_id,
        ...     keyword="tornado",
        ...     alert_level=AlertLevel.CRITICAL,
        ...     confidence=0.95
        ... )
    """

    __tablename__ = "alerts"

    id: uuid.UUID = Column(  # type: ignore
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        doc="Unique alert identifier (UUID)",
    )

    transcription_id: Optional[uuid.UUID] = Column(  # type: ignore
        PG_UUID(as_uuid=True),
        ForeignKey("transcriptions.id", ondelete="CASCADE"),
        index=True,
        doc="Foreign key to source transcription (nullable for future extensions)",
    )

    feed_id: uuid.UUID = Column(  # type: ignore
        PG_UUID(as_uuid=True),
        ForeignKey("feeds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Foreign key to feed (denormalized from transcription for speed)",
    )

    keyword: str = Column(  # type: ignore
        String(255),
        nullable=False,
        index=True,
        doc="Detected keyword (e.g., 'tornado', 'structure fire')",
    )

    alert_level: str = Column(  # type: ignore
        String(50), nullable=False, index=True, doc="Severity level (CRITICAL, WARNING, or INFO)"
    )

    confidence: float = Column(  # type: ignore
        Float, nullable=False, doc="Confidence in keyword match (0-1, e.g., 0.87)"
    )

    created_at: datetime = Column(  # type: ignore
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
        index=True,
        doc="When alert was recorded",
    )

    # Relationships
    transcription: Optional[Transcription] = relationship(  # type: ignore
        "Transcription",
        back_populates="alerts",
        lazy="select",
        doc="Parent transcription that triggered alert (many-to-one)",
    )

    feed: Feed = relationship(  # type: ignore
        "Feed",
        back_populates="alerts",
        lazy="select",
        doc="Parent feed (many-to-one, denormalized)",
    )

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"<Alert(id={self.id}, keyword={self.keyword!r}, "
            f"level={self.alert_level}, conf={self.confidence:.2f})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization.

        Returns:
            Dictionary with all alert attributes in JSON-serializable format
        """
        return {
            "id": str(self.id) if self.id else None,
            "transcription_id": str(self.transcription_id) if self.transcription_id else None,
            "feed_id": str(self.feed_id) if self.feed_id else None,
            "keyword": self.keyword,
            "alert_level": self.alert_level,
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


__all__ = ["Base", "Feed", "Transcription", "Alert", "AlertLevel"]
