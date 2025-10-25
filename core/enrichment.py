"""
core/enrichment.py
==================
Data enrichment layer for validated data.

Enriches transcriptions and alerts with metadata, classifications, and temporal analysis.
Preserves original data while adding contextual information.

Classes:
    - TranscriptionEnricher: Adds metadata and entity extraction
    - AlertEnricher: Adds context and grouping
    - TemporalAnalyzer: Time-based pattern detection
"""

import re
from typing import Optional, Dict, List, Tuple
from datetime import datetime, timedelta
from collections import defaultdict

import structlog

from core.validation import ValidatedTranscription, ValidatedAlert

logger = structlog.get_logger()


class EnrichedTranscription(dict):
    """Enriched transcription with metadata."""

    def __init__(self, validated: ValidatedTranscription):
        """Initialize from validated transcription."""
        super().__init__(validated.to_dict())
        self.validated = validated
        self.entities: dict = {}
        self.classification = "routine"
        self.sentiment = "neutral"
        self.related_alerts: list = []
        self.enriched_at = datetime.utcnow()

    def to_dict(self) -> dict:
        """Convert to dictionary with enrichment data."""
        d = super().to_dict()
        d.update(
            {
                "entities": self.entities,
                "classification": self.classification,
                "sentiment": self.sentiment,
                "related_alerts": self.related_alerts,
                "enriched_at": self.enriched_at.isoformat(),
            }
        )
        return d


class EnrichedAlert(dict):
    """Enriched alert with context."""

    def __init__(self, validated: ValidatedAlert, feed_info: Optional[Dict] = None):
        """Initialize from validated alert."""
        super().__init__(validated.to_dict())
        self.validated = validated
        self.feed_info = feed_info or {}
        self.context = ""
        self.alert_group_id: Optional[str] = None
        self.escalation_recommended = False
        self.enriched_at = datetime.utcnow()

    def to_dict(self) -> dict:
        """Convert to dictionary with enrichment data."""
        d = super().to_dict()
        d.update(
            {
                "feed_info": self.feed_info,
                "context": self.context,
                "alert_group_id": self.alert_group_id,
                "escalation_recommended": self.escalation_recommended,
                "enriched_at": self.enriched_at.isoformat(),
            }
        )
        return d


class TranscriptionEnricher:
    """
    Enriches validated transcriptions with metadata and classifications.

    Adds:
    - Entity extraction (numbers, times, locations)
    - Classification (routine, urgent, hazard)
    - Sentiment approximation
    - Related alerts
    """

    # Patterns for entity extraction
    PATTERNS = {
        "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
        "address": r"\b\d{1,5}\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b",
        "time": r"\b\d{1,2}:\d{2}(?::\d{2})?\b",
        "unit": r"\b(?:Unit|Squad|Engine|Truck)\s+\d+\b",
    }

    # Classification keywords
    URGENT_KEYWORDS = [
        "structure fire",
        "tornado",
        "severe",
        "critical",
        "emergency",
        "medical",
        "hazmat",
        "rescue",
        "entrapment",
    ]
    HAZARD_KEYWORDS = [
        "gas leak",
        "chemical",
        "biological",
        "radiological",
        "fire",
        "flood",
        "storm",
        "accident",
    ]

    def __init__(self):
        """Initialize enricher."""
        logger.info("transcription_enricher_initialized")

    def enrich(self, validated: ValidatedTranscription) -> EnrichedTranscription:
        """
        Enrich validated transcription.

        Args:
            validated: ValidatedTranscription to enrich

        Returns:
            EnrichedTranscription with metadata
        """
        enriched = EnrichedTranscription(validated)

        # Extract entities
        enriched.entities = self._extract_entities(validated.text)

        # Classify
        enriched.classification = self._classify(validated.text)

        # Determine sentiment
        enriched.sentiment = self._analyze_sentiment(validated.text)

        logger.debug(
            "transcription_enriched",
            classification=enriched.classification,
            sentiment=enriched.sentiment,
            entity_count=len(enriched.entities),
            quality_score=validated.quality_score,
        )

        return enriched

    def _extract_entities(self, text: str) -> Dict[str, List[str]]:
        """Extract entities from text."""
        entities = {}

        for entity_type, pattern in self.PATTERNS.items():
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                entities[entity_type] = matches

        return entities

    def _classify(self, text: str) -> str:
        """Classify transcription urgency."""
        text_lower = text.lower()

        for keyword in self.URGENT_KEYWORDS:
            if keyword in text_lower:
                return "urgent"

        for keyword in self.HAZARD_KEYWORDS:
            if keyword in text_lower:
                return "hazard"

        return "routine"

    def _analyze_sentiment(self, text: str) -> str:
        """Approximate sentiment."""
        positive_words = ["clear", "good", "ok", "normal", "routine", "stable"]
        negative_words = ["danger", "critical", "severe", "emergency", "urgent", "hazard"]

        text_lower = text.lower()

        neg_count = sum(1 for word in negative_words if word in text_lower)
        pos_count = sum(1 for word in positive_words if word in text_lower)

        if neg_count > pos_count:
            return "negative"
        elif pos_count > neg_count:
            return "positive"
        else:
            return "neutral"


