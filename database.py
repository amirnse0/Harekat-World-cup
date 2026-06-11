from curl_cffi import requests
from config import logger, FIFA_COOKIE

# Central memory database cache
PLAYER_DATABASE = {}

def load_databases():
    """Downloads master player profiles and country codes, bypassing WAF layers."""
    global PLAYER_DATABASE
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://play.fifa.com/fantasy/team",
        "Origin": "https://play.fifa.com",
        "Cookie": FIFA_COOKIE
    }
    
    try:
        # Step A: Parse Country Abbreviations
        squads_resp = requests.get("https://play.fifa.com/json/fantasy/squads.json", headers=headers, impersonate="chrome")
        squads_resp.raise_for_status()
        squad_lookup = {str(squad["id"]): squad.get("abbreviation", "🏳️") for squad in squads_resp.json()}

        # Step B: Parse Roster Matrix
        players_resp = requests.get("https://play.fifa.com/json/fantasy/players.json", headers=headers, impersonate="chrome")
        players_resp.raise_for_status()
        
        for player in players_resp.json():
            squad_id = str(player.get("squadId"))
            
            # Extract player name patterns safely
            known_name = player.get("knownName")
            if known_name:
                player_name = known_name
            else:
                first_name = player.get("firstName", "")
                last_name = player.get("lastName", "")
                player_name = f"{first_name} {last_name}".strip()
                
            if not player_name:
                player_name = "Unknown Player"

            stats = player.get("stats", {})
            points = stats.get("totalPoints", 0)

            # Store mapping normalized as String values
            PLAYER_DATABASE[str(player["id"])] = {
                "name": player_name,
                "country": squad_lookup.get(squad_id, "🏳️"),
                "points": points 
            }
            
        logger.info("Player and Squad databases successfully updated into memory.")
    except Exception as e:
        logger.error(f"Critical execution catch inside Database Sync Routine: {e}")
