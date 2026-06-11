from telegram import Update
from telegram.ext import ContextTypes
from api import fetch_fantasy_data

async def team_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Validates parameters, routes queries, and builds custom HTML UI responses."""
    user_input = context.args[0] if context.args else None
    
    # Block text usernames cleanly right at the front gate
    if user_input and not user_input.isdigit():
        await update.message.reply_text(
            "❌ <b>Input Validation Error</b>\n\n"
            "FIFA security configurations completely isolate profile names from public API paths.\n\n"
            "Please explicitly enter a <b>Numeric Team ID</b>.\n"
            "💡 <i>Example: /team 105550</i>\n\n"
            "👉 <i>To query your default personal setup, just type: /team</i>",
            parse_mode="HTML"
        )
        return

    if user_input:
        await update.message.reply_text(f"Syncing data parameters for Team ID: {user_input}...")
    else:
        await update.message.reply_text("Syncing your personal fantasy configurations...")

    try:
        data = fetch_fantasy_data(user_input)
        
        # Build layout output matching system UI blueprints
        message = f"🛡️ <b>Team:</b> {data['team_name']}\n\n"
        message += "<b>Overall</b>\n"
        message += "🅿️ Points --- - #️⃣ Rank --- - 🏆\n\n"
        message += "<b>Round 1</b>\n"
        message += f"🅿️ Points {data['round_points']}\n"
        message += f"⚡ <b>Active Chip:</b> {data['active_chip']}\n"
        message += "🔄 <b>Free Transfers</b> ∞\n"
        message += "💵 <b>Value</b> $100.0m\n\n"
        
        message += "📋 <b>R1 Lineup</b>\n"
        for player in data['lineup']:
            message += f"{player}\n"
        message += "|\n"
        for player in data['bench']:
            message += f"{player}\n"
            
        await update.message.reply_text(message, parse_mode="HTML")
    except Exception as e:
        await update.message.reply_text(f"❌ Synchronization Fault: Pipeline dropped query request.")
