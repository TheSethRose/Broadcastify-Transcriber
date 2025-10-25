# 🚀 Broadcastify Transcriber: MVP Implementation Plan 

## 📋 MVP Scope

**Goal:** Transcribe specific utterances from Broadcastify feeds, detect weather/emergency keywords, store locally.

**Core Features Only:**
- Real-time transcription of 1-3 feeds simultaneously
- Keyword detection for weather/emergency alerts
- Local PostgreSQL storage
- Simple CLI tool
- Docker deployment

---

## 🛠️ Tech Stack (Minimal)

### **Core Components**
| Component | Technology | Why |
|-----------|-----------|-----|
| **ASR Model** | nvidia/parakeet-tdt-0.6b-v2 | 6.05% WER, RTFx 3380, best for radio |
| **VAD** | silero-vad | Fast, CPU-friendly, production-ready |
| **Audio Capture** | yt-dlp + ffmpeg | Simple, handles Broadcastify URLs |
| **Audio Processing** | pydub | High-level API, easy to use |
| **Database** | PostgreSQL (Docker) | Local, reliable, no cloud |
| **Deployment** | Docker Compose | Single-command setup |

### **Dependencies (Minimal)**
```txt
# Core ASR
nvidia-nemo-toolkit[asr]==2.0.0
torch>=2.0.0

# VAD
torch  # Silero uses torch.hub

# Audio
yt-dlp
pydub
ffmpeg-python

# Database
psycopg2-binary
sqlalchemy

# Utils
python-dotenv
structlog  # Better logging
```

---

## 📁 Project Structure (Simplified)

```
broadcastify-transcriber/
├── core/
│   ├── models.py           # Data models (Pydantic)
│   ├── transcriber.py      # Parakeet wrapper
│   ├── vad.py              # Silero VAD
│   ├── audio.py            # Audio capture + processing
│   └── alerts.py           # Keyword matching
├── database/
│   ├── init.sql            # Schema
│   └── db.py               # Database operations
├── scripts/
│   └── transcribe.py       # Main CLI tool
├── config/
│   └── feeds.json          # Feed configuration
├── tests/
│   └── test_core.py        # Basic tests
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

**Total files: ~12** (vs 20+ in previous plan)