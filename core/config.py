"""
core/config.py
==============
Configuration loading and validation for Phase 5 CLI.

Loads feeds.json configuration and validates all settings.

Classes:
    - FeedConfig: Single feed configuration
    - SystemConfig: Overall system configuration
    - ConfigLoader: Load and validate configuration
"""

import json
import os
from typing import List, Optional, Dict
from pathlib import Path

import structlog
from pydantic import BaseModel, Field, field_validator

logger = structlog.get_logger()


class FeedConfig(BaseModel):
    """Single feed configuration."""

    name: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=10, max_length=1000)
    keywords: List[str] = Field(default_factory=list)
    active: bool = Field(default=True)
    id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate feed name."""
        if not v or not v.strip():
            raise ValueError("Feed name cannot be empty")
        return v.strip()

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Validate feed URL."""
        if not v or not v.strip():
            raise ValueError("Feed URL cannot be empty")
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("Feed URL must start with http:// or https://")
        return v.strip()

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, v: List[str]) -> List[str]:
        """Validate keywords."""
        if not v:
            return v

        # Check each keyword
        for keyword in v:
            if not keyword or not keyword.strip():
                raise ValueError("Keywords cannot be empty strings")

        # Return lowercase keywords
        return [kw.lower().strip() for kw in v]


class SystemConfig(BaseModel):
    """System-wide configuration."""

    feeds: List[FeedConfig] = Field(default_factory=list)
    max_feeds: int = Field(default=3, ge=1, le=10)
    batch_size: int = Field(default=100, ge=10, le=10000)
    db_url: Optional[str] = None
    log_level: str = Field(default="INFO")

    def get_active_feeds(self) -> List[FeedConfig]:
        """Get only active feeds."""
        return [f for f in self.feeds if f.active]

    def validate_feeds(self) -> None:
        """Validate feed configuration."""
        if not self.feeds:
            raise ValueError("At least one feed must be configured")

        active = self.get_active_feeds()
        if not active:
            raise ValueError("At least one feed must be active")

        if len(active) > self.max_feeds:
            raise ValueError(f"Too many feeds ({len(active)}) - max is {self.max_feeds}")

        # Check for duplicates
        names = [f.name for f in self.feeds]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate feed names detected")

        urls = [f.url for f in self.feeds]
        if len(urls) != len(set(urls)):
            raise ValueError("Duplicate feed URLs detected")


class ConfigLoader:
    """Load and validate configuration from files."""

    def __init__(self):
        """Initialize config loader."""
        logger.info("config_loader_initialized")

    def load_from_file(self, config_path: str) -> SystemConfig:
        """
        Load configuration from JSON file.

        Args:
            config_path: Path to feeds.json

        Returns:
            SystemConfig object

        Raises:
            FileNotFoundError: If config file not found
            ValueError: If configuration invalid
        """
        path = Path(config_path)

        if not path.exists():
            error_msg = f"Configuration file not found: {config_path}"
            logger.error("config_load_error", error=error_msg)
            raise FileNotFoundError(error_msg)

        try:
            with open(path, "r") as f:
                config_data = json.load(f)
        except json.JSONDecodeError as e:
            error_msg = f"Invalid JSON in configuration file: {e}"
            logger.error("config_json_error", error=error_msg)
            raise ValueError(error_msg)

        # Handle array of feeds (common format)
        if isinstance(config_data, list):
            config_data = {"feeds": config_data}

        try:
            config = SystemConfig(**config_data)
        except Exception as e:
            error_msg = f"Configuration validation failed: {e}"
            logger.error("config_validation_error", error=error_msg)
            raise ValueError(error_msg)

        # Validate feeds
        try:
            config.validate_feeds()
        except ValueError as e:
            logger.error("feed_validation_error", error=str(e))
            raise

        logger.info(
            "config_loaded",
            feeds_total=len(config.feeds),
            feeds_active=len(config.get_active_feeds()),
            path=config_path,
        )

        return config

    def load_from_env(self) -> SystemConfig:
        """
        Load configuration from environment variables.

        Returns:
            SystemConfig object
        """
        # Get config file path from env or use default
        config_file = os.getenv("BROADCASTIFY_CONFIG", "config/feeds.json")

        return self.load_from_file(config_file)

    def validate_and_get_active_feeds(self, config: SystemConfig) -> List[FeedConfig]:
        """
        Validate configuration and get active feeds.

        Args:
            config: SystemConfig object

        Returns:
            List of active FeedConfig objects

        Raises:
            ValueError: If no active feeds
        """
        active_feeds = config.get_active_feeds()

        if not active_feeds:
            raise ValueError("No active feeds configured")

        logger.info("active_feeds_retrieved", count=len(active_feeds))

        return active_feeds


__all__ = [
    "FeedConfig",
    "SystemConfig",
    "ConfigLoader",
]
