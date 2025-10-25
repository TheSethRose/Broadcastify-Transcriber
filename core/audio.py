"""
Audio Stream Capture Module

Handles real-time audio capture from Broadcastify feeds via yt-dlp and ffmpeg.

Classes:
- AudioStream: Manages stream lifecycle, chunk reading, reconnection
"""

import os
import subprocess
import time
from typing import Generator, Optional

import numpy as np
import structlog
from pydub import AudioSegment
from pydub.utils import mediainfo

logger = structlog.get_logger()

# Configuration from environment
SAMPLE_RATE = int(os.getenv("SAMPLE_RATE", 16000))
# Chunk duration for transcription (NeMo Parakeet expects ~1-2 second chunks)
# Increase to 3 seconds for better context and longer transcriptions
CHUNK_DURATION = float(os.getenv("CHUNK_DURATION", 3.0))  # 3 seconds for better speech segments
MAX_RETRIES = int(os.getenv("MAX_RETRIES", 5))
BACKOFF_BASE = float(os.getenv("BACKOFF_BASE", 1))


class AudioStream:
    """
    Real-time audio stream capture from Broadcastify via yt-dlp + ffmpeg.

    Handles:
    - URL resolution via yt-dlp
    - Audio format conversion via ffmpeg
    - Chunk-based reading (0.5s chunks, 16kHz PCM)
    - Stream reconnection with exponential backoff
    - Error handling and graceful degradation

    Attributes:
        url: Broadcastify feed URL
        feed_id: Internal feed identifier (optional)
        feed_name: Human-readable feed name
        sample_rate: Sample rate in Hz (default 16000)
        chunk_duration: Chunk duration in seconds (default 0.5)
        max_retries: Maximum reconnection attempts (default 5)
    """

    def __init__(
        self,
        url: str,
        feed_id: Optional[int] = None,
        feed_name: str = "unknown_feed",
        sample_rate: int = SAMPLE_RATE,
        chunk_duration: float = CHUNK_DURATION,
        max_retries: int = MAX_RETRIES,
    ):
        """
        Initialize AudioStream.

        Args:
            url: Broadcastify feed URL
            feed_id: Feed database ID (optional)
            feed_name: Human-readable feed name
            sample_rate: Output sample rate in Hz
            chunk_duration: Audio chunk duration in seconds
            max_retries: Maximum reconnection attempts
        """
        self.url = url
        self.feed_id = feed_id
        self.feed_name = feed_name
        self.sample_rate = sample_rate
        self.chunk_duration = chunk_duration
        self.chunk_bytes = int(chunk_duration * sample_rate * 2)  # 16-bit PCM
        self.max_retries = max_retries

        # Stream state
        self._process: Optional[subprocess.Popen] = None
        self._running = False
        self._retry_count = 0
        self._last_error: Optional[str] = None

        logger.info(
            "audio_stream_initialized",
            feed_id=feed_id,
            feed_name=feed_name,
            url=url,
            sample_rate=sample_rate,
            chunk_duration=chunk_duration,
        )

    def start(self) -> bool:
        """
        Start audio stream capture.

        Returns:
            bool: True if stream started successfully, False if failed after retries
        """
        self._retry_count = 0

        while self._retry_count < self.max_retries:
            try:
                return self._connect()
            except Exception as e:
                self._last_error = str(e)
                self._retry_count += 1

                if self._retry_count >= self.max_retries:
                    logger.error(
                        "audio_stream_failed_after_retries",
                        feed_id=self.feed_id,
                        feed_name=self.feed_name,
                        retries=self._retry_count,
                        error=str(e),
                    )
                    return False

                # Exponential backoff
                backoff_time = min(BACKOFF_BASE * (2 ** (self._retry_count - 1)), 16)
                logger.warning(
                    "audio_stream_reconnecting",
                    feed_id=self.feed_id,
                    feed_name=self.feed_name,
                    retry=self._retry_count,
                    backoff_seconds=backoff_time,
                    error=str(e),
                )
                time.sleep(backoff_time)

    def _connect(self) -> bool:
        """
        Establish ffmpeg pipeline connection.

        Returns:
            bool: True if connection successful

        Raises:
            Exception: If connection fails
        """
        try:
            # Step 1: Resolve actual stream URL via yt-dlp
            logger.debug(
                "resolving_stream_url", feed_id=self.feed_id, feed_name=self.feed_name, url=self.url
            )

            stream_url = self._resolve_url_with_ytdlp()

            if not stream_url:
                raise ValueError("Failed to resolve stream URL with yt-dlp")

            logger.debug(
                "stream_url_resolved",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                resolved_url=stream_url[:50] + "...",
            )

            # Step 2: Start ffmpeg subprocess with audio conversion pipeline
            self._process = self._start_ffmpeg_pipeline(stream_url)

            if not self._process:
                raise RuntimeError("Failed to start ffmpeg process")

            self._running = True
            self._retry_count = 0  # Reset retry count on successful connection

            logger.info(
                "audio_stream_connected",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                pid=self._process.pid,
            )

            return True

        except Exception as e:
            logger.error(
                "stream_connection_error",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                error=str(e),
                exc_info=True,
            )
            self._running = False
            if self._process:
                try:
                    self._process.terminate()
                except:
                    pass
            raise

    def _resolve_url_with_ytdlp(self) -> Optional[str]:
        """
        Resolve Broadcastify URL to actual stream URL using yt-dlp.
        
        If URL is already a direct stream (CDN URL), return it as-is.

        Returns:
            str: Resolved stream URL, or None if resolution failed
        """
        # Check if it's already a direct CDN stream URL
        if "cdnstream" in self.url.lower() or self.url.endswith((".m3u8", ".mp3", ".aac")):
            logger.debug("direct_stream_url_detected", url=self.url[:50])
            return self.url
        
        try:
            # yt-dlp command to extract best audio format
            cmd = [
                "yt-dlp",
                "-f",
                "best[acodec=aac]",  # Best AAC audio format
                "-g",  # Extract URL only
                self.url,
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)

            if result.returncode == 0:
                url = result.stdout.strip()
                return url if url else None
            else:
                logger.warning(
                    "ytdlp_resolution_failed", feed_id=self.feed_id, stderr=result.stderr[:200]
                )
                return None

        except subprocess.TimeoutExpired:
            logger.warning("ytdlp_timeout", feed_id=self.feed_id, feed_name=self.feed_name)
            return None
        except FileNotFoundError:
            logger.error(
                "ytdlp_not_found",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                message="yt-dlp executable not found in PATH",
            )
            return None

    def _start_ffmpeg_pipeline(self, stream_url: str) -> Optional[subprocess.Popen]:
        """
        Start ffmpeg subprocess for audio conversion.

        Converts stream to PCM 16kHz mono format for ASR model.

        Args:
            stream_url: Resolved stream URL

        Returns:
            Popen: ffmpeg subprocess, or None if failed
        """
        try:
            # ffmpeg command: input → convert to PCM 16kHz mono → output to stdout
            cmd = [
                "ffmpeg",
                "-i",
                stream_url,
                "-f",
                "s16le",  # 16-bit signed little-endian PCM
                "-acodec",
                "pcm_s16le",  # PCM codec
                "-ac",
                "1",  # Mono (1 channel)
                "-ar",
                str(self.sample_rate),  # Sample rate (default 16000)
                "-",  # Output to stdout
            ]

            logger.debug(
                "starting_ffmpeg_pipeline",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                command=" ".join(cmd[:5]) + "...",
            )

            process = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0  # Unbuffered
            )

            return process

        except Exception as e:
            logger.error(
                "ffmpeg_pipeline_error",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                error=str(e),
            )
            return None

    def read_chunk(self) -> Generator[np.ndarray, None, None]:
        """
        Read audio chunks from stream.

        Yields numpy arrays of audio samples (0.5s chunks, 16kHz mono).

        Yields:
            np.ndarray: Audio chunk as float32 array (range 0-1)

        Example:
            stream = AudioStream("https://broadcastify.com/...")
            stream.start()
            for chunk in stream.read_chunk():
                # Process chunk (e.g., VAD, transcription)
                pass
        """
        if not self._running or not self._process:
            logger.warning(
                "read_chunk_called_on_inactive_stream",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
            )
            return

        chunk_count = 0
        audio_buffer = np.array([], dtype=np.float32)  # Accumulate audio for VAD chunking

        try:
            while self._running and self._process:
                # Read chunk from ffmpeg stdout
                chunk_data = self._process.stdout.read(self.chunk_bytes)

                if not chunk_data:
                    logger.warning(
                        "stream_ended",
                        feed_id=self.feed_id,
                        feed_name=self.feed_name,
                        chunks_read=chunk_count,
                    )
                    # Stream ended, attempt reconnection
                    self.reconnect()
                    continue

                # Convert byte data to numpy array
                try:
                    # Parse 16-bit signed PCM data
                    audio_int16 = np.frombuffer(chunk_data, dtype=np.int16)

                    # Normalize to float32 (-1.0 to 1.0)
                    audio_float32 = audio_int16.astype(np.float32) / 32768.0

                    chunk_count += 1
                    logger.debug(
                        "chunk_read",
                        feed_id=self.feed_id,
                        chunk_number=chunk_count,
                        samples=len(audio_float32),
                        duration_seconds=len(audio_float32) / self.sample_rate,
                    )
                    yield audio_float32

                except Exception as e:
                    logger.error(
                        "chunk_parse_error",
                        feed_id=self.feed_id,
                        feed_name=self.feed_name,
                        error=str(e),
                    )
                    continue

        except KeyboardInterrupt:
            logger.info("chunk_reading_interrupted", feed_id=self.feed_id, chunks_read=chunk_count)
        except Exception as e:
            logger.error(
                "chunk_reading_error",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                error=str(e),
                chunks_read=chunk_count,
                exc_info=True,
            )

    def reconnect(self) -> bool:
        """
        Attempt to reconnect to stream.

        Returns:
            bool: True if reconnection successful
        """
        logger.info(
            "attempting_stream_reconnect",
            feed_id=self.feed_id,
            feed_name=self.feed_name,
            retry_count=self._retry_count,
        )

        self.stop()
        return self.start()

    def stop(self) -> None:
        """Stop stream capture and clean up resources."""
        if not self._running:
            return

        try:
            self._running = False

            if self._process:
                # Terminate ffmpeg process
                try:
                    self._process.terminate()
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    logger.warning(
                        "ffmpeg_force_kill", feed_id=self.feed_id, feed_name=self.feed_name
                    )
                    self._process.kill()
                    self._process.wait()

                self._process = None

            logger.info("audio_stream_stopped", feed_id=self.feed_id, feed_name=self.feed_name)

        except Exception as e:
            logger.error(
                "audio_stream_stop_error",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                error=str(e),
            )

    def is_running(self) -> bool:
        """
        Check if stream is running.

        Returns:
            bool: True if stream is active
        """
        if not self._running or not self._process:
            return False

        # Check if process is still alive
        if self._process.poll() is not None:
            logger.warning(
                "ffmpeg_process_terminated",
                feed_id=self.feed_id,
                feed_name=self.feed_name,
                return_code=self._process.returncode,
            )
            self._running = False
            return False

        return True

    def get_status(self) -> dict:
        """
        Get stream status information.

        Returns:
            dict: Status including running state, retry count, last error
        """
        return {
            "feed_id": self.feed_id,
            "feed_name": self.feed_name,
            "running": self.is_running(),
            "retry_count": self._retry_count,
            "max_retries": self.max_retries,
            "last_error": self._last_error,
            "sample_rate": self.sample_rate,
            "chunk_duration": self.chunk_duration,
        }

    def __repr__(self) -> str:
        status = "running" if self.is_running() else "stopped"
        return f"<AudioStream(feed='{self.feed_name}', status={status}, retries={self._retry_count}/{self.max_retries})>"

    def __del__(self):
        """Cleanup on object destruction."""
        self.stop()


__all__ = ["AudioStream"]
