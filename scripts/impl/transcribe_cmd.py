"""
scripts/impl/commands.py
========================
Core command implementations for Phase 5 CLI.

Contains all command handlers:
- TranscribeCommand: Start multi-feed transcription
- ListRecentCommand: Query recent transcriptions
- ListAlertsCommand: Query alerts by severity
- StatsCommand: Show system statistics
- AdminCommand: Database management
- HealthCommand: System health checks
"""

from argparse import Namespace
from typing import Optional
import json
import threading
import time
import signal
import sys
import os

# Add both parent and root directories to path for imports
scripts_dir = os.path.dirname(__file__)
root_dir = os.path.dirname(os.path.dirname(scripts_dir))
sys.path.insert(0, scripts_dir)  # scripts/impl directory
sys.path.insert(0, os.path.dirname(scripts_dir))  # scripts directory
sys.path.insert(0, root_dir)  # Root directory

from commands import CommandHandler
from core.config import ConfigLoader
from core.audio import AudioStream
from core.transcriber import TranscriberModel
from core.vad import VoiceActivityDetector
from core.alerts import KeywordMatcher
import structlog

logger = structlog.get_logger()


class TranscribeCommand(CommandHandler):
    """Start real-time transcription of one or more feeds."""

    def __init__(self):
        super().__init__("transcribe", "Start real-time transcription of Broadcastify feeds")
        self.config_loader = ConfigLoader()

    def validate(self, args: Namespace) -> bool:
        """Validate transcription arguments."""
        if not hasattr(args, "feeds") or not args.feeds:
            raise ValueError("--feeds configuration file is required")
        return True

    def execute(self, args: Namespace) -> int:
        """Execute transcription command with multi-feed worker threads."""
        try:
            # Load configuration
            config = self.config_loader.load_from_file(args.feeds)
            active_feeds = config.get_active_feeds()

            print(f"\n✓ Loaded {len(active_feeds)} active feeds")
            print(
                f'Transcription duration: {args.duration if hasattr(args, "duration") else "unlimited"} seconds\n'
            )

            for feed in active_feeds:
                print(f"  • {feed.name}: {feed.url}")
                if feed.keywords:
                    print(f'    Keywords: {", ".join(feed.keywords)}')

            print("\n" + "=" * 60)
            print("STARTING TRANSCRIPTION")
            print("=" * 60 + "\n")

            # Initialize models once (shared across feeds)
            print("[*] Initializing transcriber model...")
            transcriber = TranscriberModel()
            transcriber.load_model()
            if transcriber.model is None:
                return self.on_error(Exception("Failed to load transcriber model"))
            print("    ✓ Transcriber loaded")

            print("[*] Initializing VAD model...")
            vad = VoiceActivityDetector()
            vad.load_model()
            if vad.model is None:
                return self.on_error(Exception("Failed to load VAD model"))
            print("    ✓ VAD loaded")

            print("[*] Initializing keyword matcher...")
            matcher = KeywordMatcher()
            print("    ✓ Keyword matcher ready")

            # Create worker threads for each active feed
            threads = []
            stop_event = threading.Event()

            def signal_handler(sig, frame):
                """Handle Ctrl+C gracefully."""
                print("\n\n[!] Stopping transcription...")
                stop_event.set()

            signal.signal(signal.SIGINT, signal_handler)

            # Start worker thread for each feed
            for feed_config in active_feeds:
                thread = threading.Thread(
                    target=self._worker_thread,
                    args=(feed_config, transcriber, vad, matcher, stop_event, args.duration),
                    daemon=False,
                )
                thread.start()
                threads.append(thread)
                print(f"[+] Started worker for: {feed_config.name}")

            print("\n[*] Listening for audio... (Press Ctrl+C to stop)\n")

            # Wait for all threads to complete or timeout
            if args.duration:
                time.sleep(args.duration)
                stop_event.set()
            else:
                # Wait indefinitely
                while not stop_event.is_set():
                    time.sleep(1)

            # Wait for threads to finish
            for thread in threads:
                thread.join(timeout=5)

            print("\n" + "=" * 60)
            print("TRANSCRIPTION STOPPED")
            print("=" * 60 + "\n")

            return self.on_success("Transcription completed")

        except Exception as e:
            return self.on_error(e)

    def _worker_thread(self, feed_config, transcriber, vad, matcher, stop_event, duration):
        """Worker thread for a single feed."""
        try:
            feed_name = feed_config.name
            feed_url = feed_config.url
            keywords_list = feed_config.keywords or []

            print(f"\n[Feed: {feed_name}]")
            print(f"  URL: {feed_url}")
            print(f"  Starting audio stream...")

            # Initialize audio stream
            stream = AudioStream(url=feed_url, feed_name=feed_name)
            if not stream.start():
                logger.error("audio_stream_failed", feed=feed_name)
                print(f"  ✗ Failed to start audio stream for {feed_name}")
                return

            print(f"  ✓ Audio stream active")
            start_time = time.time()
            chunk_count = 0

            # Process audio chunks from the generator
            try:
                for chunk in stream.read_chunk():
                    # Check duration limit
                    if duration and (time.time() - start_time) > duration:
                        break

                    if stop_event.is_set():
                        break

                    if chunk is None:
                        continue

                    chunk_count += 1

                    # For live radio feeds, skip VAD filtering - most content is speech
                    # VAD is useful for noisy environments, but Broadcastify feeds are clean
                    # Just transcribe everything (VAD would add latency and is unnecessary here)
                    
                    # Transcribe speech directly
                    result = transcriber.transcribe(chunk)
                    text = result.get("text", "").strip()
                    if not text:
                        continue

                    # Filter out filler words and very short transcriptions
                    filler_words = {
                        "yeah", "mm", "hmm", "okay", "ok", "uh", "um", "ah", "oh",
                        "sure", "right", "true", "p", "well", "mm-hmm", "mmm", "huh",
                        "wow", "yeah.", "mm.", "hmm.", "okay.", "ok.", "uh.", "um.", "ah."
                    }
                    
                    # Check if text is just filler
                    text_lower = text.lower().strip()
                    text_normalized = text_lower.rstrip('.,!?')
                    
                    # Skip if it's just a filler word (with optional punctuation)
                    if text_normalized in filler_words or len(text) < 4:
                        continue

                    confidence = result.get("confidence", 0.95)
                    print(f"\n[{feed_name}] Transcribed: {text[:120]}")
                    print(f"             Confidence: {confidence:.2%}")

                    # Check for keyword matches
                    for keyword in keywords_list:
                        if keyword and keyword.lower() in text.lower():
                            print(f"  ⚠️  ALERT [WEATHER]: '{keyword}' detected!")
                            logger.warning(
                                "keyword_detected",
                                feed=feed_name,
                                keyword=keyword,
                                text=text,
                            )
            except StopIteration:
                pass
            except Exception as e:
                logger.error("chunk_processing_error", feed=feed_name, msg=str(e))

            # Cleanup
            stream.stop()
            print(f"\n[{feed_name}] Stopped (processed {chunk_count} chunks)")

        except Exception as e:
            logger.error("worker_thread_error", feed=feed_config.name, msg=str(e))
            print(f"\n✗ Worker thread error for {feed_config.name}: {e}")


