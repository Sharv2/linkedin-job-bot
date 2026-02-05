"""SQLite database for job tracking and duplicate detection."""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from src.config import DATA_DIR, SETTINGS
from src.logger import logger

DB_PATH = DATA_DIR / "jobs.db"

def get_connection() -> sqlite3.Connection:
    """Get database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_database() -> None:
    """Initialize database tables."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            company TEXT,
            location TEXT,
            link TEXT NOT NULL,
            posted_date TEXT,
            matched_keywords TEXT,
            first_seen_at TEXT NOT NULL,
            sent_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bot_state (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_first_seen ON jobs(first_seen_at)
    """)

    conn.commit()
    conn.close()
    logger.info("Database initialized")

def job_exists(job_id: str) -> bool:
    """Check if job was already seen."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM jobs WHERE job_id = ?", (job_id,))
    result = cursor.fetchone() is not None
    conn.close()
    return result

def save_job(job: dict) -> bool:
    """Save a new job to database. Returns True if new, False if exists."""
    if job_exists(job["job_id"]):
        return False

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO jobs (job_id, title, company, location, link, posted_date, matched_keywords, first_seen_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        job["job_id"],
        job["title"],
        job.get("company", "Unknown"),
        job.get("location", ""),
        job["link"],
        job.get("posted_date", ""),
        ",".join(job.get("matched_keywords", [])),
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()
    return True

def mark_job_sent(job_id: str) -> None:
    """Mark job as sent to Telegram."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE jobs SET sent_at = ? WHERE job_id = ?",
        (datetime.now().isoformat(), job_id)
    )
    conn.commit()
    conn.close()

def get_stats() -> dict:
    """Get bot statistics."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM jobs")
    total_jobs = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM jobs WHERE sent_at IS NOT NULL")
    sent_jobs = cursor.fetchone()[0]

    cursor.execute("SELECT MAX(first_seen_at) FROM jobs")
    last_scrape = cursor.fetchone()[0]

    conn.close()

    return {
        "total_jobs": total_jobs,
        "sent_jobs": sent_jobs,
        "last_scrape": last_scrape
    }

def cleanup_old_jobs() -> int:
    """Remove jobs older than retention period. Returns count deleted."""
    retention_days = SETTINGS.get("job_retention_days", 30)
    cutoff = (datetime.now() - timedelta(days=retention_days)).isoformat()

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM jobs WHERE first_seen_at < ?", (cutoff,))
    deleted = cursor.rowcount
    conn.commit()
    conn.close()

    if deleted > 0:
        logger.info(f"Cleaned up {deleted} old jobs")

    return deleted

def get_bot_state(key: str) -> Optional[str]:
    """Get bot state value."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM bot_state WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def set_bot_state(key: str, value: str) -> None:
    """Set bot state value."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO bot_state (key, value) VALUES (?, ?)",
        (key, value)
    )
    conn.commit()
    conn.close()

# Initialize database on import
init_database()
