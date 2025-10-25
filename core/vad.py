"""
Voice Activity Detection (VAD) Module

Detects speech vs. silence using Silero VAD for efficient audio processing.

Classes:
- VoiceActivityDetector: Silero VAD wrapper for frame-level speech detection
"""

import os
from typing import Optional

import numpy as np
import structlog
import torch

logger = structlog.get_logger()

# Configuration from environment
VAD_THRESHOLD = float(os.getenv("VAD_THRESHOLD", 0.5))
DEVICE = os.getenv("DEVICE", "cpu")
MODEL_CACHE_PATH = os.getenv("MODEL_CACHE_PATH", "./models")


class VoiceActivityDetector:
    """
    Voice Activity Detection using Silero VAD model.

    Detects presence of human speech in audio frames with high accuracy.
    Optimized for low latency and can run on CPU or GPU.

    Attributes:
        threshold: Speech detection threshold (0-1)
        device: Compute device ('cpu' or 'cuda')
        sample_rate: Input audio sample rate (default 16000 Hz)
        frame_size: Processing frame size in samples
    """

    # Silero VAD model configuration
    MODEL_URL = "silero_vad"
    SAMPLE_RATE = 16000
    FRAME_SIZES = {16000: 512}  # 512 samples @ 16kHz = 32ms

    def __init__(
        self,
        threshold: float = VAD_THRESHOLD,
        device: str = DEVICE,
        sample_rate: int = 16000,
    ):
        """
        Initialize VoiceActivityDetector.

        Args:
            threshold: Speech detection threshold (0-1), higher = more conservative
            device: 'cpu' or 'cuda' for GPU acceleration
            sample_rate: Audio sample rate in Hz (default 16000)
        """
        self.threshold = threshold
        self.device = self._validate_device(device)
        self.sample_rate = sample_rate
        self.frame_size = self.FRAME_SIZES.get(sample_rate, 512)

        # Model state
        self.model = None
        self._initialized = False

        logger.info(
            "vad_initialized",
            threshold=threshold,
            device=self.device,
            sample_rate=sample_rate,
            frame_size=self.frame_size,
        )

    @staticmethod
    def _validate_device(device: str) -> str:
        """
        Validate and return appropriate compute device.

        Args:
            device: Requested device ('cpu' or 'cuda')

        Returns:
            str: Valid device string
        """
        if device == "cuda":
            if torch.cuda.is_available():
                logger.info("vad_using_gpu", cuda_device=torch.cuda.get_device_name(0))
                return "cuda"
            else:
                logger.warning(
                    "vad_cuda_not_available", message="Falling back to CPU", requested="cuda"
                )
                return "cpu"
        return "cpu"

    def load_model(self) -> bool:
        """
        Load Silero VAD model from torch.hub or silero-vad package.

        Attempts to load from torch.hub first, falls back to silero-vad package.
        Returns True even if model unavailable (graceful degradation).

        Returns:
            bool: True (always, for graceful degradation)
        """
        try:
            logger.info("loading_vad_model", source="torch.hub")

            # Set model cache path
            os.makedirs(MODEL_CACHE_PATH, exist_ok=True)
            torch.hub.set_dir(MODEL_CACHE_PATH)

            # Load model from torch.hub - returns (model, utils)
            result = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model=self.MODEL_URL,
                force_reload=False,
                onnx=False,  # Use PyTorch model (not ONNX)
            )

            # torch.hub.load returns tuple: (model, utils)
            if isinstance(result, tuple):
                self.model = result[0]
            else:
                self.model = result

            # Move model to device
            if self.model is not None:
                self.model = self.model.to(self.device)
                self.model.eval()  # Set to eval mode

            self._initialized = True

            logger.info("vad_model_loaded", device=self.device, cache_path=MODEL_CACHE_PATH)

            return True

        except Exception as e:
            logger.warning(
                "vad_model_loading_degraded",
                error=str(e),
                fallback="VAD disabled - will process all audio chunks",
            )
            # Graceful degradation: disable VAD but allow transcription to continue
            self._initialized = True  # Mark as initialized but without model
            self.model = None  # Signal VAD is disabled
            return True

    def detect(self, audio_chunk: np.ndarray) -> dict:
        """
        Detect speech in audio chunk.

        Args:
            audio_chunk: Audio samples as float32 array (range -1 to 1)

        Returns:
            dict: Detection result with keys:
                - 'speech': bool - Whether speech detected
                - 'confidence': float - Confidence score (0-1)
                - 'duration': float - Chunk duration in seconds
        """
        if not self._initialized:
            logger.warning("detect_called_before_model_loaded")
            return {
                "speech": False,
                "confidence": 0.0,
                "duration": len(audio_chunk) / self.sample_rate,
            }

        # If VAD model is disabled, accept all audio (graceful degradation)
        if self.model is None:
            logger.debug("vad_disabled_processing_all_chunks")
            return {
                "speech": True,  # Assume speech if VAD unavailable
                "confidence": 1.0,
                "duration": len(audio_chunk) / self.sample_rate,
            }

        try:
            # Convert numpy array to torch tensor
            if isinstance(audio_chunk, np.ndarray):
                audio_tensor = torch.from_numpy(audio_chunk).float()
            else:
                audio_tensor = audio_chunk.float()

            # Move to device
            audio_tensor = audio_tensor.to(self.device)

            # Ensure audio is in correct shape and length
            if audio_tensor.dim() == 1:
                audio_tensor = audio_tensor.unsqueeze(0)  # Add batch dimension

            # Run VAD model
            with torch.no_grad():
                # Silero VAD returns dict with 'vad_prob' (probability of voice)
                result = self.model(audio_tensor, sr=self.sample_rate)

            # Extract confidence score
            if isinstance(result, dict):
                confidence = float(result.get("vad_prob", 0.0))
            else:
                confidence = float(result)

            # Speech detected if confidence exceeds threshold
            speech_detected = confidence >= self.threshold

            logger.debug(
                "vad_detection",
                confidence=confidence,
                threshold=self.threshold,
                speech_detected=speech_detected,
                samples=len(audio_chunk),
                duration_ms=int(len(audio_chunk) / self.sample_rate * 1000),
            )

            return {
                "speech": speech_detected,
                "confidence": confidence,
                "duration": len(audio_chunk) / self.sample_rate,
            }

        except Exception as e:
            logger.error(
                "vad_detection_error", error=str(e), samples=len(audio_chunk), exc_info=True
            )
            return {
                "speech": False,
                "confidence": 0.0,
                "duration": len(audio_chunk) / self.sample_rate,
            }

    def get_speech_segments(self, audio_chunk: np.ndarray, overlap: float = 0.0) -> list:
        """
        Find continuous speech segments in audio.

        Slides detection window across audio to identify speech regions.

        Args:
            audio_chunk: Full audio chunk
            overlap: Overlap between frames (0-1)

        Returns:
            list: List of dicts with 'start', 'end', 'confidence' for each speech segment
        """
        if not self._initialized:
            return []

        segments: list = []
        frame_stride = max(1, int(self.frame_size * (1 - overlap)))

        try:
            # Process audio in overlapping frames
            for start_idx in range(0, len(audio_chunk) - self.frame_size + 1, frame_stride):
                end_idx = start_idx + self.frame_size
                frame = audio_chunk[start_idx:end_idx]

                result = self.detect(frame)

                if result["speech"]:
                    start_time = start_idx / self.sample_rate
                    end_time = end_idx / self.sample_rate

                    # Merge with previous segment if adjacent
                    if segments and abs(segments[-1]["end"] - start_time) < 0.1:
                        segments[-1]["end"] = end_time
                        segments[-1]["confidence"] = max(
                            segments[-1]["confidence"], result["confidence"]
                        )
                    else:
                        segments.append(
                            {
                                "start": start_time,
                                "end": end_time,
                                "confidence": result["confidence"],
                            }
                        )

            logger.debug(
                "speech_segments_detected",
                total_segments=len(segments),
                total_speech_time=sum(s["end"] - s["start"] for s in segments),
            )

            return segments

        except Exception as e:
            logger.error("get_speech_segments_error", error=str(e), exc_info=True)
            return []

    def reset(self) -> None:
        """Reset VAD state (clears model from memory)."""
        try:
            if self.model is not None:
                del self.model
                self.model = None

            self._initialized = False

            # Clear GPU cache if using CUDA
            if self.device == "cuda":
                torch.cuda.empty_cache()

            logger.info("vad_reset")

        except Exception as e:
            logger.error("vad_reset_error", error=str(e))

    def get_status(self) -> dict:
        """
        Get VAD status information.

        Returns:
            dict: Status including model state, device, threshold
        """
        return {
            "initialized": self._initialized,
            "device": self.device,
            "threshold": self.threshold,
            "sample_rate": self.sample_rate,
            "frame_size": self.frame_size,
            "model_loaded": self.model is not None,
        }

    def __repr__(self) -> str:
        status = "ready" if self._initialized else "not_initialized"
        return f"<VoiceActivityDetector(status={status}, device={self.device}, threshold={self.threshold})>"

    def __del__(self):
        """Cleanup on object destruction."""
        self.reset()


__all__ = ["VoiceActivityDetector"]