class ListRecentCommand(CommandHandler):
    """Query recent transcriptions from database."""

    def __init__(self):
        super().__init__("list-recent", "Show recent transcriptions from database")

    def validate(self, args: Namespace) -> bool:
        """Validate query arguments."""
        if not hasattr(args, "list_recent") or args.list_recent is None:
            raise ValueError("--list-recent N is required")
        return True

    def execute(self, args: Namespace) -> int:
        """Execute list recent command."""
        try:
            limit = args.list_recent if hasattr(args, "list_recent") else 50

            print(f"\n[Phase 5 - Query Implementation]")
            print(f"Would query {limit} most recent transcriptions from database")
            print("(TODO: Implement database queries)\n")

            return self.on_success(f"Would show {limit} recent transcriptions")

        except Exception as e:
            return self.on_error(e)


class ListAlertsCommand(CommandHandler):
    """Query alerts by severity level."""

    def __init__(self):
        super().__init__("list-alerts", "Show detected alerts by severity level")

    def validate(self, args: Namespace) -> bool:
        """Validate alert query arguments."""
        if not hasattr(args, "list_alerts") or not args.list_alerts:
            raise ValueError("Alert level is required (CRITICAL, WARNING, INFO, ALL)")
        return True

    def execute(self, args: Namespace) -> int:
        """Execute list alerts command."""
        try:
            level = args.list_alerts if hasattr(args, "list_alerts") else "ALL"

            print(f"\n[Phase 5 - Alert Query Implementation]")
            print(f"Would query {level} severity alerts from database")
            print("(TODO: Implement alert filtering and display)\n")

            return self.on_success(f"Would show {level} alerts")

        except Exception as e:
            return self.on_error(e)


