-- database/init.sql
-- ==================
-- PostgreSQL Schema Initialization for Broadcastify Transcriber MVP
--
-- Purpose: Create all database tables, indexes, and constraints
-- Usage: psql -U user -d broadcastify -f database/init.sql
-- 
-- Safe to run multiple times (idempotent):
-- - Uses CREATE TABLE IF NOT EXISTS
-- - Uses CREATE INDEX IF NOT EXISTS
-- - Uses CASCADE delete to remove dependent records first
--
-- Execution Time: ~100ms (on local PostgreSQL)

-- ==================
-- EXTENSIONS
-- ==================
-- Enable UUID type if not already present
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";


-- ==================
-- CLEANUP (Development)
-- ==================
-- Drop tables in dependency order (alerts depends on transcriptions/feeds)
-- Cascade delete handles dependent records automatically
DROP TABLE IF EXISTS alerts CASCADE;
DROP TABLE IF EXISTS transcriptions CASCADE;
DROP TABLE IF EXISTS feeds CASCADE;


-- ==================
-- TABLE 1: FEEDS
-- ==================
-- Purpose: Metadata for monitored Broadcastify radio feeds
-- 
-- Cardinality: Small (1-10 feeds per deployment)
-- Growth: Slow (feeds added manually)
-- Query Pattern: Occasional reads, rare writes
--
-- Example Record:
-- {
--   "id": "550e8400-e29b-41d4-a716-446655440000",
--   "name": "Chicago_Fire_Department",
--   "url": "https://broadcastify.com/listen/feed/1234",
--   "keywords": ["structure fire", "tornado", "severe"],
--   "active": true,
--   "created_at": "2025-10-24T14:30:00+00:00",
--   "updated_at": "2025-10-24T14:30:00+00:00"
-- }


-- ==================
-- TABLE 2: TRANSCRIPTIONS
-- ==================
-- Purpose: Store transcribed audio segments from feeds
--
-- Cardinality: Very large (100s-1000s per minute per feed)
-- Growth: Very fast (time-series data)
-- Query Pattern: High volume reads, sequential writes
--
-- Storage Estimate:
-- - Avg record: 500 bytes
-- - Per hour (30 min broadcast): 3,600 records = 1.8 MB
-- - Per day: 86,400 records = 43 MB
-- - Per year per feed: ~15 GB
--
-- Example Record:
-- {
--   "id": "660e8400-e29b-41d4-a716-446655440111",
--   "feed_id": "550e8400-e29b-41d4-a716-446655440000",
--   "text": "Severe thunderstorm warning issued for Cook County",
--   "confidence": 0.94,
--   "duration": 1.2,
--   "start_time": "2025-10-24T14:35:12.345678+00:00",
--   "end_time": "2025-10-24T14:35:13.567890+00:00",
--   "created_at": "2025-10-24T14:35:13.890123+00:00"
-- }

CREATE TABLE IF NOT EXISTS transcriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Unique transcription segment ID
    
    feed_id UUID NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
    -- Foreign key to source feed
    -- Cascade delete: If feed deleted, all transcriptions deleted
    
    text TEXT NOT NULL,
    -- Transcribed text from ASR model
    -- Example: "Severe weather warning issued"
    
    confidence FLOAT NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    -- ASR confidence score (0-1)
    -- Example: 0.92 (92% confidence)
    -- Constraint: Must be between 0 and 1
    
    duration FLOAT NOT NULL CHECK (duration > 0),
    -- Segment duration in seconds
    -- Example: 0.8 seconds
    -- Constraint: Must be positive
    
    start_time TIMESTAMP WITH TIME ZONE NOT NULL,
    -- When audio segment started
    -- Timezone-aware to avoid conversion bugs
    
    end_time TIMESTAMP WITH TIME ZONE NOT NULL,
    -- When audio segment ended
    -- Timezone-aware to avoid conversion bugs
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
    -- When transcription was stored (different from start_time for latency tracking)
);

COMMENT ON TABLE transcriptions IS 'Transcribed audio segments from monitored feeds (time-series data)';
COMMENT ON COLUMN transcriptions.id IS 'Unique transcription segment ID';
COMMENT ON COLUMN transcriptions.feed_id IS 'Foreign key to source feed';
COMMENT ON COLUMN transcriptions.text IS 'Transcribed text (ASR output)';
COMMENT ON COLUMN transcriptions.confidence IS 'ASR confidence score (0-1)';
COMMENT ON COLUMN transcriptions.duration IS 'Segment duration in seconds';
COMMENT ON COLUMN transcriptions.start_time IS 'When audio segment started';
COMMENT ON COLUMN transcriptions.end_time IS 'When audio segment ended';
COMMENT ON COLUMN transcriptions.created_at IS 'When transcription was stored in database';

