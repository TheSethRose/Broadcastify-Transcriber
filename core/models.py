"""
Pydantic Data Models for Broadcastify Transcriber

Core data validation and serialization models.

Models:
- TranscriptionSegment: Audio chunk with transcription
- Alert: Keyword match result
- Feed: Feed metadata and configuration
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class AlertLevel(str, Enum):
    """Alert severity levels."""

    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class TranscriptionSegment(BaseModel):
    """
    Audio segment with ASR transcription and metadata.

    Attributes:
        text: Transcribed text
        confidence: ASR confidence score (0-1)
        duration: Audio segment duration in seconds
        timestamp: When segment was captured
        feed_id: ID of source feed (optional)
    """

    text: str = Field(..., min_length=0, max_length=10000)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    duration: float = Field(default=0.0, ge=0.0)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    feed_id: Optional[int] = Field(default=None)

    @field_validator("text")
    @classmethod
    def validate_text(cls, v):
        """Ensure text is not just whitespace."""
        if v and not v.strip():
            raise ValueError("text cannot be only whitespace")
        return v

    def __repr__(self) -> str:
        text_preview = self.text[:50] + "..." if len(self.text) > 50 else self.text
        return f"<TranscriptionSegment(confidence={self.confidence}, duration={self.duration}, text='{text_preview}')>"

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "text": self.text,
            "confidence": self.confidence,
            "duration": self.duration,
            "timestamp": self.timestamp.isoformat(),
            "feed_id": self.feed_id,
        }


class AlertResult(BaseModel):
    """
    Keyword match result.

    Attributes:
        keyword: Matched keyword
        level: Alert severity level
        confidence: Match confidence score (0-1)
        transcription_text: Full transcription text that triggered alert
        timestamp: When alert was detected
    """

    keyword: str = Field(..., min_length=1, max_length=255)
    level: AlertLevel = Field(default=AlertLevel.INFO)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    transcription_text: str = Field(default="")
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    def __repr__(self) -> str:
        return (
            f"<Alert(keyword='{self.keyword}', level={self.level}, confidence={self.confidence})>"
        )

    def __str__(self) -> str:
        return f"{self.level}: {self.keyword}"

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "keyword": self.keyword,
            "level": self.level.value,
            "confidence": self.confidence,
            "transcription_text": self.transcription_text,
            "timestamp": self.timestamp.isoformat(),
        }


class FeedKeyword(BaseModel):
    """
    Keyword configuration for a feed.

    Attributes:
        keyword: The keyword to match
        level: Alert level if matched
    """

    keyword: str = Field(..., min_length=1, max_length=255)
    level: AlertLevel = Field(default=AlertLevel.WARNING)

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {"keyword": self.keyword, "level": self.level.value}


class FeedConfig(BaseModel):
    """
    Feed configuration.

    Attributes:
        name: Human-readable feed name
        url: Broadcastify stream URL
        keywords: List of keywords to monitor
        active: Whether feed is enabled
    """

    name: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=10, max_length=2048)
    keywords: List[FeedKeyword] = Field(default_factory=list)
    active: bool = Field(default=True)

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        """Basic URL validation."""
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    def __repr__(self) -> str:
        return (
            f"<FeedConfig(name='{self.name}', keywords={len(self.keywords)}, active={self.active})>"
        )

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "url": self.url,
            "keywords": [kw.to_dict() for kw in self.keywords],
            "active": self.active,
        }


class TranscriberStats(BaseModel):
    """
    Transcriber processing statistics.

    Attributes:
        total_segments: Total segments processed
        total_text_length: Total characters transcribed
        average_confidence: Average confidence score
        segments_with_alerts: Segments that matched keywords
        processing_time: Total processing duration in seconds
    """

    total_segments: int = Field(default=0, ge=0)
    total_text_length: int = Field(default=0, ge=0)
    average_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    segments_with_alerts: int = Field(default=0, ge=0)
    processing_time: float = Field(default=0.0, ge=0.0)

    def __repr__(self) -> str:
        return f"<TranscriberStats(segments={self.total_segments}, avg_confidence={self.average_confidence:.2f})"

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "total_segments": self.total_segments,
            "total_text_length": self.total_text_length,
            "average_confidence": self.average_confidence,
            "segments_with_alerts": self.segments_with_alerts,
            "processing_time": self.processing_time,
        }


class PipelineState(BaseModel):
    """
    State of transcription pipeline.

    Attributes:
        feed_id: ID of feed being processed
        feed_name: Name of feed
        status: Current status (running, paused, error, stopped)
        segments_processed: Count of segments processed
        alerts_detected: Count of alerts detected
        last_error: Last error message (if any)
        uptime_seconds: Seconds the pipeline has been running
    """

    feed_id: int
    feed_name: str
    status: str = Field(default="running")
    segments_processed: int = Field(default=0, ge=0)
    alerts_detected: int = Field(default=0, ge=0)
    last_error: Optional[str] = Field(default=None)
    uptime_seconds: float = Field(default=0.0, ge=0.0)

    def __repr__(self) -> str:
        return f"<PipelineState(feed='{self.feed_name}', status={self.status}, segments={self.segments_processed})>"

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "feed_id": self.feed_id,
            "feed_name": self.feed_name,
            "status": self.status,
            "segments_processed": self.segments_processed,
            "alerts_detected": self.alerts_detected,
            "last_error": self.last_error,
            "uptime_seconds": self.uptime_seconds,
        }


__all__ = [
    "AlertLevel",
    "TranscriptionSegment",
    "AlertResult",
    "FeedKeyword",
    "FeedConfig",
    "TranscriberStats",
    "PipelineState",
]
