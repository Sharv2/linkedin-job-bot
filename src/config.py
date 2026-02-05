"""Configuration manager for LinkedIn Job Alert Bot."""
import json
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Paths
BASE_DIR = Path(__file__).parent.parent
CONFIG_FILE = BASE_DIR / "config" / "settings.json"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)

# Telegram settings
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def load_settings() -> dict:
    """Load settings from JSON config file."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    return {
        "keywords": ["finance", "product manager", "crypto", "cryptocurrency", "bitcoin", "defi", "business development"],
        "required_filter": "remote",
        "scrape_interval_minutes": 30,
        "rate_limit_min_seconds": 5,
        "rate_limit_max_seconds": 15,
        "max_jobs_per_scrape": 50,
        "job_retention_days": 30
    }

def save_settings(settings: dict) -> None:
    """Save settings to JSON config file."""
    with open(CONFIG_FILE, "w") as f:
        json.dump(settings, f, indent=2)

def get_keywords() -> list:
    """Get current keyword list."""
    return load_settings().get("keywords", [])

def update_keywords(keywords: list) -> None:
    """Update keyword list."""
    settings = load_settings()
    settings["keywords"] = keywords
    save_settings(settings)

# Load settings on import
SETTINGS = load_settings()
