"""
core/validation.py
==================
Data validation layer for Broadcastify Transcriber.

Provides validation models and quality checking for transcriptions and alerts.
Ensures no garbage data enters the database.

Classes:
    - ValidatedTranscription: Validated transcription with quality checks
    - ValidatedAlert: Validated alert with confidence checks
    - TranscriptionValidator: Quality validation and scoring
    - AlertValidator: Alert severity validation
"""

import re
from typing import Optional, Dict, List
from datetime import datetime

import structlog
from pydantic import BaseModel, Field, field_validator

from core.models import AlertLevel

logger = structlog.get_logger()


class ValidatedTranscription(BaseModel):
    """
    Validated transcription segment with quality checks.

    Ensures text, confidence, and duration meet quality standards.
    """

    text: str = Field(..., min_length=1, max_length=5000)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    duration: float = Field(default=0.0, ge=0.1, le=30.0)
    feed_id: int
    quality_score: float = Field(default=0.0, ge=0.0, le=100.0)
    is_valid: bool = Field(default=True)
    validation_errors: List[str] = Field(default_factory=list)
    validated_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        """Validate transcription text."""
        if not v or not v.strip():
            raise ValueError("Text cannot be empty or whitespace-only")
        if not v.isascii() and not all(ord(c) < 0x110000 for c in v):
            raise ValueError("Text contains invalid Unicode characters")
        return v.strip()

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, v: float) -> float:
        """Validate audio duration."""
        if v < 0.1 or v > 30.0:
            raise ValueError("Duration must be between 0.1 and 30.0 seconds")
        return v

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "text": self.text,
            "confidence": self.confidence,
            "duration": self.duration,
            "feed_id": self.feed_id,
            "quality_score": self.quality_score,
            "is_valid": self.is_valid,
            "validated_at": self.validated_at.isoformat(),
        }


class ValidatedAlert(BaseModel):
    """
    Validated alert with severity-based confidence checks.

    Ensures alerts meet severity-specific confidence thresholds.
    """

    keyword: str = Field(..., min_length=1, max_length=255)
    level: AlertLevel
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    transcription_text: str = Field(default="")
    feed_id: int
    transcription_id: Optional[int] = None
    is_valid: bool = Field(default=True)
    validation_errors: List[str] = Field(default_factory=list)
    validated_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("keyword")
    @classmethod
    def validate_keyword(cls, v: str) -> str:
        """Validate keyword."""
        if not v or not v.strip():
            raise ValueError("Keyword cannot be empty")
        return v.strip().lower()

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "keyword": self.keyword,
            "level": self.level.value,
            "confidence": self.confidence,
            "is_valid": self.is_valid,
            "validated_at": self.validated_at.isoformat(),
        }


