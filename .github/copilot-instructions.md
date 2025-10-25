# Copilot Instructions: Broadcastify Transcriber MVP

## Project Overview

Broadcastify Transcriber is a minimal, production-ready CLI tool that transcribes real-time audio feeds from Broadcastify (radio broadcasts) with keyword detection for weather and emergency alerts. The system captures live streams, processes audio efficiently with GPU acceleration, stores transcriptions in PostgreSQL, and deploys as a containerized application.

Key Goal: Transcribe 1-3 Broadcastify feeds simultaneously, detect critical keywords (weather/emergency), and persist locally without cloud dependencies.

## Technology Stack

### Core Technologies
- Language: Python 3.9+
- ASR (Speech-to-Text): nvidia/parakeet-tdt-0.6b-v2 (6.05% WER, optimal for radio broadcasts)
- VAD (Voice Activity Detection): silero-vad (CPU/GPU flexible, production-ready)
- Audio Capture: yt-dlp + ffmpeg (handles Broadcastify URLs seamlessly)
- Audio Processing: pydub (high-level Python audio API)
- Database: PostgreSQL (local Docker container, no cloud)
- ORM: SQLAlchemy (database abstraction)
- Logging: structlog (structured JSON logging)
- Environment: python-dotenv (configuration management)
- Deployment: Docker Compose (single-command setup)

### Critical Dependencies
```
nvidia-nemo-toolkit[asr]==2.0.0  # Parakeet ASR model
torch>=2.0.0                      # PyTorch GPU acceleration
yt-dlp                            # YouTube-DL fork (Broadcastify support)
pydub                             # Audio processing
ffmpeg-python                     # FFmpeg binding
psycopg2-binary                   # PostgreSQL driver
sqlalchemy                        # ORM
python-dotenv                     # .env file support
structlog                         # Structured logging
```

## Project Structure

```
broadcastify-transcriber/
├── core/                          # Core audio/transcription pipeline
│   ├── models.py                 # Data models (Pydantic) - Define feed, segment, alert schemas
│   ├── transcriber.py            # Parakeet ASR wrapper - Load model, inference, error handling
│   ├── vad.py                    # Silero VAD wrapper - Voice detection, silence trimming
│   ├── audio.py                  # Audio I/O - Stream capture, ffmpeg pipeline, format conversion
│   └── alerts.py                 # Keyword matching - Weather/emergency detection, alert generation
├── database/                      # Persistence layer
│   ├── init.sql                  # PostgreSQL schema - transcriptions, feeds, alerts tables
│   └── db.py                     # SQLAlchemy operations - CRUD for feeds, segments, alerts
├── scripts/
│   └── transcribe.py             # Main CLI entry point - Argument parsing, pipeline orchestration
├── config/
│   └── feeds.json                # Feed configuration - URLs, keywords, update frequency
├── tests/
│   └── test_core.py              # Unit tests - Model loading, audio processing, keyword matching
├── docker-compose.yml            # Container orchestration - PostgreSQL service definition
├── Dockerfile                    # Container image - Python base, dependencies, entry point
├── requirements.txt              # Dependency list (pinned versions)
├── .env.example                  # Environment template - DB credentials, model paths, log level
├── README.md                     # Setup and usage documentation
└── mvp.md                        # MVP specification and rationale
```

## Development Workflows

### Setup & Installation
```bash
# 1. Create virtual environment
python3.9 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env with PostgreSQL credentials, model cache paths

# 4. Initialize database (Docker)
docker-compose up -d postgres
python scripts/transcribe.py --init-db

# 5. Verify setup
python -m pytest tests/test_core.py -v
```

### Development Commands
```bash
# Run single feed transcription (CLI)
python scripts/transcribe.py --feed "<broadcastify_url>" --duration 300 --output results.json

# Run with keyword filtering
python scripts/transcribe.py --feed "<url>" --keywords "tornado,severe,warning" --alert-level HIGH

# Run tests with coverage
pytest tests/test_core.py -v --cov=core

# Check logs in structured format
tail -f logs/transcriber.log | jq .  # Assumes structlog outputs JSON

# Docker deployment
docker-compose up --build
```

### Database Management
```sql
-- View recent transcriptions
SELECT id, feed_id, text, confidence, created_at FROM transcriptions ORDER BY created_at DESC LIMIT 10;

-- List detected alerts
SELECT id, transcription_id, keyword, alert_level, created_at FROM alerts WHERE created_at > NOW() - INTERVAL '1 hour';

-- Manage feeds
SELECT * FROM feeds WHERE active = true;
UPDATE feeds SET active = false WHERE name = 'feed_name';
```

## Code Patterns & Conventions

