"""
Automatic Speech Recognition (ASR) Transcriber Module

Wraps NVidia NeMo Parakeet model for real-time speech-to-text conversion.

Classes:
- TranscriberModel: Parakeet ASR wrapper with GPU/CPU support
"""

import os
from typing import Optional

import numpy as np
import structlog
import torch
from nemo.collections.asr import models as nemo_asr

logger = structlog.get_logger()

# Configuration from environment
DEVICE = os.getenv("DEVICE", "cpu")
MODEL_CACHE_PATH = os.getenv("MODEL_CACHE_PATH", "./models")
MODEL_NAME = os.getenv("MODEL_NAME", "nvidia/parakeet-tdt-0.6b-v2")


class TranscriberModel:
    """
    NVidia NeMo Parakeet ASR Model Wrapper.

    Performs automatic speech recognition on audio chunks with:
    - Real-time inference (RTFx > 1 on GPU)
    - GPU/CPU automatic fallback
    - Confidence score tracking
    - Model caching for efficiency

    Attributes:
        device: Compute device ('cpu' or 'cuda')
        model_name: NeMo model identifier
        sample_rate: Expected audio sample rate (16000 Hz)
    """

    # NeMo Parakeet configuration
    DEFAULT_MODEL = "nvidia/parakeet-tdt-0.6b-v2"
    SAMPLE_RATE = 16000

    def __init__(
        self,
        device: str = DEVICE,
        model_name: str = MODEL_NAME,
        cache_path: str = MODEL_CACHE_PATH,
    ):
        """
        Initialize TranscriberModel.

        Args:
            device: 'cpu' or 'cuda' for GPU acceleration
            model_name: NeMo model identifier (default: parakeet-tdt-0.6b-v2)
            cache_path: Directory for model caching
        """
        self.device = self._validate_device(device)
        self.model_name = model_name or self.DEFAULT_MODEL
        self.cache_path = cache_path
        self.sample_rate = self.SAMPLE_RATE

        # Model state
        self.model = None
        self._initialized = False
        self._total_inferences = 0
        self._total_samples_processed = 0

        os.makedirs(cache_path, exist_ok=True)

        logger.info(
            "transcriber_initialized",
            device=self.device,
            model_name=self.model_name,
            cache_path=cache_path,
            sample_rate=self.sample_rate,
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
                logger.info(
                    "transcriber_using_gpu",
                    cuda_device=torch.cuda.get_device_name(0),
                    cuda_version=torch.version.cuda,
                )
                return "cuda"
            else:
                logger.warning(
                    "transcriber_cuda_not_available",
                    message="Falling back to CPU",
                    requested="cuda",
                )
                return "cpu"
        return "cpu"

    def load_model(self) -> bool:
        """
        Load NeMo Parakeet model from HuggingFace Hub.

        Downloads and caches model on first run.
        Loads from cache on subsequent runs.

        Returns:
            bool: True if model loaded successfully
        """
        try:
            logger.info(
                "loading_transcriber_model", model_name=self.model_name, source="huggingface_hub"
            )

            # Load model from NeMo/HuggingFace using ASRModel API
            # Note: NeMo's from_pretrained uses HuggingFace model hub
            self.model = nemo_asr.ASRModel.from_pretrained(
                model_name=self.model_name,
                strict=False,  # Allow flexible loading
            )

            # Move to device
            if self.model is not None:
                self.model = self.model.to(self.device)
                self.model.eval()  # Set to eval mode

                self._initialized = True

                # Log model info
                total_params = sum(p.numel() for p in self.model.parameters())
                trainable_params = sum(
                    p.numel() for p in self.model.parameters() if p.requires_grad
                )

                logger.info(
                    "transcriber_model_loaded",
                    device=self.device,
                    total_parameters=total_params,
                    trainable_parameters=trainable_params,
                cache_path=self.cache_path,
            )

            return True

        except Exception as e:
            logger.error(
                "transcriber_model_loading_error",
                error=str(e),
                model_name=self.model_name,
                exc_info=True,
            )
            return False

    def transcribe(self, audio_chunk: np.ndarray) -> dict:
        """
        Transcribe audio chunk to text.

        Args:
            audio_chunk: Audio samples as float32 array (range -1 to 1)

        Returns:
            dict: Transcription result with keys:
                - 'text': str - Transcribed text
                - 'confidence': float - Model confidence score
                - 'duration': float - Audio duration in seconds
                - 'processing_time': float - Inference time in seconds
        """
        if not self._initialized or self.model is None:
            logger.warning("transcribe_called_before_model_loaded")
            return {
                "text": "",
                "confidence": 0.0,
                "duration": len(audio_chunk) / self.sample_rate,
                "processing_time": 0.0,
            }

        try:
            import time

            start_time = time.time()

            # Convert numpy to torch tensor
            if isinstance(audio_chunk, np.ndarray):
                audio_tensor = torch.from_numpy(audio_chunk).float()
            else:
                audio_tensor = audio_chunk.float()

            # Move to device
            audio_tensor = audio_tensor.to(self.device)

            # Prepare input: add batch dimension if needed
            if audio_tensor.dim() == 1:
                audio_tensor = audio_tensor.unsqueeze(0)  # Shape: (1, samples)

            # NeMo requires mel-spectrogram input, not raw audio
            # Convert raw audio to mel-spectrogram using the model's preprocessor
            if hasattr(self.model, 'preprocessor'):
                # Use model's preprocessor to generate mel-spectrogram
                processed_signal, processed_signal_length = self.model.preprocessor(
                    input_signal=audio_tensor,
                    length=torch.tensor([audio_tensor.shape[1]], dtype=torch.long).to(self.device)
                )
            else:
                # Fallback: treat raw audio as processed signal (may cause errors)
                logger.warning("model_has_no_preprocessor")
                processed_signal = audio_tensor
                processed_signal_length = torch.tensor([audio_tensor.shape[1]], dtype=torch.long).to(self.device)

            # Run inference
            with torch.no_grad():
                # Get model output (logits, encoded_lengths)
                logits, encoded_lengths = self.model(
                    processed_signal=processed_signal, processed_signal_length=processed_signal_length
                )

                # Decode to text
                hypotheses = self.model.decoding.rnnt_decoder_predictions_tensor(
                    logits, encoded_lengths
                )

            # Extract transcribed text from hypothesis
            if isinstance(hypotheses, (list, tuple)) and len(hypotheses) > 0:
                hypothesis = hypotheses[0]
                # Hypothesis object has .text attribute
                if hasattr(hypothesis, 'text'):
                    transcribed_text = hypothesis.text
                else:
                    transcribed_text = str(hypothesis)
            else:
                transcribed_text = str(hypotheses) if hypotheses else ""

            processing_time = time.time() - start_time
            duration = len(audio_chunk) / self.sample_rate

            # Calculate RTFx (Real Time Factor)
            rtfx = duration / processing_time if processing_time > 0 else 0

            # Confidence: approximation based on model architecture
            # Parakeet uses CTC which doesn't directly output confidence
            # Use normalized logit variance as proxy
            with torch.no_grad():
                confidence = torch.sigmoid(torch.tensor(logits.abs().mean())).item()

            self._total_inferences += 1
            self._total_samples_processed += len(audio_chunk)

            logger.debug(
                "transcription_complete",
                text_length=len(transcribed_text),
                confidence=confidence,
                duration_seconds=duration,
                processing_time_seconds=processing_time,
                rtfx=rtfx,
                inference_number=self._total_inferences,
            )

            return {
                "text": transcribed_text.strip(),
                "confidence": confidence,
                "duration": duration,
                "processing_time": processing_time,
            }

        except Exception as e:
            logger.error(
                "transcription_error", error=str(e), samples=len(audio_chunk), exc_info=True
            )
            return {
                "text": "",
                "confidence": 0.0,
                "duration": len(audio_chunk) / self.sample_rate,
                "processing_time": 0.0,
            }

    def batch_transcribe(self, audio_chunks: list) -> list:
        """
        Transcribe multiple audio chunks.

        Args:
            audio_chunks: List of audio arrays

        Returns:
            list: List of transcription results (dicts)
        """
        results = []
        for chunk in audio_chunks:
            result = self.transcribe(chunk)
            results.append(result)

        return results

    def cleanup(self) -> None:
        """
        Clean up model and free GPU memory.
        """
        try:
            if self.model is not None:
                del self.model
                self.model = None

            self._initialized = False

            # Clear GPU cache if using CUDA
            if self.device == "cuda":
                torch.cuda.empty_cache()

            logger.info("transcriber_cleanup")

        except Exception as e:
            logger.error("transcriber_cleanup_error", error=str(e))

    def get_stats(self) -> dict:
        """
        Get transcriber statistics.

        Returns:
            dict: Statistics including total inferences, samples processed
        """
        if self._total_inferences > 0:
            avg_samples_per_inference = self._total_samples_processed / self._total_inferences
        else:
            avg_samples_per_inference = 0

        return {
            "total_inferences": self._total_inferences,
            "total_samples": self._total_samples_processed,
            "avg_samples_per_inference": avg_samples_per_inference,
            "device": self.device,
            "model_name": self.model_name,
            "initialized": self._initialized,
        }

    def get_status(self) -> dict:
        """
        Get transcriber status information.

        Returns:
            dict: Status including model state, device, initialization
        """
        return {
            "initialized": self._initialized,
            "device": self.device,
            "model_name": self.model_name,
            "model_loaded": self.model is not None,
            "sample_rate": self.sample_rate,
            "cache_path": self.cache_path,
            "stats": self.get_stats(),
        }

    def __repr__(self) -> str:
        status = "ready" if self._initialized else "not_initialized"
        return f"<TranscriberModel(status={status}, device={self.device}, model={self.model_name}>"

    def __del__(self):
        """Cleanup on object destruction."""
        self.cleanup()


__all__ = ["TranscriberModel"]
