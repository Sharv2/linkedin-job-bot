# LinkedIn Job Alert Bot

A Telegram bot that scrapes LinkedIn for crypto/web3 job postings and sends real-time alerts.

## Features

- Scrapes LinkedIn for blockchain, crypto, web3, DeFi jobs
- Sends individual job alerts to Telegram
- Deduplicates jobs to avoid repeat notifications
- Rate-limited message sending to avoid Telegram flood control
- Configurable keywords and search queries
- SQLite database for job tracking

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
playwright install chromium
```

2. Create `.env` file:
```
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

3. Run the bot:
```bash
python main.py
```

## Telegram Commands

- `/start` - Activate job alerts
- `/stop` - Pause job alerts
- `/status` - Check bot status
- `/keywords` - View current keywords
- `/setkeywords` - Update keywords

## Configuration

Edit `config/settings.json` to customize:
- Keywords to match
- Search queries
- Scrape interval
- Rate limiting

## Tech Stack

- Python 3.10+
- Playwright (headless browser scraping)
- python-telegram-bot
- SQLite
