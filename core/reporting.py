"""
core/reporting.py
=================
Reporting models and generation for Phase 4.

Provides structured reports for transcriptions, alerts, and feeds.

Classes:
    - TranscriptionBatch: Multiple transcription segments
    - AlertReport: Grouped alerts with summary
    - FeedReport: Per-feed statistics
    - DailyReport: Daily summary
    - ReportGenerator: Generate reports from data
"""

from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict

import structlog
from pydantic import BaseModel, Field

from core.models import AlertLevel

logger = structlog.get_logger()


class TranscriptionBatch(BaseModel):
    """
    Batch of transcription segments with statistics.
    """

    segments: List[Dict] = Field(default_factory=list)
    count: int = Field(default=0)
    avg_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    avg_quality_score: float = Field(default=0.0, ge=0.0, le=100.0)
    total_duration: float = Field(default=0.0, ge=0.0)
    min_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    max_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    time_start: Optional[datetime] = None
    time_end: Optional[datetime] = None

    def calculate_stats(self):
        """Calculate statistics from segments."""
        if not self.segments:
            return

        self.count = len(self.segments)

        confidences = [s.get("confidence", 0.5) for s in self.segments]
        qualities = [s.get("quality_score", 0) for s in self.segments]
        durations = [s.get("duration", 0) for s in self.segments]

        self.avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        self.avg_quality_score = sum(qualities) / len(qualities) if qualities else 0.0
        self.total_duration = sum(durations)
        self.min_confidence = min(confidences) if confidences else 1.0
        self.max_confidence = max(confidences) if confidences else 0.0


class AlertReport(BaseModel):
    """
    Report of grouped alerts with summary.
    """

    alerts: List[Dict] = Field(default_factory=list)
    count_total: int = Field(default=0)
    count_critical: int = Field(default=0)
    count_warning: int = Field(default=0)
    count_info: int = Field(default=0)
    avg_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    top_keywords: List[Dict] = Field(default_factory=list)
    time_start: Optional[datetime] = None
    time_end: Optional[datetime] = None

    def calculate_stats(self):
        """Calculate statistics from alerts."""
        if not self.alerts:
            return

        self.count_total = len(self.alerts)

        # Count by level
        for alert in self.alerts:
            level = alert.get("level", "INFO")
            if level == "CRITICAL":
                self.count_critical += 1
            elif level == "WARNING":
                self.count_warning += 1
            else:
                self.count_info += 1

        # Average confidence
        confidences = [a.get("confidence", 0.5) for a in self.alerts]
        self.avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

        # Top keywords
        keyword_counts = defaultdict(int)
        for alert in self.alerts:
            keyword = alert.get("keyword", "unknown")
            keyword_counts[keyword] += 1

        self.top_keywords = [
            {"keyword": k, "count": v}
            for k, v in sorted(keyword_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        ]


class FeedReport(BaseModel):
    """
    Report of feed statistics and trends.
    """

    feed_id: int
    feed_name: str
    transcription_count: int = Field(default=0)
    alert_count: int = Field(default=0)
    avg_transcription_confidence: float = Field(default=0.0)
    avg_transcription_quality: float = Field(default=0.0)
    avg_alert_confidence: float = Field(default=0.0)
    status: str = Field(default="active")  # active, inactive, error
    trend: str = Field(default="stable")  # increasing, decreasing, stable
    last_update: Optional[datetime] = None
    uptime_percentage: float = Field(default=100.0)


class DailyReport(BaseModel):
    """
    Daily summary report.
    """

    date: datetime
    total_transcriptions: int = Field(default=0)
    total_alerts: int = Field(default=0)
    feeds_active: int = Field(default=0)
    feeds_total: int = Field(default=0)
    avg_quality: float = Field(default=0.0)
    critical_alerts: int = Field(default=0)
    warnings: int = Field(default=0)
    feed_reports: List[FeedReport] = Field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "date": self.date.isoformat(),
            "total_transcriptions": self.total_transcriptions,
            "total_alerts": self.total_alerts,
            "feeds_active": self.feeds_active,
            "feeds_total": self.feeds_total,
            "avg_quality": self.avg_quality,
            "critical_alerts": self.critical_alerts,
            "warnings": self.warnings,
        }


