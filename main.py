from telegram import Update
from telegram.ext import Application, CommandHandler
from config import logger, TELEGRAM_BOT_TOKEN
from handlers import team_command

def main() -> None:
    """Initializes runtime engines, binds command hooks, and launches polling threads."""
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    # Register commands to endpoints
    application.add_handler(CommandHandler("team", team_command))

    logger.info("Application successfully componentized. System Engine Online.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