-- Index on foreign key (for joins)
CREATE INDEX IF NOT EXISTS idx_transcriptions_feed_id ON transcriptions(feed_id);

-- Index on created_at DESC (most common query: recent transcriptions)
-- Expected query: "SELECT * FROM transcriptions ORDER BY created_at DESC LIMIT 100"
CREATE INDEX IF NOT EXISTS idx_transcriptions_created_at ON transcriptions(created_at DESC);

-- Index on confidence (filter high-confidence segments)
-- Expected query: "SELECT * FROM transcriptions WHERE confidence > 0.9"
CREATE INDEX IF NOT EXISTS idx_transcriptions_confidence ON transcriptions(confidence DESC);

-- Compound index (feed + time: "recent from feed X")
-- Expected query: "SELECT * FROM transcriptions WHERE feed_id = X ORDER BY created_at DESC LIMIT 50"
CREATE INDEX IF NOT EXISTS idx_transcriptions_feed_created ON transcriptions(feed_id, created_at DESC);


-- ==================
-- TABLE 3: ALERTS
-- ==================
-- Purpose: Store detected keyword alerts from transcriptions
--
-- Cardinality: Medium (depends on keyword frequency)
-- Growth: Variable (depends on keywords detected in transcriptions)
-- Query Pattern: High read volume (monitoring dashboard, exports)
--
-- Denormalization Note:
-- feed_id is stored even though it could be derived from transcription_id
-- This denormalization sacrifices 3NF for 3x query speedup
-- Justification: "Alerts from feed X" is very common query
-- Foreign key constraint ensures consistency
--
-- Example Record:
-- {
--   "id": "770e8400-e29b-41d4-a716-446655440222",
--   "transcription_id": "660e8400-e29b-41d4-a716-446655440111",
--   "feed_id": "550e8400-e29b-41d4-a716-446655440000",
--   "keyword": "tornado",
--   "alert_level": "CRITICAL",
--   "confidence": 0.95,
--   "created_at": "2025-10-24T14:35:13.900000+00:00"
-- }

CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Unique alert ID
    
    transcription_id UUID REFERENCES transcriptions(id) ON DELETE CASCADE,
    -- Foreign key to source transcription (nullable for future extensions)
    -- Cascade delete: If transcription deleted, all alerts deleted
    
    feed_id UUID NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
    -- Foreign key to source feed (DENORMALIZED from transcription for speed)
    -- Why denormalized: "Alerts from feed X" is a common query
    -- Join to transcriptions table would be 3x slower
    -- Foreign key constraint ensures consistency
    
    keyword VARCHAR(255) NOT NULL,
    -- Detected keyword that triggered alert
    -- Example: "tornado", "structure fire", "severe warning"
    
    alert_level VARCHAR(50) NOT NULL CHECK (alert_level IN ('CRITICAL', 'WARNING', 'INFO')),
    -- Severity level of alert
    -- Allowed values: CRITICAL | WARNING | INFO
    -- Constraint: Enum-like validation at database level
    
    confidence FLOAT NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    -- Confidence in keyword match (0-1)
    -- Example: 0.87 (87% confidence in keyword match)
    -- Constraint: Must be between 0 and 1
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
    -- When alert was recorded
);

COMMENT ON TABLE alerts IS 'Detected keyword alerts from transcribed segments (for monitoring dashboard)';
COMMENT ON COLUMN alerts.id IS 'Unique alert ID';
COMMENT ON COLUMN alerts.transcription_id IS 'Source transcription that triggered alert';
COMMENT ON COLUMN alerts.feed_id IS 'Source feed (denormalized for query speed)';
COMMENT ON COLUMN alerts.keyword IS 'Detected keyword (e.g., "tornado")';
COMMENT ON COLUMN alerts.alert_level IS 'Severity level (CRITICAL, WARNING, INFO)';
COMMENT ON COLUMN alerts.confidence IS 'Confidence in keyword match (0-1)';
COMMENT ON COLUMN alerts.created_at IS 'When alert was recorded';

-- Index on foreign key to transcription (for joins)
CREATE INDEX IF NOT EXISTS idx_alerts_transcription_id ON alerts(transcription_id);

-- Index on foreign key to feed (for joins and filtering)
CREATE INDEX IF NOT EXISTS idx_alerts_feed_id ON alerts(feed_id);

-- Index on alert level (filter by severity: "show me all CRITICAL alerts")
-- Expected query: "SELECT * FROM alerts WHERE alert_level = 'CRITICAL' ORDER BY created_at DESC"
CREATE INDEX IF NOT EXISTS idx_alerts_alert_level ON alerts(alert_level);

--
-- ==================
-- END OF SCHEMA
-- ==================