class ReportGenerator:
    """
    Generates reports from validated and enriched data.
    """

    def __init__(self, cache_enabled: bool = True):
        """
        Initialize report generator.

        Args:
            cache_enabled: Whether to cache report results
        """
        self.cache_enabled = cache_enabled
        self.cache: dict = {}
        logger.info("report_generator_initialized", cache_enabled=cache_enabled)

    def generate_transcription_batch(
        self,
        segments: List[Dict],
        time_start: Optional[datetime] = None,
        time_end: Optional[datetime] = None,
    ) -> TranscriptionBatch:
        """
        Generate batch report for transcriptions.

        Args:
            segments: List of transcription segments
            time_start: Start time filter
            time_end: End time filter

        Returns:
            TranscriptionBatch report
        """
        batch = TranscriptionBatch(time_start=time_start, time_end=time_end)

        # Filter by time if specified
        filtered_segments = segments
        if time_start or time_end:
            filtered_segments = self._filter_by_time(segments, time_start, time_end)

        batch.segments = filtered_segments
        batch.calculate_stats()

        logger.info(
            "transcription_batch_generated",
            count=batch.count,
            avg_confidence=batch.avg_confidence,
            avg_quality=batch.avg_quality_score,
        )

        return batch

    def generate_alert_report(
        self,
        alerts: List[Dict],
        time_start: Optional[datetime] = None,
        time_end: Optional[datetime] = None,
        severity_filter: Optional[str] = None,
    ) -> AlertReport:
        """
        Generate report for alerts.

        Args:
            alerts: List of alerts
            time_start: Start time filter
            time_end: End time filter
            severity_filter: Filter by severity (CRITICAL, WARNING, INFO)

        Returns:
            AlertReport
        """
        report = AlertReport(time_start=time_start, time_end=time_end)

        # Filter by time
        filtered_alerts = alerts
        if time_start or time_end:
            filtered_alerts = self._filter_by_time(alerts, time_start, time_end)

        # Filter by severity
        if severity_filter:
            filtered_alerts = [a for a in filtered_alerts if a.get("level") == severity_filter]

        report.alerts = filtered_alerts
        report.calculate_stats()

        logger.info(
            "alert_report_generated",
            total=report.count_total,
            critical=report.count_critical,
            warning=report.count_warning,
        )

        return report

    def generate_daily_report(
        self, date: datetime, transcriptions: List[Dict], alerts: List[Dict], feeds: List[Dict]
    ) -> DailyReport:
        """
        Generate daily summary report.

        Args:
            date: Date for report
            transcriptions: Transcription list
            alerts: Alert list
            feeds: Feed list

        Returns:
            DailyReport
        """
        # Get start and end of day
        day_start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)

        # Filter to today
        today_trans = self._filter_by_time(transcriptions, day_start, day_end)
        today_alerts = self._filter_by_time(alerts, day_start, day_end)

        # Generate feed reports
        feed_reports = []
        for feed in feeds:
            feed_id = feed.get("id")
            feed_name = feed.get("name", "unknown")

            feed_trans = [t for t in today_trans if t.get("feed_id") == feed_id]
            feed_alerts = [a for a in today_alerts if a.get("feed_id") == feed_id]

            feed_report = FeedReport(
                feed_id=feed_id,
                feed_name=feed_name,
                transcription_count=len(feed_trans),
                alert_count=len(feed_alerts),
                status="active" if len(feed_trans) > 0 else "inactive",
            )

            if feed_trans:
                confidences = [t.get("confidence", 0) for t in feed_trans]
                qualities = [t.get("quality_score", 0) for t in feed_trans]
                feed_report.avg_transcription_confidence = sum(confidences) / len(confidences)
                feed_report.avg_transcription_quality = sum(qualities) / len(qualities)

            if feed_alerts:
                confidences = [a.get("confidence", 0) for a in feed_alerts]
                feed_report.avg_alert_confidence = sum(confidences) / len(confidences)

            feed_reports.append(feed_report)

        # Build daily report
        report = DailyReport(
            date=day_start,
            total_transcriptions=len(today_trans),
            total_alerts=len(today_alerts),
            feeds_active=sum(1 for f in feed_reports if f.status == "active"),
            feeds_total=len(feed_reports),
            feed_reports=feed_reports,
        )

        # Calculate overall quality
        if today_trans:
            qualities = [t.get("quality_score", 0) for t in today_trans]
            report.avg_quality = sum(qualities) / len(qualities)

        # Count alerts by severity
        for alert in today_alerts:
            level = alert.get("level", "INFO")
            if level == "CRITICAL":
                report.critical_alerts += 1
            elif level == "WARNING":
                report.warnings += 1

        logger.info(
            "daily_report_generated",
            date=date.date(),
            transcriptions=report.total_transcriptions,
            alerts=report.total_alerts,
            critical=report.critical_alerts,
        )

        return report

    def _filter_by_time(
        self, items: List[Dict], time_start: Optional[datetime], time_end: Optional[datetime]
    ) -> List[Dict]:
        """Filter items by time range."""
        filtered = items

        if time_start:
            filtered = [i for i in filtered if self._get_timestamp(i) >= time_start]

        if time_end:
            filtered = [i for i in filtered if self._get_timestamp(i) <= time_end]

        return filtered

    @staticmethod
    def _get_timestamp(item: Dict) -> datetime:
        """Extract timestamp from item."""
        for field in ["timestamp", "created_at", "validated_at", "enriched_at"]:
            if field in item:
                ts = item[field]
                if isinstance(ts, datetime):
                    return ts
                elif isinstance(ts, str):
                    return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return datetime.utcnow()


__all__ = [
    "TranscriptionBatch",
    "AlertReport",
    "FeedReport",
    "DailyReport",
    "ReportGenerator",
]