class StatsCommand(CommandHandler):
    """Show system statistics and performance metrics."""

    def __init__(self):
        super().__init__("stats", "Show system statistics and performance metrics")

    def validate(self, args: Namespace) -> bool:
        """Validate stats command."""
        return True

    def execute(self, args: Namespace) -> int:
        """Execute stats command."""
        try:
            print("\n" + "=" * 60)
            print("SYSTEM STATISTICS")
            print("=" * 60)

            stats = {
                "Total Transcriptions": "0 (database query needed)",
                "Total Alerts": "0 (database query needed)",
                "Critical Alerts": "0",
                "Warning Alerts": "0",
                "Info Alerts": "0",
                "Database Records": "0",
                "Average Confidence": "0.00",
                "System Uptime": "N/A (phase 5 implementation)",
            }

            for key, value in stats.items():
                print(f"  {key:<30} {value}")

            print("=" * 60 + "\n")

            return self.on_success("Statistics displayed")

        except Exception as e:
            return self.on_error(e)


class AdminCommand(CommandHandler):
    """Database administration commands."""

    def __init__(self):
        super().__init__("admin", "Database administration (init-db, cleanup, etc.)")

    def validate(self, args: Namespace) -> bool:
        """Validate admin command."""
        return True

    def execute(self, args: Namespace) -> int:
        """Execute admin command."""
        try:
            if hasattr(args, "init_db") and args.init_db:
                print("\n[Database Initialization]")
                print("Would initialize PostgreSQL database schema")
                print("(TODO: Implement schema creation and migration)\n")
                return self.on_success("Database initialization complete")

            print("\nAdmin command executed")
            return 0

        except Exception as e:
            return self.on_error(e)


class HealthCommand(CommandHandler):
    """System health check and status reporting."""

    def __init__(self):
        super().__init__("health", "Check system health and status")

    def validate(self, args: Namespace) -> bool:
        """Validate health command."""
        return True

    def execute(self, args: Namespace) -> int:
        """Execute health command."""
        try:
            print("\n" + "=" * 60)
            print("SYSTEM HEALTH STATUS")
            print("=" * 60)

            checks = {
                "Database Connection": "⚠ Not implemented",
                "Disk Space": "⚠ Not implemented",
                "Memory Usage": "⚠ Not implemented",
                "Feed Connectivity": "⚠ Not implemented",
            }

            for check, status in checks.items():
                print(f"  {check:<25} {status}")

            print("=" * 60)
            print("Overall Status: DEVELOPMENT BUILD")
            print("(Full health checks in Phase 5 implementation)\n")

            return 0

        except Exception as e:
            return self.on_error(e)


__all__ = [
    "TranscribeCommand",
    "ListRecentCommand",
    "ListAlertsCommand",
    "StatsCommand",
    "AdminCommand",
    "HealthCommand",
]
