import os
import sys
import logging
from curl_cffi import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# Enable logging to track errors inside Docker container logs
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Global cache for static player data
PLAYER_DATABASE = {}

# --- 1. Static Database Loader ---
def load_databases():
    """Downloads the master player list and squad list, bypassing the WAF."""
    global PLAYER_DATABASE
    fifa_cookie = os.environ.get("FIFA_COOKIE")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://play.fifa.com/fantasy/team",
        "Origin": "https://play.fifa.com",
        "Cookie": fifa_cookie if fifa_cookie else ""
    }
    
    try:
        # Fetch Squads
        squads_resp = requests.get("https://play.fifa.com/json/fantasy/squads.json", headers=headers, impersonate="chrome")
        squads_resp.raise_for_status()
        squad_lookup = {str(squad["id"]): squad.get("abbreviation", "🏳️") for squad in squads_resp.json()}

        # Fetch Players
        players_resp = requests.get("https://play.fifa.com/json/fantasy/players.json", headers=headers, impersonate="chrome")
        players_resp.raise_for_status()
        
        for player in players_resp.json():
            squad_id = str(player.get("squadId"))
            
            # Extract player name based on real schema
            known_name = player.get("knownName")
            if known_name:
                player_name = known_name
            else:
                first_name = player.get("firstName", "")
                last_name = player.get("lastName", "")
                player_name = f"{first_name} {last_name}".strip()
                
            if not player_name:
                player_name = "Unknown Player"

            # Extract player points from nested stats schema
            stats = player.get("stats", {})
            points = stats.get("totalPoints", 0)

            # Force ID key to be a string to avoid lookups failing on variable types
            PLAYER_DATABASE[str(player["id"])] = {
                "name": player_name,
                "country": squad_lookup.get(squad_id, "🏳️"),
                "points": points 
            }
            
        logger.info("Player and Squad databases loaded successfully!")
    except Exception as e:
        logger.error(f"Failed to load static databases: {e}")

# --- 2. Live Data Fetcher ---
def fetch_fantasy_data(target_id: str = None):
    """Queries FIFA APIs. Directly utilizes the strict numeric ID path."""
    if not PLAYER_DATABASE:
        load_databases()

    fifa_cookie = os.environ.get("FIFA_COOKIE")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://play.fifa.com/fantasy/team",
        "Origin": "https://play.fifa.com",
        "Cookie": fifa_cookie if fifa_cookie else ""
    }

    try:
        # If no explicit ID is provided, grab the authenticated user's layout
        if not target_id:
            team_url = "https://play.fifa.com/api/en/fantasy/team"
            team_name_display = "My Team"
        else:
            team_url = f"https://play.fifa.com/api/en/fantasy/team/{target_id}"
            team_name_display = f"Team ID: {target_id}"
            
        logger.info(f"Attempting to fetch data from: {team_url}")
        
        team_response = requests.get(team_url, headers=headers, impersonate="chrome")
        team_response.raise_for_status()
        
        team_json = team_response.json()
        team_info = team_json.get("success", {})
        
        # --- MAP ACTIVE CHIPS ---
        active_chip = "None"
        chip_mappings = {
            "wildCard": "🃏 Wildcard",
            "twelfthMan": "🏃‍♂️ 12th Man",
            "maxCaptain": "🦸‍♂️ Max Captain",
            "maxCaptainBooster": "🚀 Max Captain Booster",
            "qualification": "✅ Qualification",
            "cleanSheet": "🛡️ Clean Sheet"
        }
        for json_key, readable_name in chip_mappings.items():
            if team_info.get(json_key) is not None:
                active_chip = readable_name
                break

        captain_id = team_info.get("captain")
        vice_id = team_info.get("vice")
        lineup_positions = team_info.get("lineup", {})
        bench_ids = team_info.get("benchOrder", [])
        
        round_points = 0
        
        # Format Starting XI & Accumulate Live Point Tallies
        formatted_lineup = []
        for position, player_ids in lineup_positions.items():
            for player_id in player_ids:
                p = PLAYER_DATABASE.get(str(player_id), {"name": f"ID {player_id}", "country": "🏳️", "points": 0})
                base_points = p["points"]
                
                if player_id == captain_id:
                    icon = "©️"
                    display_points = base_points * 2  # Double points for match captain
                elif player_id == vice_id:
                    icon = "(V)"
                    display_points = base_points
                else:
                    icon = ""
                    display_points = base_points
                    
                round_points += display_points
                formatted_lineup.append(f"| {p['country']} {p['name']} {icon} - <b>{display_points} pts</b>".strip())
                
        # Format Bench (Bench scores do not combine into current active points)
        formatted_bench = []
        for player_id in bench_ids:
            p = PLAYER_DATABASE.get(str(player_id), {"name": f"ID {player_id}", "country": "🏳️", "points": 0})
            formatted_bench.append(f"| {p['country']} {p['name']} - {p['points']} pts".strip())

        return {
            "team_name": team_name_display,
            "round_points": round_points,
            "active_chip": active_chip,
            "lineup": formatted_lineup,
            "bench": formatted_bench
        }
        
    except Exception as e:
        logger.error(f"API Fetch Error: {e}")
        raise e

# --- 3. Telegram Command Entrypoint ---
async def team_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_input = context.args[0] if context.args else None
    
    # CRUCIAL INPUT VALIDATION: Stop alpha characters from entering headers
    if user_input and not user_input.isdigit():
        await update.message.reply_text(
            "❌ <b>Invalid Search Input!</b>\n\n"
            "FIFA's servers protect user records and do not support searching via text usernames.\n\n"
            "Please provide a <b>Numeric Team ID</b> instead.\n"
            "💡 <i>Example: /team 105550</i>\n\n"
            "👉 <i>To check your own personal team setup, just use: /team</i>",
            parse_mode="HTML"
        )
        return

    if user_input:
        await update.message.reply_text(f"Syncing configuration data for Team ID: {user_input}...")
    else:
        await update.message.reply_text("Syncing your personal fantasy team data...")

    try:
        data = fetch_fantasy_data(user_input)
        
        # Build UI engine output layout matching project blueprints
        message = f"🛡️ <b>Team:</b> {data['team_name']}\n\n"
        message += "<b>Overall</b>\n"
        message += f"🅿️ Points --- - #️⃣ Rank --- - 🏆\n\n"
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
        await update.message.reply_text(f"❌ Failed to sync layout data: {str(e)}")

# --- 4. Main Runtime Daemon ---
def main() -> None:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        logger.error("TELEGRAM_BOT_TOKEN environment variable is missing!")
        sys.exit(1)

    application = Application.builder().token(bot_token).build()
    application.add_handler(CommandHandler("team", team_command))

    logger.info("Bot parsing sequences initialized.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
