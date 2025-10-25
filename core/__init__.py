"""Broadcastify Transcriber - Core audio and transcription pipeline.

Core modules:
- Phase 3: Audio capture, transcription, alerts
  - audio: AudioStream for capturing Broadcastify feed audio
  - vad: VoiceActivityDetector for silence detection
  - transcriber: TranscriberModel for speech-to-text conversion
  - alerts: KeywordMatcher for alert detection
  - models: Pydantic data models

- Phase 4: Data validation, enrichment, serialization
  - validation: Validation models and quality checking
  - enrichment: Data enrichment with metadata and context
  - serialization: JSON, CSV, database serialization
  - reporting: Report models and generation
  - export: Export to files and external services
"""

# Phase 3: Audio Pipeline
from .audio import AudioStream
from .vad import VoiceActivityDetector
from .transcriber import TranscriberModel
from .alerts import KeywordMatcher
from .models import (
    AlertLevel,
    TranscriptionSegment,
    AlertResult,
    FeedKeyword,
    FeedConfig,
    TranscriberStats,
    PipelineState,
)

# Phase 4: Validation & Enrichment
from .validation import (
    ValidatedTranscription,
    ValidatedAlert,
    TranscriptionValidator,
    AlertValidator,
)
from .enrichment import (
    EnrichedTranscription,
    EnrichedAlert,
    TranscriptionEnricher,
    AlertEnricher,
    TemporalAnalyzer,
)

# Phase 4: Serialization & Reporting
from .serialization import (
    Serializer,
    JSONSerializer,
    CSVSerializer,
    DatabaseSerializer,
    ExportFormatter,
)
from .reporting import (
    TranscriptionBatch,
    AlertReport,
    FeedReport,
    DailyReport,
    ReportGenerator,
)
from .export import (
    Exporter,
    JSONExporter,
    CSVExporter,
    HTMLExporter,
    WebhookNotifier,
    ExportManager,
)

__all__ = [
    # Phase 3: Audio Pipeline
    "AudioStream",
    "VoiceActivityDetector",
    "TranscriberModel",
    "KeywordMatcher",
    # Data models
    "AlertLevel",
    "TranscriptionSegment",
    "AlertResult",
    "FeedKeyword",
    "FeedConfig",
    "TranscriberStats",
    "PipelineState",
    # Phase 4: Validation
    "ValidatedTranscription",
    "ValidatedAlert",
    "TranscriptionValidator",
    "AlertValidator",
    # Phase 4: Enrichment
    "EnrichedTranscription",
    "EnrichedAlert",
    "TranscriptionEnricher",
    "AlertEnricher",
    "TemporalAnalyzer",
    # Phase 4: Serialization
    "Serializer",
    "JSONSerializer",
    "CSVSerializer",
    "DatabaseSerializer",
    "ExportFormatter",
    # Phase 4: Reporting
    "TranscriptionBatch",
    "AlertReport",
    "FeedReport",
    "DailyReport",
    "ReportGenerator",
    # Phase 4: Export
    "Exporter",
    "JSONExporter",
    "CSVExporter",
    "HTMLExporter",
    "WebhookNotifier",
    "ExportManager",
]

__version__ = "0.2.0"  # Phase 4 additions
