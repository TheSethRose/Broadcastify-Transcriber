"""
core/serialization.py
======================
Serialization layer for converting data to multiple formats.

Supports JSON, CSV, and database serialization with round-trip compatibility.

Classes:
    - Serializer: Abstract base class
    - JSONSerializer: JSON format
    - CSVSerializer: CSV format
    - DatabaseSerializer: ORM model conversion
"""

import json
import csv
from abc import ABC, abstractmethod
from io import StringIO
from typing import Any, Dict, List, Optional
from datetime import datetime

import structlog

logger = structlog.get_logger()


class Serializer(ABC):
    """Abstract base class for serializers."""

    @abstractmethod
    def serialize(self, data: Any) -> Any:
        """Serialize data."""
        pass

    @abstractmethod
    def deserialize(self, data: Any) -> Any:
        """Deserialize data."""
        pass


class JSONSerializer(Serializer):
    """JSON serialization for Pydantic models and dicts."""

    def __init__(self, indent: Optional[int] = 2):
        """
        Initialize JSON serializer.

        Args:
            indent: JSON indentation level (None for compact)
        """
        self.indent = indent
        logger.info("json_serializer_initialized", indent=indent)

    def serialize(self, data: Any) -> str:
        """
        Serialize data to JSON string.

        Args:
            data: Data to serialize (dict, Pydantic model, list)

        Returns:
            JSON string
        """
        try:
            # Handle Pydantic models
            if hasattr(data, "model_dump"):
                data_dict = data.model_dump()
            elif hasattr(data, "dict"):
                data_dict = data.dict()
            elif hasattr(data, "to_dict"):
                data_dict = data.to_dict()
            else:
                data_dict = data

            # Convert datetime objects to ISO format
            def default_handler(obj):
                if isinstance(obj, datetime):
                    return obj.isoformat()
                raise TypeError(f"Object of type {type(obj)} is not JSON serializable")

            return json.dumps(data_dict, indent=self.indent, default=default_handler)

        except Exception as e:
            logger.error("json_serialize_error", error=str(e), exc_info=True)
            raise

    def serialize_batch(self, data: List[Any]) -> str:
        """
        Serialize batch of data to JSON array.

        Args:
            data: List of data items

        Returns:
            JSON string (array)
        """
        return json.dumps(
            [self.serialize(item) if isinstance(item, (dict, str)) else item for item in data]
        )

    def deserialize(self, json_str: str) -> Dict:
        """
        Deserialize JSON string to dict.

        Args:
            json_str: JSON string

        Returns:
            Dictionary
        """
        try:
            return json.loads(json_str)
        except Exception as e:
            logger.error("json_deserialize_error", error=str(e))
            raise


class CSVSerializer(Serializer):
    """CSV serialization for tabular data."""

    def __init__(self, delimiter: str = ",", quotechar: str = '"'):
        """
        Initialize CSV serializer.

        Args:
            delimiter: CSV delimiter
            quotechar: CSV quote character
        """
        self.delimiter = delimiter
        self.quotechar = quotechar
        logger.info("csv_serializer_initialized", delimiter=delimiter)

    def serialize(self, data: List[Dict]) -> str:
        """
        Serialize list of dicts to CSV string.

        Args:
            data: List of dictionaries

        Returns:
            CSV string
        """
        if not data:
            return ""

        try:
            output = StringIO()

            # Get fieldnames from first item
            fieldnames = list(data[0].keys())

            writer = csv.DictWriter(
                output, fieldnames=fieldnames, delimiter=self.delimiter, quotechar=self.quotechar
            )

            writer.writeheader()

            for row in data:
                # Convert complex types to strings
                row_clean = {}
                for k, v in row.items():
                    if isinstance(v, (list, dict)):
                        row_clean[k] = json.dumps(v)
                    elif isinstance(v, datetime):
                        row_clean[k] = v.isoformat()
                    else:
                        row_clean[k] = str(v) if v is not None else ""

                writer.writerow(row_clean)

            return output.getvalue()

        except Exception as e:
            logger.error("csv_serialize_error", error=str(e))
            raise

    def deserialize(self, csv_str: str) -> List[Dict]:
        """
        Deserialize CSV string to list of dicts.

        Args:
            csv_str: CSV string

        Returns:
            List of dictionaries
        """
        try:
            input_stream = StringIO(csv_str)
            reader = csv.DictReader(
                input_stream, delimiter=self.delimiter, quotechar=self.quotechar
            )
            return list(reader)
        except Exception as e:
            logger.error("csv_deserialize_error", error=str(e))
            raise


