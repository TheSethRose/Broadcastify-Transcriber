# CLI Usage Guide - Broadcastify Transcriber

**Version:** 0.5.0  
**Phase:** 5 of 5 (MVP - Development Build)  
**Status:** Commands available, worker implementation in progress

---

## 🚀 Quick Start

### Installation

```bash
# Clone repository
git clone <repo>
cd broadcastify-transcriber

# Create virtual environment
python3.9 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure PostgreSQL (Docker)
docker-compose up -d postgres

# Initialize database
python scripts/transcribe.py --init-db

# Setup feeds configuration
cp config/feeds.json.example config/feeds.json
# Edit config/feeds.json with your feed URLs
```

### First Run

```bash
# Start transcription
python scripts/transcribe.py --feeds config/feeds.json --duration 300

# Show help
python scripts/transcribe.py --help
```

---

## 📋 Command Reference

### Transcription

#### `--feeds <FILE> [--duration <SECONDS>]`

Start real-time transcription of feeds from configuration file.

**Syntax:**
```bash
python scripts/transcribe.py --feeds config/feeds.json
python scripts/transcribe.py --feeds config/feeds.json --duration 3600
```

**Arguments:**
- `--feeds <FILE>` - Configuration file (default: config/feeds.json)
- `--duration <SECONDS>` - Transcription duration (default: unlimited)

**Examples:**
```bash
# Transcribe for 1 hour with default config
python scripts/transcribe.py --duration 3600

# Use custom config file
python scripts/transcribe.py --feeds my_feeds.json

# Transcribe for 5 minutes
python scripts/transcribe.py --feeds config/feeds.json --duration 300
```

**Output:**
- Streams transcriptions to console
- Displays alerts as they occur
- Logs all activity to log file
- Persists data to database

---

### Querying

#### `--list-recent <N> [--feed <FEED_NAME>] [--since <DATE>]`

Show N most recent transcriptions from database.

**Syntax:**
```bash
python scripts/transcribe.py --list-recent 50
```

**Arguments:**
- `--list-recent <N>` - Number of records to show
- `--feed <NAME>` - Filter by feed name (optional)
- `--since <DATE>` - Show records since date (optional)
- `--until <DATE>` - Show records until date (optional)

**Examples:**
```bash
# Show 50 most recent
python scripts/transcribe.py --list-recent 50

# Show 100 from Fire Dept feed
python scripts/transcribe.py --list-recent 100 --feed Fire_Dept_Main

# Show last 24 hours
python scripts/transcribe.py --list-recent 1000 --since "2025-10-23"
```

**Output:** Table format with timestamp, feed, text excerpt, confidence

---

#### `--list-alerts <LEVEL> [--since <DATE>] [--feed <FEED_NAME>]`

Show alerts by severity level with filtering.

**Syntax:**
```bash
python scripts/transcribe.py --list-alerts CRITICAL
```

**Arguments:**
- `--list-alerts <LEVEL>` - Alert level: CRITICAL, WARNING, INFO, ALL
- `--feed <NAME>` - Filter by feed (optional)
- `--since <DATE>` - Show since date (optional)
- `--until <DATE>` - Show until date (optional)

**Examples:**
```bash
# Show all critical alerts
python scripts/transcribe.py --list-alerts CRITICAL

# Show critical alerts from Fire Department
python scripts/transcribe.py --list-alerts CRITICAL --feed Fire_Dept_Main

# Show warnings from last 24 hours
python scripts/transcribe.py --list-alerts WARNING --since "2025-10-23"

# Show all alerts
python scripts/transcribe.py --list-alerts ALL
```

**Output:** Table with keyword, severity, confidence, timestamp

---

### Export

#### `--export-alerts <LEVEL> --format <FORMAT> [--output <FILE>]`

Export alerts in multiple formats.

**Syntax:**
```bash
python scripts/transcribe.py --export-alerts CRITICAL --format csv --output alerts.csv
```