### Module Organization
- `core/`: Pure pipeline logic - can be imported and used programmatically
- `database/`: Data persistence - abstracted away in db.py (don't write raw SQL in core modules)
- `scripts/`: CLI entry points - orchestration only, business logic stays in core
- `config/`: Static configuration - feeds.json, model paths (loaded once at startup)

### Naming Conventions
- Classes: PascalCase (`TranscriberModel`, `VoiceActivityDetector`, `AudioStream`)
- Functions: snake_case (`transcribe_audio()`, `detect_keywords()`, `fetch_feed()`)
- Constants: UPPER_SNAKE_CASE (`DEFAULT_VAD_THRESHOLD`, `MODEL_CACHE_PATH`, `MAX_WORKERS`)
- Config keys: lowercase_with_underscores (`feed_url`, `update_interval`, `keyword_list`)

### Error Handling
- Model loading failures: Log with structlog, exit gracefully with helpful message
- Audio stream errors: Retry with exponential backoff, skip feed if max retries exceeded
- Database errors: Transaction rollback, log error with context, continue with next batch
- Keyword matching: Non-blocking - don't fail main pipeline on alert processing errors
- Pattern: Use try-except per logical unit, log context (feed ID, segment ID), allow graceful degradation

### Type Hints
- All function signatures must have type hints: `def transcribe_audio(path: str) -> TranscriptionResult:`
- Use Pydantic models for data validation: `class TranscriptionSegment(BaseModel):`
- Database models: SQLAlchemy ORM declarative base

### Testing Patterns
- Unit tests: Test each module independently (transcriber, vad, alerts)
- Mock strategy: Mock Broadcastify streams, use fixtures for test audio
- Fixtures: Provide example Pydantic models, sample audio chunks, mock database
- Coverage goal: 70%+ on core modules (exception: audio I/O mocking complexity)

### Logging
- Use structlog throughout (`structlog.get_logger()`)
- Include context: feed ID, segment ID, timestamp, processing duration
- Log levels:
  - `INFO`: Feed connected, transcription complete, alert triggered
  - `DEBUG`: VAD frame processing, confidence scores
  - `WARNING`: Retry attempt, degraded quality, low confidence
  - `ERROR`: Model loading failed, DB connection lost, critical keyword match

## Key Components

### 1. Audio Pipeline (`core/audio.py`)
Captures live Broadcastify streams via yt-dlp, pipes to ffmpeg for format conversion, yields raw audio chunks.
- Responsibility: Stream ingestion, format normalization, chunking strategy
- Interfaces: `AudioStream` class wrapping ffmpeg subprocess
- Handles: Reconnection logic, buffer management, chunk size optimization for ASR

### 2. Transcriber Module (`core/transcriber.py`)
Wraps NVidia Parakeet ASR model for inference on audio chunks.
- Responsibility: Model loading, inference, confidence tracking
- Interfaces: `TranscriberModel` - methods `load()`, `transcribe(audio_chunk: np.array) -> str`
- Handles: GPU memory management, batch processing for efficiency, error recovery

### 3. VAD (Voice Activity Detection) (`core/vad.py`)
Uses Silero VAD to skip silence and reduce unnecessary ASR calls.
- Responsibility: Detect speech vs. silence, threshold tuning
- Interfaces: `VoiceActivityDetector` - methods `detect(audio_chunk: np.array) -> bool`
- Handles: Frame-level processing, confidence scoring, silence skipping

### 4. Alerts Module (`core/alerts.py`)
Keyword matching against weather/emergency lexicon.
- Responsibility: Pattern detection, alert classification by severity
- Interfaces: `KeywordMatcher` - method `match(text: str) -> List[Alert]`
- Handles: Case-insensitive matching, fuzzy matching for common variations, confidence scoring

### 5. Database Layer (`database/db.py`)
SQLAlchemy ORM operations for PostgreSQL persistence.
- Responsibility: CRUD operations, schema management, connection pooling
- Interfaces: Functions `save_transcription()`, `log_alert()`, `get_active_feeds()`
- Handles: Transaction management, retry logic on connection loss, connection pooling

### 6. CLI Orchestrator (`scripts/transcribe.py`)
Main entry point - coordinates all modules, manages concurrency for multiple feeds.
- Responsibility: Argument parsing, module initialization, pipeline orchestration
- Interfaces: argparse for CLI, spawns worker threads/processes per feed
- Handles: Graceful shutdown, feed scheduling, result aggregation

## Integration Points

### External Services
- Broadcastify: Streams accessed via yt-dlp (no auth required, URL-based)
- PostgreSQL: Local Docker container (configure host/port in .env)
- FFmpeg: System dependency (installed in Dockerfile)
- NVidia GPU: Optional but recommended (falls back to CPU via PyTorch)

### Data Flow
1. Feed Capture: `scripts/transcribe.py` → `core/audio.py` (yt-dlp + ffmpeg)
2. Audio Processing: Raw stream → chunks via pydub
3. VAD Filtering: `core/vad.py` silences out non-speech
4. Transcription: Speech chunks → `core/transcriber.py` (Parakeet model)
5. Keyword Matching: Transcriptions → `core/alerts.py` (regex/fuzzy patterns)
6. Persistence: Results → `database/db.py` → PostgreSQL

### Configuration
- Feed URLs & Keywords: `config/feeds.json` (loaded at startup)
- Database Credentials: `.env` file (loaded via python-dotenv)
- Model Paths & Cache: `.env` (e.g., `MODEL_CACHE_PATH=/models`)
- Logging Level: `.env` (e.g., `LOG_LEVEL=INFO`)

## Getting Started

### 1. Clone & Setup
```bash
git clone <repo>
cd broadcastify-transcriber
python3.9 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
# Edit .env with:
# - DB_HOST=localhost, DB_PORT=5432, DB_NAME=broadcastify, DB_USER, DB_PASSWORD
# - MODEL_CACHE_PATH=./models (Parakeet cache location)
# - LOG_LEVEL=INFO
# - DEVICE=cuda (or cpu)
```

### 3. Add Feed URLs
Edit `config/feeds.json`:
```json
[
  {
    "name": "FireDept_Main",
    "url": "https://broadcastify.com/listen/feed/...",
    "keywords": ["structure", "fire", "incident"],
    "active": true
  }
]
```

### 4. Initialize Database & Run
```bash
docker-compose up -d postgres
python scripts/transcribe.py --init-db
python scripts/transcribe.py --feeds config/feeds.json --duration 3600
```

### 5. Check Results
```bash
# CLI: View recent transcriptions
python scripts/transcribe.py --list-recent 10

# Database: Query PostgreSQL directly
docker-compose exec postgres psql -U user -d broadcastify -c "SELECT * FROM transcriptions LIMIT 5;"
```

## Related Copilot Skills

This project uses the following copilot skills from `.github/copilot-skills/`:

### Backend Technologies
- `backend/fastapi/` - Reference for async patterns (future API wrapper)
- `backend/langchain/` - LLM integration patterns (potential for semantic alert classification)
- `backend/prisma/` - Alternative ORM patterns (we use SQLAlchemy, but reference for schema design)

### Operations & Deployment
- `operations/git-ops/` - Git workflows, commits, branching (for feature development)
- `deployment/cloudflare/` - Optional for exposing API (future enhancement)
- `deployment/hetzner/` - VPS deployment reference (if moving beyond Docker local)

### Documentation & Tools
- `documentation/context7/` - For referencing up-to-date library docs (NVidia NeMo, PyTorch)
- `generators/copilot-instructions-generator/` - For updating this file as project evolves

### AI Integration (Optional Future Use)
- `ai/claude/` - For semantic analysis of transcriptions
- `ai/openai/` - Alternative ASR via API (backup to local Parakeet model)

### Testing & Quality
- `testing/cypress/` - End-to-end testing patterns (for CLI/API testing)
- `security/security-review/` - Code review checklist before production

## Common Tasks & Examples

### Add a New Keyword
1. Edit `config/feeds.json` - add keyword to `keywords` array for feed
2. Update `core/alerts.py` - add case to `KeywordMatcher.match()` if pattern is complex
3. Test: `pytest tests/test_core.py::test_keyword_matching -v`
4. Deploy: `docker-compose up --build`

### Debug Low Confidence Transcriptions
1. Enable DEBUG logging: Set `LOG_LEVEL=DEBUG` in `.env`
2. Re-run: `python scripts/transcribe.py --feed <url> --duration 60`
3. Check logs: `tail -f logs/transcriber.log | jq '.confidence, .text'`
4. Inspect VAD: Lower `VAD_THRESHOLD` in `.env` to reduce silence skipping

### Add a New Feed
1. Get Broadcastify feed URL
2. Add entry to `config/feeds.json`: `{"name": "...", "url": "...", "keywords": [...], "active": true}`
3. Test stream: `python scripts/transcribe.py --feed "<url>" --duration 30`
4. Verify: Check logs for successful connection and transcription quality

### Deploy with Docker
```bash
docker-compose up --build         # First time, builds image
docker-compose up -d              # Subsequent runs, detached mode
docker-compose logs -f            # Follow logs
docker-compose down               # Stop and remove containers
```

## Code Quality Standards

- Type hints: Mandatory on all functions
- Docstrings: Module and class level (Google-style format)
- Tests: Minimum 70% coverage on core modules
- Formatting: Black (automatic with pre-commit)
- Linting: Pylint (GitHub Actions CI)
- Security: No credentials in code (use .env), sanitize logging
- Git: Conventional Commits (feat:, fix:, docs:, refactor:, test:, chore:)

## Important Notes

- GPU Optional: Code gracefully falls back to CPU (set `DEVICE=cpu` in .env)
- No Cloud: All data stays local - PostgreSQL container, no API calls for transcription
- Single Responsibility: Each module does one thing well - testable and reusable
- Minimal Dependencies: Only essential packages to keep Docker image small
- Production Ready: Structured logging, error handling, graceful shutdown, monitoring hooks

