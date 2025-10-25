# Broadcastify Transcriber: PostgreSQL Schema Design

## Overview
Relational schema for storing radio feed metadata, transcriptions, and detected alerts.
Three primary tables with relationships and optimized indexes.

---

## Table 1: `feeds`
**Purpose:** Store metadata about Broadcastify radio feed sources

```sql
CREATE TABLE feeds (
  id SERIAL PRIMARY KEY,
  name VARCHAR(255) UNIQUE NOT NULL,
  url VARCHAR(2048) NOT NULL,
  keywords JSONB DEFAULT '[]'::jsonb,
  active BOOLEAN DEFAULT true,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
)
```

### Columns
| Column | Type | Purpose | Constraints |
|--------|------|---------|------------|
| `id` | SERIAL | Primary key | PK, auto-increment |
| `name` | VARCHAR(255) | Feed identifier | UNIQUE, NOT NULL (e.g., "FireDept_Main") |
| `url` | VARCHAR(2048) | Broadcastify stream URL | NOT NULL (https://broadcastify.com/listen/feed/...) |
| `keywords` | JSONB | Alert keywords config | DEFAULT [], stored as JSON array of objects: `[{"keyword": "fire", "level": "CRITICAL"}, ...]` |
| `active` | BOOLEAN | Feed enabled/disabled | DEFAULT true |
| `created_at` | TIMESTAMP TZ | Feed creation | DEFAULT CURRENT_TIMESTAMP |
| `updated_at` | TIMESTAMP TZ | Last update | DEFAULT CURRENT_TIMESTAMP (trigger to update) |

### Indexes
```sql
CREATE INDEX idx_feeds_active ON feeds(active);
CREATE INDEX idx_feeds_name ON feeds(name);
```

### Rationale
- JSONB for keywords allows flexible configuration without schema changes
- Active flag enables/disables feeds without deletion
- Timestamps track lifecycle for auditing

---

## Table 2: `transcriptions`
**Purpose:** Store audio segments with transcribed text and confidence scores

```sql
CREATE TABLE transcriptions (
  id BIGSERIAL PRIMARY KEY,
  feed_id INTEGER NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
  text TEXT NOT NULL,
  confidence FLOAT CHECK (confidence >= 0 AND confidence <= 1),
  duration FLOAT CHECK (duration > 0),
  created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
)
```

### Columns
| Column | Type | Purpose | Constraints |
|--------|------|---------|------------|
| `id` | BIGSERIAL | Primary key | PK, auto-increment (large due to volume) |
| `feed_id` | INTEGER | Foreign key to feeds | FK, NOT NULL, ON DELETE CASCADE |
| `text` | TEXT | Transcribed speech | NOT NULL, can be empty if no speech |
| `confidence` | FLOAT | ASR confidence score | 0-1 range, reflects transcription quality |
| `duration` | FLOAT | Audio segment length | In seconds, > 0 |
| `created_at` | TIMESTAMP TZ | Segment timestamp | NOT NULL, used for ordering |

### Indexes
```sql
CREATE INDEX idx_transcriptions_feed_created 
  ON transcriptions(feed_id, created_at DESC);
CREATE INDEX idx_transcriptions_created 
  ON transcriptions(created_at DESC);
CREATE INDEX idx_transcriptions_confidence 
  ON transcriptions(confidence DESC);
```

### Rationale
- `BIGSERIAL` accommodates large volume (1000+ transcriptions/hour)
- Composite index (feed_id, created_at) optimizes "get recent transcriptions by feed"
- ON DELETE CASCADE automatically removes related transcriptions if feed deleted
- Confidence index enables filtering by quality

---

## Table 3: `alerts`
**Purpose:** Store keyword matches and alert classifications

```sql
CREATE TABLE alerts (
  id BIGSERIAL PRIMARY KEY,
  transcription_id BIGINT NOT NULL REFERENCES transcriptions(id) ON DELETE CASCADE,
  keyword VARCHAR(255) NOT NULL,
  alert_level VARCHAR(50) NOT NULL CHECK (alert_level IN ('INFO', 'WARNING', 'CRITICAL')),
  confidence FLOAT CHECK (confidence >= 0 AND confidence <= 1),
  created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
)
```

### Columns
| Column | Type | Purpose | Constraints |
|--------|------|---------|------------|
| `id` | BIGSERIAL | Primary key | PK, auto-increment |
| `transcription_id` | BIGINT | Foreign key | FK to transcriptions, NOT NULL, ON DELETE CASCADE |
| `keyword` | VARCHAR(255) | Matched keyword | NOT NULL (e.g., "tornado", "structure fire") |
| `alert_level` | VARCHAR(50) | Severity classification | ENUM-style: INFO, WARNING, CRITICAL |
| `confidence` | FLOAT | Match confidence | 0-1, reflects keyword detection quality |
| `created_at` | TIMESTAMP TZ | Alert detection time | NOT NULL |

### Indexes
```sql
CREATE INDEX idx_alerts_level_created 
  ON alerts(alert_level, created_at DESC);
CREATE INDEX idx_alerts_transcription_id 
  ON alerts(transcription_id);
CREATE INDEX idx_alerts_keyword 
  ON alerts(keyword);
CREATE INDEX idx_alerts_created 
  ON alerts(created_at DESC);
```

### Rationale
- ENUM-style CHECK constraint on alert_level (PostgreSQL ENUM also possible)
- Index on (level, created_at) enables "get critical alerts from last hour"
- ON DELETE CASCADE removes alerts when transcription deleted
- Keyword index enables historical searches (e.g., find all "tornado" alerts)

---

## Relationships

```
feeds (1) ──────→ (N) transcriptions
  ↓
  └─ id ────────→ feed_id (FK, ON DELETE CASCADE)

transcriptions (1) ──────→ (N) alerts
  ↓
  └─ id ────────→ transcription_id (FK, ON DELETE CASCADE)
```

### Cascade Behavior
- **Feed deletion** → Deletes all related transcriptions → Deletes all related alerts
- Enables clean data cleanup without orphaned records

---

## Performance Considerations

### Query Patterns
1. **Recent transcriptions by feed:**
   ```sql
   SELECT * FROM transcriptions 
   WHERE feed_id = ? AND created_at > NOW() - INTERVAL '1 hour'
   ORDER BY created_at DESC LIMIT 100;
   ```
   **Index:** `idx_transcriptions_feed_created`

2. **Recent alerts by severity:**
   ```sql
   SELECT * FROM alerts 
   WHERE alert_level = 'CRITICAL' AND created_at > NOW() - INTERVAL '1 hour'
   ORDER BY created_at DESC;
   ```
   **Index:** `idx_alerts_level_created`

3. **Search transcriptions by keyword:**
   ```sql
   SELECT t.* FROM transcriptions t
   JOIN alerts a ON t.id = a.transcription_id
   WHERE a.keyword = 'tornado' AND a.created_at > NOW() - INTERVAL '7 days'
   ORDER BY a.created_at DESC;
   ```
   **Indexes:** `idx_alerts_keyword`, `idx_alerts_created`

### Partitioning (Future)
Consider partitioning `transcriptions` and `alerts` by date for tables >1GB:
```sql
CREATE TABLE transcriptions_2024_10 PARTITION OF transcriptions
  FOR VALUES FROM ('2024-10-01') TO ('2024-11-01');
```

---

## Data Volume Estimates

### Example Calculations
- **1 feed, 16 hours/day, 30s avg segments:**
  - ~2,000 transcriptions/day
  - ~60,000 transcriptions/month
  - ~730,000 transcriptions/year
  
- **Transcription row size:** ~500 bytes
  - ~365 MB/year per feed
  - **3 feeds × 1 year:** ~1 GB

- **Alerts:** ~5-10% of transcriptions match keywords
  - ~100,000 alerts/year (3 feeds)
  - **Alert row size:** ~200 bytes
  - **Total:** ~20 MB/year

### Retention Policy (Recommended)
- Keep transcriptions for **1 year** (365 days)
- Keep alerts for **2 years** for historical analysis
- Archive older data to cold storage or delete based on business requirements

---

## Schema Normalization

### Why NOT use separate keyword tables?
**Option A (Normalized):**
```sql
CREATE TABLE keywords (id SERIAL, name VARCHAR UNIQUE);
CREATE TABLE feed_keywords (feed_id INT, keyword_id INT);
```

**Decision:** Rejected. JSON in `feeds.keywords` sufficient for MVP (small dataset, simple queries).
**Future:** Convert to normalized schema if >1000 unique keywords across feeds.

### Why NOT use enums for alert_level?
**Option A (PostgreSQL ENUM):**
```sql
CREATE TYPE alert_level AS ENUM ('INFO', 'WARNING', 'CRITICAL');
```

**Decision:** Used CHECK constraint for portability across databases.

---

## Database Configuration

### PostgreSQL Settings
```sql
-- Connection pooling (set in connection string or pgBouncer)
-- Max connections per database: 100
-- Connection timeout: 30s

-- Locale
CREATE DATABASE broadcastify ENCODING 'UTF8' LOCALE 'en_US.UTF-8';
```

### Backup Strategy
```bash
# Daily backups
pg_dump broadcastify | gzip > backups/broadcastify_$(date +%Y%m%d).sql.gz

# Point-in-time recovery (WAL archiving)
archive_command = 'cp %p /var/lib/postgresql/archive/%f'
```

---

## Schema Diagram (ASCII Art)

```
┌─────────────────────────┐
│      feeds              │
├─────────────────────────┤
│ id (PK)                 │
│ name (UNIQUE)           │
│ url                     │
│ keywords (JSONB)        │
│ active                  │
│ created_at              │
│ updated_at              │
└────────────┬────────────┘
             │ 1
             │ id
             │
         (1:N) FK
             │
             │ feed_id
             │ N
┌────────────▼──────────────────┐
│   transcriptions              │
├───────────────────────────────┤
│ id (PK)                       │
│ feed_id (FK)                  │
│ text                          │
│ confidence                    │
│ duration                      │
│ created_at                    │
└────────────┬──────────────────┘
             │ 1
             │ id
             │
         (1:N) FK
             │
             │ transcription_id
             │ N
┌────────────▼──────────────────┐
│      alerts                   │
├───────────────────────────────┤
│ id (PK)                       │
│ transcription_id (FK)         │
│ keyword                       │
│ alert_level (CHECK)           │
│ confidence                    │
│ created_at                    │
└───────────────────────────────┘
```

---

## Next Steps

1. **Task 2.2:** Create `database/init.sql` from this design
2. **Task 2.3:** Implement SQLAlchemy ORM models (Feed, Transcription, Alert)
3. **Task 2.4:** Implement CRUD operations in `database/db.py`
4. **Testing:** Validate schema with real data (Task 2.x testing)
