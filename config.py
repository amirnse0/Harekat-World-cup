import os
import sys
import logging

# Set up centralized log mapping
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", 
    level=logging.INFO
)
logger = logging.getLogger("FIFA_BOT")

# Load environment configs safely
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
FIFA_COOKIE = os.environ.get("FIFA_COOKIE", "")

if not TELEGRAM_BOT_TOKEN:
    logger.error("CRITICAL CONFIG ERROR: TELEGRAM_BOT_TOKEN is entirely missing.")
    sys.exit(1)