**Arguments:**
- `--export-alerts <LEVEL>` - Alert level: CRITICAL, WARNING, INFO, ALL
- `--format <FORMAT>` - Export format: json, csv, html
- `--output <FILE>` - Output file path

**Examples:**
```bash
# Export critical alerts to CSV
python scripts/transcribe.py --export-alerts CRITICAL --format csv --output alerts.csv

# Export all alerts to JSON
python scripts/transcribe.py --export-alerts ALL --format json --output alerts.json

# Export warnings to HTML report
python scripts/transcribe.py --export-alerts WARNING --format html --output alert_report.html
```

**Formats:**
- **csv** - RFC 4180 compatible CSV (Excel-friendly)
- **json** - Full data with all fields
- **html** - Formatted HTML table with styling

---

#### `--export-transcriptions --format <FORMAT> [--output <FILE>]`

Export transcriptions from database.

**Syntax:**
```bash
python scripts/transcribe.py --export-transcriptions --format csv --output transcriptions.csv
```

**Arguments:**
- `--format <FORMAT>` - Export format: json, csv, html
- `--output <FILE>` - Output file path

---

### Statistics & Monitoring

#### `--stats`

Show system statistics and performance metrics.

**Syntax:**
```bash
python scripts/transcribe.py --stats
```

**Output:**
```
============================================================
SYSTEM STATISTICS
============================================================
  Total Transcriptions:        1,234
  Total Alerts:                  45
  Critical Alerts:               12
  Warning Alerts:                23
  Info Alerts:                   10
  Average Confidence:          92.5%
  Database Size:              45 MB
  System Uptime:            2 days 3h
  Last Activity:            30 seconds ago
============================================================
```

---

#### `--health`

Check system health and status.

**Syntax:**
```bash
python scripts/transcribe.py --health
```

**Output:**
```
============================================================
SYSTEM HEALTH
============================================================
  Database Connection:         ✓ OK
  Disk Space:                  ✓ OK (120 GB free)
  Memory Usage:                ✓ OK (512 MB / 16 GB)
  Feed Connectivity:           ✓ All feeds connected
  Last Backup:                 2025-10-24 10:15:00
  
  Overall Status: HEALTHY
============================================================
```

---

### Administration

#### `--init-db`

Initialize database schema and migrations.

**Syntax:**
```bash
python scripts/transcribe.py --init-db
```

**What it does:**
- Creates PostgreSQL tables
- Runs migrations
- Creates indexes
- Initializes default data

**Note:** Only run once at first setup

**Example:**
```bash
# After starting PostgreSQL with docker-compose
docker-compose up -d postgres
python scripts/transcribe.py --init-db
```

---

### Global Options

#### `--log-level <LEVEL>`

Set logging verbosity.

**Levels:** DEBUG, INFO, WARNING, ERROR (default: INFO)

**Examples:**
```bash
# Enable debug logging
python scripts/transcribe.py --log-level DEBUG --feeds config/feeds.json

# Quiet output
python scripts/transcribe.py --log-level ERROR --feeds config/feeds.json
```

---

#### `--quiet`

Suppress console output (logs still written to file).

**Example:**
```bash
python scripts/transcribe.py --quiet --feeds config/feeds.json
```

---

#### `--version`

Show version information.

**Example:**
```bash
python scripts/transcribe.py --version
# Output: transcribe.py 0.5.0
```

---

#### `--help`

Show help for CLI or specific command.

**Examples:**
```bash
# Show main help
python scripts/transcribe.py --help

# Show help for transcription command
python scripts/transcribe.py --feeds --help
```

---

## 📄 Configuration File Format

### feeds.json Structure

```json
[
  {
    "name": "Fire_Dept_Main",
    "url": "https://broadcastify.com/listen/feed/12345",
    "keywords": ["structure fire", "medical", "rescue"],
    "active": true
  },
  {
    "name": "Weather_NOAA",
    "url": "https://broadcastify.com/listen/feed/67890",
    "keywords": ["tornado", "warning", "watch"],
    "active": true
  },
  {
    "name": "Police_Secondary",
    "url": "https://broadcastify.com/listen/feed/11111",
    "keywords": [],
    "active": false
  }
]
```