class DatabaseSerializer(Serializer):
    """
    Serialization for database ORM models.

    Converts between Pydantic models and SQLAlchemy ORM models.
    """

    def __init__(self):
        """Initialize database serializer."""
        logger.info("database_serializer_initialized")

    def serialize(self, pydantic_model: Any) -> Dict:
        """
        Convert Pydantic model to dict suitable for database.

        Args:
            pydantic_model: Pydantic model instance

        Returns:
            Dictionary for database insertion
        """
        try:
            if hasattr(pydantic_model, "model_dump"):
                return pydantic_model.model_dump(exclude_unset=True)
            elif hasattr(pydantic_model, "dict"):
                return pydantic_model.dict(exclude_unset=True)
            elif hasattr(pydantic_model, "to_dict"):
                return pydantic_model.to_dict()
            else:
                return dict(pydantic_model)
        except Exception as e:
            logger.error("database_serialize_error", error=str(e))
            raise

    def deserialize(self, orm_model: Any) -> Dict:
        """
        Convert SQLAlchemy ORM model to dict.

        Args:
            orm_model: SQLAlchemy model instance

        Returns:
            Dictionary representation
        """
        try:
            result = {}
            for column in orm_model.__table__.columns:
                value = getattr(orm_model, column.name)
                result[column.name] = value
            return result
        except Exception as e:
            logger.error("database_deserialize_error", error=str(e))
            raise

    def to_orm_dict(self, validated_data: Dict) -> Dict:
        """
        Convert validated data to ORM-compatible dict.

        Args:
            validated_data: Validated data dictionary

        Returns:
            ORM-compatible dictionary
        """
        orm_dict = validated_data.copy()

        # Remove fields that shouldn't go to database
        for field in [
            "is_valid",
            "validation_errors",
            "validated_at",
            "enriched_at",
            "entities",
            "classification",
        ]:
            orm_dict.pop(field, None)

        return orm_dict


class ExportFormatter:
    """Formats data for export to various destinations."""

    @staticmethod
    def to_html_table(data: List[Dict], title: str = "") -> str:
        """
        Convert data to HTML table.

        Args:
            data: List of dictionaries
            title: Table title

        Returns:
            HTML string
        """
        if not data:
            return "<p>No data</p>"

        html_parts = []

        if title:
            html_parts.append(f"<h2>{title}</h2>")

        html_parts.append('<table border="1" cellpadding="5" cellspacing="0">')

        # Header
        headers = list(data[0].keys())
        html_parts.append("<thead><tr>")
        for header in headers:
            html_parts.append(f"<th>{header}</th>")
        html_parts.append("</tr></thead>")

        # Body
        html_parts.append("<tbody>")
        for row in data:
            html_parts.append("<tr>")
            for header in headers:
                value = row.get(header, "")
                if isinstance(value, (list, dict)):
                    value = json.dumps(value)
                html_parts.append(f"<td>{value}</td>")
            html_parts.append("</tr>")
        html_parts.append("</tbody>")

        html_parts.append("</table>")

        return "\n".join(html_parts)

    @staticmethod
    def to_markdown_table(data: List[Dict]) -> str:
        """
        Convert data to Markdown table.

        Args:
            data: List of dictionaries

        Returns:
            Markdown string
        """
        if not data:
            return "| No data |"

        headers = list(data[0].keys())

        lines = []

        # Header
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")

        # Rows
        for row in data:
            values = []
            for header in headers:
                value = row.get(header, "")
                if isinstance(value, (list, dict)):
                    value = json.dumps(value)
                values.append(str(value))
            lines.append("| " + " | ".join(values) + " |")

        return "\n".join(lines)


__all__ = [
    "Serializer",
    "JSONSerializer",
    "CSVSerializer",
    "DatabaseSerializer",
    "ExportFormatter",
]