class AlertEnricher:
    """
    Enriches validated alerts with context and grouping.

    Adds:
    - Full transcription context
    - Feed information
    - Temporal context
    - Alert grouping
    - Escalation recommendations
    """

    def __init__(self):
        """Initialize enricher."""
        logger.info("alert_enricher_initialized")

    def enrich(
        self, validated: ValidatedAlert, feed_name: str = "unknown", feed_url: str = "unknown"
    ) -> EnrichedAlert:
        """
        Enrich validated alert.

        Args:
            validated: ValidatedAlert to enrich
            feed_name: Human-readable feed name
            feed_url: Feed URL

        Returns:
            EnrichedAlert with context
        """
        enriched = EnrichedAlert(validated)

        # Add feed info
        enriched.feed_info = {
            "name": feed_name,
            "url": feed_url,
            "id": validated.feed_id,
        }

        # Add context (first 200 chars of transcription)
        enriched.context = validated.transcription_text[:200]

        # Recommend escalation for CRITICAL alerts
        enriched.escalation_recommended = validated.level.value == "CRITICAL" and validated.is_valid

        logger.debug(
            "alert_enriched",
            keyword=validated.keyword,
            level=validated.level.value,
            feed_name=feed_name,
            escalation=enriched.escalation_recommended,
        )

        return enriched


class TemporalAnalyzer:
    """
    Analyzes temporal patterns and detects duplicates.

    Identifies:
    - Activity patterns by hour/day
    - Trends (increasing/decreasing)
    - Peak times
    - Duplicate/similar data
    """

    def __init__(self):
        """Initialize analyzer."""
        logger.info("temporal_analyzer_initialized")

    def detect_duplicates(
        self, items: List[Tuple[datetime, str]], time_window_seconds: int = 30
    ) -> List[Tuple[int, int]]:
        """
        Detect duplicate/similar items within time window.

        Args:
            items: List of (timestamp, text) tuples
            time_window_seconds: Window for duplicate detection

        Returns:
            List of (original_idx, duplicate_idx) pairs
        """
        duplicates = []

        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                time_i, text_i = items[i]
                time_j, text_j = items[j]

                # Check time window
                if (time_j - time_i).total_seconds() > time_window_seconds:
                    break

                # Check if same text
                if text_i == text_j:
                    duplicates.append((i, j))

        return duplicates

    def analyze_activity_pattern(
        self, timestamps: List[datetime], period_hours: int = 24
    ) -> Dict[int, int]:
        """
        Analyze activity by hour of day.

        Args:
            timestamps: List of event timestamps
            period_hours: Hours to analyze (default 24)

        Returns:
            Dict mapping hour of day to event count
        """
        hourly_count: dict = defaultdict(int)

        for ts in timestamps:
            hour = ts.hour
            hourly_count[hour] += 1

        return dict(hourly_count)

    def calculate_trend(self, values: List[Tuple[datetime, int]], window_minutes: int = 60) -> str:
        """
        Calculate trend (increasing, decreasing, stable).

        Args:
            values: List of (timestamp, count) tuples
            window_minutes: Window for trend calculation

        Returns:
            'increasing', 'decreasing', or 'stable'
        """
        if len(values) < 2:
            return "stable"

        # Compare recent vs previous
        now = datetime.utcnow()
        recent = sum(v for ts, v in values if (now - ts).total_seconds() < window_minutes * 60)
        previous = sum(
            v
            for ts, v in values
            if window_minutes * 60 <= (now - ts).total_seconds() < window_minutes * 120
        )

        if previous == 0:
            return "stable"

        trend_ratio = recent / previous

        if trend_ratio > 1.2:
            return "increasing"
        elif trend_ratio < 0.8:
            return "decreasing"
        else:
            return "stable"


__all__ = [
    "EnrichedTranscription",
    "EnrichedAlert",
    "TranscriptionEnricher",
    "AlertEnricher",
    "TemporalAnalyzer",
]
