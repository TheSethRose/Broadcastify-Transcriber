"""
Alert Detection & Keyword Matching Module

Detects weather and emergency keywords with confidence scoring.

Classes:
- KeywordMatcher: Case-insensitive keyword matching with confidence scoring
"""

import re
from typing import List, Optional

import structlog

from core.models import AlertLevel, AlertResult

logger = structlog.get_logger()


class KeywordMatcher:
    """
    Detects keywords in transcribed text for weather and emergency alerts.

    Features:
    - Case-insensitive regex matching
    - Confidence scoring based on keyword type
    - Alert severity classification (INFO, WARNING, CRITICAL)
    - Fuzzy matching for common variations

    Attributes:
        keywords: Dict mapping keywords to severity levels and patterns
        min_confidence: Minimum confidence threshold (0-1)
    """

    # Predefined keyword sets by severity
    CRITICAL_KEYWORDS = {
        "tornado": ["tornado", "twister", "funnel cloud"],
        "severe": ["severe thunderstorm", "severe weather"],
        "warning": ["warning", "severe", "immediate"],
        "structure fire": ["structure fire", "building fire", "large fire"],
        "flooding": ["flood", "flash flood", "rising water"],
    }

    WARNING_KEYWORDS = {
        "thunderstorm": ["thunderstorm", "severe ts", "tstorm"],
        "weather alert": ["weather alert", "weather warning"],
        "heavy rain": ["heavy rain", "torrential rain"],
        "high wind": ["high wind", "wind advisory", "gusty wind"],
        "hail": ["hail", "large hail"],
        "lightning": ["lightning", "lightning strike"],
    }

    INFO_KEYWORDS = {
        "weather": ["weather", "forecast", "conditions"],
        "traffic": ["traffic", "accident", "disabled vehicle"],
        "fire": ["fire", "brush fire", "small fire"],
        "incident": ["incident", "emergency", "response"],
    }

    def __init__(self, min_confidence: float = 0.5, custom_keywords: Optional[dict] = None):
        """
        Initialize KeywordMatcher.

        Args:
            min_confidence: Minimum confidence threshold for alerts (0-1)
            custom_keywords: Optional custom keyword set (overrides defaults)
        """
        self.min_confidence = min_confidence

        # Build keyword index
        self.keywords: dict = {}
        self._build_keyword_index()

        # Add custom keywords if provided
        if custom_keywords:
            self._add_custom_keywords(custom_keywords)

        logger.info(
            "keyword_matcher_initialized",
            total_keywords=len(self.keywords),
            min_confidence=min_confidence,
            custom_keywords=bool(custom_keywords),
        )

    def _build_keyword_index(self) -> None:
        """Build regex patterns for efficient keyword matching."""
        # Index keywords by severity
        for keyword, patterns in self.CRITICAL_KEYWORDS.items():
            self.keywords[keyword] = {
                "patterns": patterns,
                "level": AlertLevel.CRITICAL,
                "base_confidence": 0.95,
            }

        for keyword, patterns in self.WARNING_KEYWORDS.items():
            self.keywords[keyword] = {
                "patterns": patterns,
                "level": AlertLevel.WARNING,
                "base_confidence": 0.80,
            }

        for keyword, patterns in self.INFO_KEYWORDS.items():
            self.keywords[keyword] = {
                "patterns": patterns,
                "level": AlertLevel.INFO,
                "base_confidence": 0.65,
            }

    def _add_custom_keywords(self, custom_keywords: dict) -> None:
        """
        Add custom keywords to matcher.

        Args:
            custom_keywords: Dict with format:
                {
                    'keyword_name': {
                        'patterns': [...],
                        'level': AlertLevel.WARNING,
                        'base_confidence': 0.8
                    }
                }
        """
        for keyword, config in custom_keywords.items():
            self.keywords[keyword] = config

        logger.info(
            "custom_keywords_added", count=len(custom_keywords), total_keywords=len(self.keywords)
        )

    def match(self, text: str) -> List[AlertResult]:
        """
        Find all keyword matches in text.

        Args:
            text: Transcribed text to search

        Returns:
            List[AlertResult]: Detected alerts sorted by severity
        """
        alerts = []
        text_lower = text.lower()

        try:
            for keyword, config in self.keywords.items():
                patterns = config["patterns"]
                level = config["level"]
                base_confidence = config["base_confidence"]

                # Check each pattern
                for pattern in patterns:
                    # Build regex with word boundaries
                    regex_pattern = r"\b" + re.escape(pattern) + r"\b"

                    if re.search(regex_pattern, text_lower, re.IGNORECASE):
                        # Calculate confidence based on pattern specificity
                        # Longer/more specific patterns get higher confidence
                        pattern_confidence = min(base_confidence + (len(pattern) / 100), 1.0)

                        # Only include if meets threshold
                        if pattern_confidence >= self.min_confidence:
                            alert = AlertResult(
                                keyword=keyword,
                                level=level,
                                confidence=pattern_confidence,
                                transcription_text=text,
                            )
                            alerts.append(alert)

                            logger.debug(
                                "keyword_match_detected",
                                keyword=keyword,
                                pattern=pattern,
                                level=level.value,
                                confidence=pattern_confidence,
                            )

                            # Break after first pattern match for this keyword
                            break

            # Sort by severity level (CRITICAL > WARNING > INFO)
            severity_order = {AlertLevel.CRITICAL: 0, AlertLevel.WARNING: 1, AlertLevel.INFO: 2}
            alerts.sort(key=lambda a: severity_order[a.level])

            if alerts:
                logger.info(
                    "keyword_matches_found",
                    count=len(alerts),
                    critical=sum(1 for a in alerts if a.level == AlertLevel.CRITICAL),
                    warning=sum(1 for a in alerts if a.level == AlertLevel.WARNING),
                    info=sum(1 for a in alerts if a.level == AlertLevel.INFO),
                )

            return alerts

        except Exception as e:
            logger.error(
                "keyword_matching_error", error=str(e), text_length=len(text), exc_info=True
            )
            return []

    def match_single(self, text: str) -> Optional[AlertResult]:
        """
        Find first (highest severity) keyword match in text.

        Args:
            text: Transcribed text to search

        Returns:
            AlertResult: First alert found, or None
        """
        alerts = self.match(text)
        return alerts[0] if alerts else None

    def has_critical_keyword(self, text: str) -> bool:
        """
        Check if text contains any CRITICAL level keywords.

        Args:
            text: Transcribed text to search

        Returns:
            bool: True if critical keyword found
        """
        alerts = self.match(text)
        return any(a.level == AlertLevel.CRITICAL for a in alerts)

    def has_warning_keyword(self, text: str) -> bool:
        """
        Check if text contains any WARNING level keywords.

        Args:
            text: Transcribed text to search

        Returns:
            bool: True if warning keyword found
        """
        alerts = self.match(text)
        return any(a.level in [AlertLevel.CRITICAL, AlertLevel.WARNING] for a in alerts)

    def extract_keywords_by_level(self, text: str, level: AlertLevel) -> List[str]:
        """
        Extract all keywords of specific severity level.

        Args:
            text: Transcribed text to search
            level: Alert level to filter by

        Returns:
            List[str]: Matching keywords
        """
        alerts = self.match(text)
        return [a.keyword for a in alerts if a.level == level]

    def get_status(self) -> dict:
        """
        Get matcher status information.

        Returns:
            dict: Status including keyword counts by severity
        """
        critical_count = sum(
            1 for kw, cfg in self.keywords.items() if cfg["level"] == AlertLevel.CRITICAL
        )
        warning_count = sum(
            1 for kw, cfg in self.keywords.items() if cfg["level"] == AlertLevel.WARNING
        )
        info_count = sum(1 for kw, cfg in self.keywords.items() if cfg["level"] == AlertLevel.INFO)

        return {
            "total_keywords": len(self.keywords),
            "critical": critical_count,
            "warning": warning_count,
            "info": info_count,
            "min_confidence": self.min_confidence,
        }

    def __repr__(self) -> str:
        stats = self.get_status()
        return f"<KeywordMatcher(total={stats['total_keywords']}, critical={stats['critical']}, warning={stats['warning']}, info={stats['info']})>"


__all__ = ["KeywordMatcher"]
