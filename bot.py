import os
import sys
import logging
# import requests
from curl_cffi import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# Enable logging to help track errors inside Docker container logs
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
            
            known_name = player.get("knownName")
            if known_name:
                player_name = known_name
            else:
                first_name = player.get("firstName", "")
                last_name = player.get("lastName", "")
                player_name = f"{first_name} {last_name}".strip()
                
            if not player_name:
                player_name = "Unknown Player"

            # --- NEW CODE: EXTRACT POINTS ---
            stats = player.get("stats", {})
            # You can change "totalPoints" to "lastRoundPoints" if you 
            # only want to show the points from the most recent matchweek!
            points = stats.get("totalPoints", 0)

            PLAYER_DATABASE[str(player["id"])] = {
                "name": player_name,
                "country": squad_lookup.get(squad_id, "🏳️"),
                "points": points # Save points to the dictionary
            }
            
        logger.info("Player and Squad databases loaded successfully!")
    except Exception as e:
        logger.error(f"Failed to load static databases: {e}")

# --- 2. Live Data Fetcher ---
def fetch_fantasy_data(target_username: str = None):
    """Queries FIFA APIs. Converts username to internal ID, then fetches team."""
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
        # If the user didn't provide a username, just fetch the logged-in user's team
        if not target_username:
            team_url = "https://play.fifa.com/api/en/fantasy/team"
            team_name_display = "My Team"
        else:
            # --- STEP 1: CONVERT USERNAME TO NUMERIC ID ---
            user_url = f"https://play.fifa.com/api/en/user?username={target_username}"
            logger.info(f"Looking up ID for username: {target_username}")
            
            user_response = requests.get(user_url, headers=headers, impersonate="chrome")
            user_response.raise_for_status()
            
            user_data = user_response.json()
            
            # Extract the ID using the exact JSON path you found
            numeric_id = user_data.get("success", {}).get("user", {}).get("id")
            
            if not numeric_id:
                raise Exception(f"Could not find numeric ID for username: {target_username}")
                
            logger.info(f"Found ID {numeric_id} for user {target_username}. Fetching team...")

            # --- STEP 2: FETCH THE TEAM USING THE NUMERIC ID ---
            team_url = f"https://play.fifa.com/api/en/fantasy/team/{numeric_id}"
            team_name_display = target_username
            
        # --- STEP 3: EXECUTE TEAM FETCH ---
        logger.info(f"Attempting to fetch data from: {team_url}")
        team_response = requests.get(team_url, headers=headers, impersonate="chrome")
        
        if team_response.status_code != 200:
            logger.error(f"Failed! Server returned Status {team_response.status_code} for URL: {team_url}")
            team_response.raise_for_status()
            
        team_json = team_response.json()
        team_info = team_json.get("success", {})
        
        captain_id = team_info.get("captain")
        vice_id = team_info.get("vice")
        lineup_positions = team_info.get("lineup", {})
        bench_ids = team_info.get("benchOrder", [])
        
        # Format Starting XI
        formatted_lineup = []
        for position, player_ids in lineup_positions.items():
            for player_id in player_ids:
                p = PLAYER_DATABASE.get(str(player_id), {"name": f"ID {player_id}", "country": "🏳️", "points": 0})
                
                # --- NEW CODE: CAPTAIN MATH & POINT DISPLAY ---
                base_points = p["points"]
                
                if player_id == captain_id:
                    icon = "©️"
                    display_points = base_points * 2 # Double points for captain
                elif player_id == vice_id:
                    icon = "(V)"
                    display_points = base_points
                else:
                    icon = ""
                    display_points = base_points
                    
                formatted_lineup.append(f"| {p['country']} {p['name']} {icon} - <b>{display_points} pts</b>".strip())
                
        # Format Bench
        formatted_bench = []
        for player_id in bench_ids:
            p = PLAYER_DATABASE.get(str(player_id), {"name": f"ID {player_id}", "country": "🏳️", "points": 0})
            formatted_bench.append(f"| {p['country']} {p['name']} - {p['points']} pts".strip())

        return {
            "team_name": team_name_display,
            "lineup": formatted_lineup,
            "bench": formatted_bench
        }
        
    except Exception as e:
        logger.error(f"API Fetch Error: {e}")
        raise Exception("Failed to sync team data.")

# --- 3. Telegram Command ---
async def team_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # If the user types an ID like "/team 105550", we capture it. 
    # If they just type "/team", target_id becomes None.
    target_id = context.args[0] if context.args else None
    
    if target_id:
        await update.message.reply_text(f"Fetching data for ID: {target_id}...")
    else:
        await update.message.reply_text("Fetching your team data...")

    try:
        data = fetch_fantasy_data(target_id)
        
        message = f"🛡️ <b>Team:</b> {data['team_name']}\n\n"
        message += "📋 <b>Lineup</b>\n"
        for player in data['lineup']:
            message += f"{player}\n"
        message += "|\n"
        for player in data['bench']:
            message += f"{player}\n"
            
        await update.message.reply_text(message, parse_mode="HTML")
    except Exception:
        await update.message.reply_text("❌ Failed to fetch team data. Please check the ID or your cookie.")

# --- 4. Main Deployment Routine ---
def main() -> None:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    
    if not bot_token:
        logger.error("TELEGRAM_BOT_TOKEN environment variable is missing!")
        sys.exit(1)

    # Correct configuration initialization
    application = Application.builder().token(bot_token).build()
    application.add_handler(CommandHandler("team", team_command))

    logger.info("Bot parsing sequences initialized.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