### Field Descriptions

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| name | string | ✓ | Feed name (unique) |
| url | string | ✓ | Broadcastify feed URL |
| keywords | array | | Keywords to detect (case-insensitive) |
| active | bool | | Enable/disable feed (default: true) |

### Validation Rules

- ✓ URL must start with http:// or https://
- ✓ Name must be unique (no duplicates)
- ✓ Name cannot be empty
- ✓ At least one feed must be active
- ✓ Maximum 3 concurrent feeds
- ✓ Keywords normalized to lowercase

### Example: Adding a Feed

1. Edit `config/feeds.json`
2. Add new entry:
```json
{
  "name": "MyFeed",
  "url": "https://broadcastify.com/listen/feed/XXXXX",
  "keywords": ["keyword1", "keyword2"],
  "active": true
}
```
3. Save and reload application

---

## 🔍 Examples & Use Cases

### Use Case 1: Emergency Services Monitoring

Monitor fire department channel for critical incidents:

```bash
# Start monitoring (runs continuously)
python scripts/transcribe.py --feeds config/feeds.json

# Check for structure fires from last hour
python scripts/transcribe.py --list-alerts CRITICAL --since "2 hours ago"

# Generate daily report
python scripts/transcribe.py --export-alerts ALL --format html --output daily_report.html
```

---

### Use Case 2: Weather Alert Detection

Monitor NOAA radio for tornado warnings:

```bash
# Check for tornado warnings
python scripts/transcribe.py --list-alerts CRITICAL --feed Weather_NOAA

# Export tornado warnings to spreadsheet
python scripts/transcribe.py --list-alerts CRITICAL \
  --feed Weather_NOAA \
  --format csv \
  --output tornado_warnings.csv
```

---

### Use Case 3: Long-Term Recording & Analysis

Record continuously and analyze later:

```bash
# Run for 24 hours
python scripts/transcribe.py --feeds config/feeds.json --duration 86400

# Query statistics after recording
python scripts/transcribe.py --stats

# Find all incidents with keyword
python scripts/transcribe.py --list-recent 10000 | grep -i "incident"
```

---

### Use Case 4: System Health Check

Verify system is running correctly:

```bash
# Check health before starting
python scripts/transcribe.py --health

# Show statistics
python scripts/transcribe.py --stats

# Check logs for errors
python scripts/transcribe.py --log-level WARNING
```

---

## ⚙️ Environment Configuration

### Environment Variables

Create `.env` file with:

```bash
# Database
DB_HOST=localhost
DB_PORT=5432
DB_NAME=broadcastify
DB_USER=broadcastify
DB_PASSWORD=your_password

# Application
LOG_LEVEL=INFO
BROADCASTIFY_CONFIG=config/feeds.json

# Performance
BATCH_SIZE=100
MAX_FEEDS=3
```

### Loading Configuration

Environment variables are loaded from `.env` file automatically:

```bash
# Copy example
cp .env.example .env

# Edit with your values
nano .env

# Run application (will use .env settings)
python scripts/transcribe.py --feeds config/feeds.json
```

---

## 🔐 Security Best Practices

### Credentials

✓ Use `.env` file for credentials (not in code)  
✓ Never commit `.env` to git  
✓ Use strong database password  
✓ Limit file permissions (600)

### Data

✓ Regular backups of database  
✓ Encrypt sensitive data  
✓ Monitor access logs  
✓ Clean up old data periodically

### Logging

✓ Don't log credentials  
✓ Use appropriate log levels  
✓ Archive old logs  
✓ Review logs for anomalies

---

## 🐛 Troubleshooting

### Command Not Found

**Problem:** `command not found: python scripts/transcribe.py`