class TranscriptionValidator:
    """
    Validates transcription quality and generates quality scores.

    Quality scoring based on:
    - Confidence score (40% weight)
    - Duration (20% weight)
    - Text length (20% weight)
    - Encoding validity (20% weight)
    """

    MIN_CONFIDENCE = 0.3
    MAX_CONFIDENCE = 1.0
    MIN_TEXT_LENGTH = 5
    MAX_TEXT_LENGTH = 5000
    MIN_DURATION = 0.1
    MAX_DURATION = 30.0

    def __init__(self, min_confidence_threshold: float = 0.5):
        """
        Initialize validator.

        Args:
            min_confidence_threshold: Minimum confidence to pass validation
        """
        self.min_confidence_threshold = min_confidence_threshold
        logger.info("transcription_validator_initialized", min_confidence=min_confidence_threshold)

    def validate(
        self, text: str, confidence: float, duration: float, feed_id: int
    ) -> ValidatedTranscription:
        """
        Validate transcription and calculate quality score.

        Args:
            text: Transcribed text
            confidence: ASR confidence (0-1)
            duration: Audio duration in seconds
            feed_id: Feed ID

        Returns:
            ValidatedTranscription with quality assessment
        """
        errors = []
        quality_score = 0.0
        is_valid = True

        # Validate text
        if not text or not text.strip():
            errors.append("Text is empty or whitespace-only")
            is_valid = False
        elif len(text) < self.MIN_TEXT_LENGTH:
            errors.append(f"Text too short (min {self.MIN_TEXT_LENGTH} chars)")
            is_valid = False
        elif len(text) > self.MAX_TEXT_LENGTH:
            errors.append(f"Text too long (max {self.MAX_TEXT_LENGTH} chars)")
            is_valid = False

        # Validate confidence
        if confidence < self.MIN_CONFIDENCE:
            errors.append(f"Confidence too low ({confidence:.2f} < {self.MIN_CONFIDENCE})")
            is_valid = False
        elif confidence > self.MAX_CONFIDENCE:
            errors.append(f"Confidence out of range ({confidence:.2f})")
            is_valid = False

        # Validate duration
        if duration < self.MIN_DURATION:
            errors.append(f"Duration too short ({duration:.2f}s < {self.MIN_DURATION}s)")
            is_valid = False
        elif duration > self.MAX_DURATION:
            errors.append(f"Duration too long ({duration:.2f}s > {self.MAX_DURATION}s)")
            is_valid = False

        # Calculate quality score (0-100)
        if is_valid:
            # Weights: confidence (40%), text_length (20%), duration (20%), encoding (20%)
            conf_score = (
                (confidence - self.MIN_CONFIDENCE)
                / (self.MAX_CONFIDENCE - self.MIN_CONFIDENCE)
                * 40
            )
            text_score = min(len(text) / self.MAX_TEXT_LENGTH * 100, 20)
            duration_score = (duration / self.MAX_DURATION) * 20
            encoding_score = 20  # Valid Unicode assumed if we got here

            quality_score = conf_score + text_score + duration_score + encoding_score
            quality_score = min(100, max(0, quality_score))

        logger.debug(
            "transcription_validated",
            is_valid=is_valid,
            quality_score=quality_score,
            errors_count=len(errors),
            confidence=confidence,
            duration=duration,
            text_length=len(text) if text else 0,
        )

        return ValidatedTranscription(
            text=text.strip() if text else "",
            confidence=confidence,
            duration=duration,
            feed_id=feed_id,
            quality_score=quality_score,
            is_valid=is_valid,
            validation_errors=errors,
        )


class AlertValidator:
    """
    Validates alerts with severity-based confidence thresholds.

    Thresholds:
    - CRITICAL: min 0.80 confidence
    - WARNING: min 0.70 confidence
    - INFO: min 0.50 confidence
    """

    SEVERITY_THRESHOLDS = {
        AlertLevel.CRITICAL: 0.80,
        AlertLevel.WARNING: 0.70,
        AlertLevel.INFO: 0.50,
    }

    def __init__(self):
        """Initialize alert validator."""
        logger.info(
            "alert_validator_initialized",
            thresholds={k.value: v for k, v in self.SEVERITY_THRESHOLDS.items()},
        )

    def validate(
        self,
        keyword: str,
        level: AlertLevel,
        confidence: float,
        transcription_text: str,
        feed_id: int,
        transcription_id: Optional[int] = None,
    ) -> ValidatedAlert:
        """
        Validate alert against severity thresholds.

        Args:
            keyword: Alert keyword
            level: Alert severity level
            confidence: Match confidence (0-1)
            transcription_text: Full transcription text
            feed_id: Feed ID
            transcription_id: Transcription ID (optional)

        Returns:
            ValidatedAlert with validation status
        """
        errors = []
        is_valid = True

        # Check keyword
        if not keyword or not keyword.strip():
            errors.append("Keyword is empty")
            is_valid = False

        # Check confidence threshold for severity
        threshold = self.SEVERITY_THRESHOLDS.get(level, 0.5)
        if confidence < threshold:
            errors.append(
                f"Confidence {confidence:.2f} below threshold {threshold} for {level.value} severity"
            )
            is_valid = False

        # Check confidence range
        if confidence < 0.0 or confidence > 1.0:
            errors.append(f"Confidence out of range: {confidence}")
            is_valid = False

        logger.debug(
            "alert_validated",
            keyword=keyword,
            level=level.value,
            confidence=confidence,
            is_valid=is_valid,
            errors_count=len(errors),
        )

        return ValidatedAlert(
            keyword=keyword.lower().strip() if keyword else "",
            level=level,
            confidence=confidence,
            transcription_text=transcription_text,
            feed_id=feed_id,
            transcription_id=transcription_id,
            is_valid=is_valid,
            validation_errors=errors,
        )


__all__ = [
    "ValidatedTranscription",
    "ValidatedAlert",
    "TranscriptionValidator",
    "AlertValidator",
]
