"""
Feed Configuration Loader

Loads and validates feed configuration from JSON files.

Functions:
- load_feeds_config: Load configuration from JSON file
"""

import json
import os
from pathlib import Path
from typing import List, Optional

import structlog
from pydantic import ValidationError

from core.models import FeedConfig, FeedKeyword, AlertLevel

logger = structlog.get_logger()


def load_feeds_config(config_path: str) -> List[FeedConfig]:
    """
    Load and validate feed configuration from JSON file.
    
    Args:
        config_path: Path to feeds.json configuration file
        
    Returns:
        List[FeedConfig]: List of validated feed configurations
        
    Raises:
        FileNotFoundError: If config file doesn't exist
        json.JSONDecodeError: If JSON is invalid
        ValidationError: If configuration doesn't match schema
    """
    logger.info('loading_feeds_config', config_path=config_path)
    
    # Validate file exists
    if not os.path.exists(config_path):
        error_msg = f"Feed configuration file not found: {config_path}"
        logger.error('config_file_not_found', config_path=config_path)
        raise FileNotFoundError(error_msg)
    
    # Resolve to absolute path
    config_path = str(Path(config_path).resolve())
    
    try:
        # Read JSON file
        with open(config_path, 'r') as f:
            data = json.load(f)
        
        logger.debug('config_file_loaded', config_path=config_path, feeds_count=len(data))
        
        # Validate and parse feeds
        feeds = []
        errors = []
        
        for idx, feed_data in enumerate(data):
            try:
                # Parse keywords
                keywords = []
                if 'keywords' in feed_data and feed_data['keywords']:
                    for kw_data in feed_data['keywords']:
                        try:
                            keyword = FeedKeyword(
                                keyword=kw_data.get('keyword'),
                                level=AlertLevel[kw_data.get('level', 'WARNING').upper()]
                            )
                            keywords.append(keyword)
                        except (KeyError, ValueError) as e:
                            logger.warning(
                                'invalid_keyword_entry',
                                feed_index=idx,
                                feed_name=feed_data.get('name'),
                                keyword_data=kw_data,
                                error=str(e)
                            )
                
                # Create feed config
                feed = FeedConfig(
                    name=feed_data.get('name'),
                    url=feed_data.get('url'),
                    keywords=keywords,
                    active=feed_data.get('active', True)
                )
                feeds.append(feed)
                
                logger.debug(
                    'feed_config_loaded',
                    feed_index=idx,
                    feed_name=feed.name,
                    keywords_count=len(keywords),
                    active=feed.active
                )
                
            except ValidationError as e:
                error_msg = f"Feed {idx} validation error: {e}"
                logger.error(
                    'feed_validation_error',
                    feed_index=idx,
                    feed_data=feed_data,
                    error=str(e)
                )
                errors.append(error_msg)
            except Exception as e:
                error_msg = f"Feed {idx} parsing error: {e}"
                logger.error(
                    'feed_parsing_error',
                    feed_index=idx,
                    feed_data=feed_data,
                    error=str(e)
                )
                errors.append(error_msg)
        
        # Log summary
        active_feeds = sum(1 for f in feeds if f.active)
        total_keywords = sum(len(f.keywords) for f in feeds)
        
        logger.info(
            'feeds_config_loaded_summary',
            total_feeds=len(feeds),
            active_feeds=active_feeds,
            total_keywords=total_keywords,
            errors=len(errors)
        )
        
        if errors:
            logger.warning(
                'feed_loading_errors',
                error_count=len(errors),
                errors=errors
            )
        
        return feeds
        
    except json.JSONDecodeError as e:
        logger.error(
            'config_json_error',
            config_path=config_path,
            error=str(e),
            line=e.lineno,
            column=e.colno
        )
        raise
    except Exception as e:
        logger.error(
            'config_loading_error',
            config_path=config_path,
            error=str(e),
            exc_info=True
        )
        raise


def filter_active_feeds(feeds: List[FeedConfig]) -> List[FeedConfig]:
    """
    Filter feed list to only active feeds.
    
    Args:
        feeds: List of all feeds
        
    Returns:
        List[FeedConfig]: Only active feeds
    """
    active = [f for f in feeds if f.active]
    
    logger.debug(
        'feeds_filtered',
        total=len(feeds),
        active=len(active),
        inactive=len(feeds) - len(active)
    )
    
    return active


def get_feed_by_name(feeds: List[FeedConfig], name: str) -> Optional[FeedConfig]:
    """
    Find feed by name.
    
    Args:
        feeds: List of feeds
        name: Feed name to search for
        
    Returns:
        FeedConfig: Feed if found, None otherwise
    """
    for feed in feeds:
        if feed.name.lower() == name.lower():
            return feed
    
    logger.warning('feed_not_found', name=name)
    return None


def get_keywords_by_level(feeds: List[FeedConfig], level: AlertLevel) -> dict:
    """
    Collect all keywords from feeds, grouped by level.
    
    Args:
        feeds: List of feeds
        level: Alert level to filter by
        
    Returns:
        dict: Keywords by feed name
    """
    keywords_by_feed = {}
    
    for feed in feeds:
        level_keywords = [kw.keyword for kw in feed.keywords if kw.level == level]
        if level_keywords:
            keywords_by_feed[feed.name] = level_keywords
    
    logger.debug(
        'keywords_filtered',
        level=level.value,
        feeds_with_keywords=len(keywords_by_feed)
    )
    
    return keywords_by_feed


def validate_feed_config(feed: FeedConfig) -> bool:
    """
    Validate feed configuration.
    
    Args:
        feed: Feed configuration to validate
        
    Returns:
        bool: True if valid
        
    Raises:
        ValueError: If invalid
    """
    if not feed.name or not feed.name.strip():
        raise ValueError("Feed name cannot be empty")
    
    if not feed.url or not feed.url.startswith(('http://', 'https://')):
        raise ValueError(f"Feed URL invalid: {feed.url}")
    
    if not feed.keywords:
        logger.warning(
            'feed_has_no_keywords',
            feed_name=feed.name,
            message='Feed will not trigger any alerts'
        )
    
    logger.debug('feed_validated', feed_name=feed.name)
    return True


def print_feed_summary(feeds: List[FeedConfig]) -> None:
    """
    Print human-readable summary of feeds configuration.
    
    Args:
        feeds: List of feed configurations
    """
    print("\n" + "="*60)
    print("FEED CONFIGURATION SUMMARY")
    print("="*60)
    
    for feed in feeds:
        status = "✓ ACTIVE" if feed.active else "✗ INACTIVE"
        print(f"\n{feed.name} [{status}]")
        print(f"  URL: {feed.url}")
        print(f"  Keywords ({len(feed.keywords)}):")
        
        if feed.keywords:
            for kw in feed.keywords:
                print(f"    - {kw.keyword} ({kw.level.value})")
        else:
            print("    (none)")
    
    print("\n" + "="*60)
    active_count = sum(1 for f in feeds if f.active)
    print(f"Total: {len(feeds)} feeds ({active_count} active)")
    print("="*60 + "\n")


__all__ = [
    'load_feeds_config',
    'filter_active_feeds',
    'get_feed_by_name',
    'get_keywords_by_level',
    'validate_feed_config',
    'print_feed_summary',
]