**Solution:** Use full path or activate virtual environment
```bash
source venv/bin/activate
python scripts/transcribe.py --help
```

---

### Configuration File Not Found

**Problem:** `Configuration file not found: config/feeds.json`

**Solution:** Create configuration file
```bash
cp config/feeds.json.example config/feeds.json
nano config/feeds.json  # Edit with your URLs
```

---

### Database Connection Error

**Problem:** `Error connecting to database`

**Solution:** 
1. Ensure PostgreSQL is running: `docker-compose up -d postgres`
2. Check database credentials in `.env`
3. Run database initialization: `python scripts/transcribe.py --init-db`

---

### No Results in Queries

**Problem:** `--list-recent` returns empty

**Solution:**
1. Ensure data has been transcribed
2. Check if database was initialized
3. Check date range filters
4. Look at logs for errors

---

### Performance Issues

**Problem:** Slow transcription or queries

**Solution:**
1. Reduce number of concurrent feeds
2. Increase batch size in `.env`
3. Check database indexes
4. Monitor CPU and memory usage

---

## 📊 Output Formats

### Table Format (Console)

```
ID   Feed            Text                                    Confidence  Created
1    Fire_Dept_Main  Structure fire at Main and 5th          95.2%      2025-10-24 14:32:15
2    Fire_Dept_Main  Units responding code 3                 92.8%      2025-10-24 14:32:45
3    Weather_NOAA    Tornado warning for county XYZ          98.1%      2025-10-24 14:35:22
```

### JSON Format

```json
[
  {
    "id": 1,
    "feed_name": "Fire_Dept_Main",
    "text": "Structure fire at Main and 5th",
    "confidence": 0.952,
    "timestamp": "2025-10-24T14:32:15Z"
  }
]
```

### CSV Format

```csv
id,feed_name,text,confidence,timestamp
1,Fire_Dept_Main,Structure fire at Main and 5th,0.952,2025-10-24T14:32:15Z
2,Fire_Dept_Main,Units responding code 3,0.928,2025-10-24T14:32:45Z
```

### HTML Format

```html
<table>
  <tr>
    <th>Feed</th>
    <th>Text</th>
    <th>Confidence</th>
    <th>Timestamp</th>
  </tr>
  <tr>
    <td>Fire_Dept_Main</td>
    <td>Structure fire at Main and 5th</td>
    <td>95.2%</td>
    <td>2025-10-24 14:32:15</td>
  </tr>
</table>
```

---

## 📚 Related Documentation

- **README.md** - Project overview
- **PHASE5_SPECIFICATION.md** - Requirements
- **PHASE5_IMPLEMENTATION_GUIDE.md** - Technical details
- **TROUBLESHOOTING.md** - Detailed troubleshooting
- **mvp.md** - MVP scope

---

## 💡 Tips & Tricks

### Chaining Commands

```bash
# Get critical alerts and count them
python scripts/transcribe.py --list-alerts CRITICAL | wc -l

# Export and open in Excel
python scripts/transcribe.py --export-alerts ALL --format csv --output alerts.csv
open alerts.csv
```

### Scripting

```bash
#!/bin/bash
# Daily backup script
python scripts/transcribe.py --export-alerts ALL --format json \
  --output backups/alerts_$(date +%Y%m%d).json
```

### Monitoring

```bash
# Watch for new critical alerts every 10 seconds
watch -n 10 'python scripts/transcribe.py --list-alerts CRITICAL | tail -5'
```

---

## 🆘 Getting Help

1. Check this guide for command syntax
2. Run `--help` on specific commands
3. Check troubleshooting section above
4. Review logs: `tail -f logs/transcriber.log`
5. Run with `--log-level DEBUG` for more info
6. Check GitHub issues

---

**CLI Usage Guide: COMPLETE** ✅

Version: 0.5.0  
Last Updated: October 24, 2025  
Status: Development Build

For implementation details, see PHASE5_IMPLEMENTATION_GUIDE.md

