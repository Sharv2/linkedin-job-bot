"""Telegram bot for job alerts and user commands."""
import asyncio
from datetime import datetime
from typing import List

from telegram import Update, Bot
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telegram.constants import ParseMode
from telegram.error import RetryAfter, TimedOut

from src.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, get_keywords, update_keywords
from src.database import get_stats, get_bot_state, set_bot_state, mark_job_sent
from src.logger import logger


def format_job_message(job: dict) -> str:
    """Format job data as Telegram message with rich formatting."""
    keywords = ", ".join(job.get("matched_keywords", []))

    message = f"""
<b>{job['title']}</b>
<b>Company:</b> {job.get('company', 'Unknown')}
<b>Location:</b> {job.get('location', 'N/A')}
<b>Posted:</b> {job.get('posted_date', 'N/A')}
<b>Matched:</b> {keywords}

<a href="{job['link']}">Apply on LinkedIn</a>
"""
    return message.strip()


async def send_job_alert(bot: Bot, job: dict, retry_count: int = 0) -> bool:
    """Send a single job alert to the configured chat with retry logic."""
    try:
        message = format_job_message(job)
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=message,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=False
        )
        mark_job_sent(job["job_id"])
        return True
    except RetryAfter as e:
        if retry_count < 3:
            wait_time = e.retry_after + 1
            logger.warning(f"Flood control hit, waiting {wait_time}s before retry...")
            await asyncio.sleep(wait_time)
            return await send_job_alert(bot, job, retry_count + 1)
        logger.error(f"Max retries exceeded for job: {job.get('title', 'Unknown')}")
        return False
    except TimedOut:
        if retry_count < 2:
            await asyncio.sleep(5)
            return await send_job_alert(bot, job, retry_count + 1)
        return False
    except Exception as e:
        logger.error(f"Failed to send job alert: {e}")
        return False


async def send_job_alerts(jobs: List[dict]) -> int:
    """Send multiple job alerts. Returns count of successfully sent."""
    if not jobs:
        return 0

    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    sent_count = 0
    total = len(jobs)

    # Send summary message first
    await bot.send_message(
        chat_id=TELEGRAM_CHAT_ID,
        text=f"📋 Found {total} new crypto/web3 jobs! Sending alerts...",
        parse_mode=ParseMode.HTML
    )
    await asyncio.sleep(1)

    for i, job in enumerate(jobs, 1):
        success = await send_job_alert(bot, job)
        if success:
            sent_count += 1
            # Log progress every 10 jobs
            if sent_count % 10 == 0:
                logger.info(f"Sent {sent_count}/{total} job alerts")
        # 2 second delay between messages to stay under Telegram limits
        # Telegram allows ~30 messages per second to a chat, but better to be safe
        await asyncio.sleep(2)

    logger.info(f"Successfully sent {sent_count}/{total} job alerts")
    return sent_count


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command - activate alerts."""
    set_bot_state("alerts_enabled", "true")
    await update.message.reply_text(
        "Job alerts activated. You'll receive notifications for new matching jobs.\n\n"
        "Commands:\n"
        "/stop - Pause alerts\n"
        "/status - Check bot status\n"
        "/keywords - View current keywords\n"
        "/setkeywords <word1, word2> - Update keywords"
    )
    logger.info("Alerts activated via /start command")


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /stop command - pause alerts."""
    set_bot_state("alerts_enabled", "false")
    await update.message.reply_text(
        "Job alerts paused. Use /start to resume."
    )
    logger.info("Alerts paused via /stop command")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /status command - show bot health."""
    stats = get_stats()
    alerts_enabled = get_bot_state("alerts_enabled") == "true"

    status_text = f"""
<b>Bot Status</b>

<b>Alerts:</b> {'Enabled' if alerts_enabled else 'Paused'}
<b>Total jobs tracked:</b> {stats['total_jobs']}
<b>Alerts sent:</b> {stats['sent_jobs']}
<b>Last scrape:</b> {stats['last_scrape'] or 'Never'}
"""
    await update.message.reply_text(status_text.strip(), parse_mode=ParseMode.HTML)


async def keywords_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /keywords command - show current keywords."""
    keywords = get_keywords()
    keywords_list = "\n".join(f"• {kw}" for kw in keywords)

    await update.message.reply_text(
        f"<b>Current Keywords:</b>\n\n{keywords_list}\n\n"
        f"Use /setkeywords word1, word2, word3 to update",
        parse_mode=ParseMode.HTML
    )


async def setkeywords_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /setkeywords command - update keywords."""
    if not context.args:
        await update.message.reply_text(
            "Usage: /setkeywords keyword1, keyword2, keyword3\n\n"
            "Example: /setkeywords product manager, crypto, finance"
        )
        return

    # Parse keywords from command
    text = " ".join(context.args)
    new_keywords = [kw.strip() for kw in text.split(",") if kw.strip()]

    if not new_keywords:
        await update.message.reply_text("No valid keywords provided.")
        return

    update_keywords(new_keywords)

    keywords_list = "\n".join(f"• {kw}" for kw in new_keywords)
    await update.message.reply_text(
        f"<b>Keywords updated!</b>\n\n{keywords_list}\n\n"
        f"New keywords will be used in the next scrape cycle.",
        parse_mode=ParseMode.HTML
    )
    logger.info(f"Keywords updated: {new_keywords}")


def create_bot_application() -> Application:
    """Create and configure the Telegram bot application."""
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # Add command handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("stop", stop_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("keywords", keywords_command))
    application.add_handler(CommandHandler("setkeywords", setkeywords_command))

    return application


def is_alerts_enabled() -> bool:
    """Check if alerts are enabled."""
    state = get_bot_state("alerts_enabled")
    # Default to enabled if not set
    return state != "false"


async def send_startup_message() -> None:
    """Send startup notification."""
    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    try:
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text="🚀 <b>LinkedIn Job Bot Started</b>\n\nMonitoring for remote jobs in finance, product management, and crypto/DeFi.\n\nUse /status to check bot health.",
            parse_mode=ParseMode.HTML
        )
    except Exception as e:
        logger.error(f"Failed to send startup message: {e}")
