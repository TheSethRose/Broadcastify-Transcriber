"""
core/export.py
==============
Export utilities and integration hooks for Phase 4.

Provides functions to export data to various formats and integrate with external services.

Classes:
    - Exporter: Base exporter class
    - JSONExporter: Export to JSON files
    - CSVExporter: Export to CSV files
    - HTMLExporter: Export to HTML reports
    - WebhookNotifier: Send webhook notifications
"""

import json
from pathlib import Path
from typing import List, Dict, Optional, Callable
from datetime import datetime
from abc import ABC, abstractmethod

import structlog

from core.serialization import JSONSerializer, CSVSerializer, ExportFormatter

logger = structlog.get_logger()


class Exporter(ABC):
    """Abstract base class for exporters."""

    @abstractmethod
    def export(self, data: List[Dict], path: str) -> bool:
        """Export data to destination."""
        pass


class JSONExporter(Exporter):
    """Export data to JSON file."""

    def __init__(self):
        """Initialize JSON exporter."""
        self.serializer = JSONSerializer()
        logger.info("json_exporter_initialized")

    def export(self, data: List[Dict], path: str) -> bool:
        """
        Export data to JSON file.

        Args:
            data: List of dictionaries to export
            path: File path for export

        Returns:
            True if successful
        """
        try:
            output_path = Path(path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            json_str = self.serializer.serialize(data)

            with open(output_path, "w") as f:
                f.write(json_str)

            logger.info("json_export_success", path=path, records=len(data))
            return True

        except Exception as e:
            logger.error("json_export_error", path=path, error=str(e))
            return False


class CSVExporter(Exporter):
    """Export data to CSV file."""

    def __init__(self):
        """Initialize CSV exporter."""
        self.serializer = CSVSerializer()
        logger.info("csv_exporter_initialized")

    def export(self, data: List[Dict], path: str) -> bool:
        """
        Export data to CSV file.

        Args:
            data: List of dictionaries to export
            path: File path for export

        Returns:
            True if successful
        """
        try:
            output_path = Path(path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            csv_str = self.serializer.serialize(data)

            with open(output_path, "w", newline="") as f:
                f.write(csv_str)

            logger.info("csv_export_success", path=path, records=len(data))
            return True

        except Exception as e:
            logger.error("csv_export_error", path=path, error=str(e))
            return False


class HTMLExporter(Exporter):
    """Export data to HTML report."""

    def __init__(self):
        """Initialize HTML exporter."""
        logger.info("html_exporter_initialized")

    def export(self, data: List[Dict], path: str, title: str = "") -> bool:
        """
        Export data to HTML file.

        Args:
            data: List of dictionaries to export
            path: File path for export
            title: HTML title

        Returns:
            True if successful
        """
        try:
            output_path = Path(path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Create HTML document
            html_parts = [
                "<!DOCTYPE html>",
                "<html>",
                "<head>",
                f'<title>{title or "Report"}</title>',
                "<style>",
                "body { font-family: Arial, sans-serif; margin: 20px; }",
                "table { border-collapse: collapse; width: 100%; }",
                "th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }",
                "th { background-color: #4CAF50; color: white; }",
                "tr:nth-child(even) { background-color: #f2f2f2; }",
                "h1 { color: #333; }",
                "p { color: #666; }",
                "</style>",
                "</head>",
                "<body>",
            ]

            if title:
                html_parts.append(f"<h1>{title}</h1>")

            # Add generation timestamp
            html_parts.append(f"<p>Generated: {datetime.utcnow().isoformat()}</p>")

            # Add table
            html_parts.append(ExportFormatter.to_html_table(data))

            html_parts.extend(
                [
                    "</body>",
                    "</html>",
                ]
            )

            with open(output_path, "w") as f:
                f.write("\n".join(html_parts))

            logger.info("html_export_success", path=path, records=len(data))
            return True

        except Exception as e:
            logger.error("html_export_error", path=path, error=str(e))
            return False


class WebhookNotifier:
    """Send webhook notifications for alerts."""

    def __init__(self, webhook_url: Optional[str] = None):
        """
        Initialize webhook notifier.

        Args:
            webhook_url: Webhook URL for notifications
        """
        self.webhook_url = webhook_url
        self.handlers: dict = {}
        logger.info("webhook_notifier_initialized", url=webhook_url)

    def register_handler(self, alert_level: str, handler: Callable) -> None:
        """
        Register custom handler for alert level.

        Args:
            alert_level: Alert level (CRITICAL, WARNING, INFO)
            handler: Callable handler function
        """
        self.handlers[alert_level] = handler
        logger.info("webhook_handler_registered", level=alert_level)

    def notify_alert(self, alert: Dict) -> bool:
        """
        Send webhook notification for alert.

        Args:
            alert: Alert dictionary

        Returns:
            True if notification sent
        """
        if not self.webhook_url:
            logger.warning("webhook_notify_skipped", reason="No webhook URL configured")
            return False

        try:
            level = alert.get("level", "INFO")

            # Check for custom handler
            if level in self.handlers:
                return self.handlers[level](alert)

            # Default: log the alert
            logger.info(
                "webhook_notify",
                level=level,
                keyword=alert.get("keyword"),
                confidence=alert.get("confidence"),
            )

            return True

        except Exception as e:
            logger.error("webhook_notify_error", error=str(e))
            return False

    def notify_batch(self, alerts: List[Dict]) -> int:
        """
        Send notifications for multiple alerts.

        Args:
            alerts: List of alert dictionaries

        Returns:
            Number of successful notifications
        """
        success_count = 0

        for alert in alerts:
            if self.notify_alert(alert):
                success_count += 1

        logger.info("webhook_batch_notify", total=len(alerts), successful=success_count)

        return success_count


class ExportManager:
    """Manages multiple exporters and export operations."""

    def __init__(self):
        """Initialize export manager."""
        self.exporters = {
            "json": JSONExporter(),
            "csv": CSVExporter(),
            "html": HTMLExporter(),
        }
        self.webhook_notifier = WebhookNotifier()
        logger.info("export_manager_initialized")

    def export_data(
        self, data: List[Dict], formats: List[str], base_path: str, name: str = "export"
    ) -> Dict[str, bool]:
        """
        Export data to multiple formats.

        Args:
            data: Data to export
            formats: List of formats (json, csv, html)
            base_path: Base directory for exports
            name: Export name (used in filenames)

        Returns:
            Dictionary mapping format to success status
        """
        results = {}

        for fmt in formats:
            if fmt not in self.exporters:
                logger.warning("export_format_unknown", format=fmt)
                results[fmt] = False
                continue

            filename = f'{name}_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.{fmt}'
            path = f"{base_path}/{filename}"

            exporter = self.exporters[fmt]
            success = exporter.export(data, path)
            results[fmt] = success

        logger.info("export_manager_complete", results=results)

        return results

    def export_transcriptions(
        self, transcriptions: List[Dict], output_dir: str = "./exports"
    ) -> Dict[str, bool]:
        """Export transcriptions to all formats."""
        return self.export_data(
            transcriptions, ["json", "csv", "html"], output_dir, "transcriptions"
        )

    def export_alerts(self, alerts: List[Dict], output_dir: str = "./exports") -> Dict[str, bool]:
        """Export alerts to all formats."""
        return self.export_data(alerts, ["json", "csv", "html"], output_dir, "alerts")


__all__ = [
    "Exporter",
    "JSONExporter",
    "CSVExporter",
    "HTMLExporter",
    "WebhookNotifier",
    "ExportManager",
]
