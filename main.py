"""Main entry point for LinkedIn Job Alert Bot."""
import asyncio
import signal
import sys
from datetime import datetime

# Add src to path for imports
sys.path.insert(0, str(__file__).rsplit("\\", 1)[0])

from src.config import SETTINGS, get_keywords, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
from src.logger import logger
from src.database import save_job, cleanup_old_jobs, set_bot_state
from src.scraper import scrape_linkedin_jobs
from src.filter import filter_jobs
from src.bot import send_job_alerts, is_alerts_enabled, send_startup_message, create_bot_application

# Global flag for graceful shutdown
running = True


async def scrape_and_notify() -> None:
    """Run one scrape cycle: scrape -> filter -> dedupe -> notify."""
    logger.info("Starting scrape cycle...")

    try:
        # Get current keywords
        keywords = get_keywords()
        logger.info(f"Keywords: {keywords}")

        # Scrape LinkedIn
        jobs = await scrape_linkedin_jobs(keywords)
        logger.info(f"Scraped {len(jobs)} jobs")

        if not jobs:
            logger.info("No jobs found in this cycle")
            return

        # Filter jobs
        filtered_jobs = filter_jobs(jobs)
        logger.info(f"After filtering: {filtered_jobs}")

        # Save and deduplicate
        new_jobs = []
        for job in filtered_jobs:
            if save_job(job):  # Returns True if new
                new_jobs.append(job)

        logger.info(f"New jobs: {len(new_jobs)}")

        # Send alerts if enabled
        if new_jobs and is_alerts_enabled():
            sent = await send_job_alerts(new_jobs)
            logger.info(f"Sent {sent} job alerts")
        elif new_jobs:
            logger.info(f"Alerts paused - {len(new_jobs)} jobs not sent")

        # Cleanup old jobs periodically
        cleanup_old_jobs()

    except Exception as e:
        logger.error(f"Error in scrape cycle: {e}")


async def scheduler_loop() -> None:
    """Main scheduler loop - runs scrape every N minutes."""
    interval = SETTINGS.get("scrape_interval_minutes", 30)
    logger.info(f"Scheduler starting - scraping every {interval} minutes")

    # Run immediately on start
    await scrape_and_notify()

    while running:
        # Wait for next interval
        await asyncio.sleep(interval * 60)

        if not running:
            break

        await scrape_and_notify()


async def main() -> None:
    """Main entry point."""
    global running

    # Validate configuration
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set in .env")
        sys.exit(1)

    if not TELEGRAM_CHAT_ID:
        logger.error("TELEGRAM_CHAT_ID not set in .env")
        sys.exit(1)

    logger.info("=" * 50)
    logger.info("LinkedIn Job Alert Bot Starting")
    logger.info("=" * 50)

    # Initialize alerts as enabled
    set_bot_state("alerts_enabled", "true")

    # Send startup message
    await send_startup_message()

    # Create bot application
    application = create_bot_application()

    # Start bot polling in background
    await application.initialize()
    await application.start()
    await application.updater.start_polling(drop_pending_updates=True)

    logger.info("Telegram bot started - listening for commands")

    # Run scheduler
    try:
        await scheduler_loop()
    except asyncio.CancelledError:
        logger.info("Scheduler cancelled")
    finally:
        # Cleanup
        logger.info("Shutting down...")
        await application.updater.stop()
        await application.stop()
        await application.shutdown()


def signal_handler(sig, frame):
    """Handle shutdown signals."""
    global running
    logger.info("Shutdown signal received")
    running = False


if __name__ == "__main__":
    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Run the bot
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)
