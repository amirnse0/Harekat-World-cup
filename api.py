from curl_cffi import requests
from config import logger, FIFA_COOKIE
from database import PLAYER_DATABASE, load_databases

def fetch_fantasy_data(target_id: str = None):
    """Directly interacts with the unauthenticated numeric endpoints on FIFA servers."""
    if not PLAYER_DATABASE:
        load_databases()

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://play.fifa.com/fantasy/team",
        "Origin": "https://play.fifa.com",
        "Cookie": FIFA_COOKIE
    }

    try:
        if not target_id:
            team_url = "https://play.fifa.com/api/en/fantasy/team"
            team_name_display = "My Team"
        else:
            team_url = f"https://play.fifa.com/api/en/fantasy/team/{target_id}"
            team_name_display = f"Team ID: {target_id}"
            
        logger.info(f"Connecting to Endpoint: {team_url}")
        team_response = requests.get(team_url, headers=headers, impersonate="chrome")
        team_response.raise_for_status()
        
        team_json = team_response.json()
        team_info = team_json.get("success", {})
        
        # Check active chip matrices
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
        
        # Format Starting XI Layout and process scoring logic
        formatted_lineup = []
        for position, player_ids in lineup_positions.items():
            for player_id in player_ids:
                p = PLAYER_DATABASE.get(str(player_id), {"name": f"ID {player_id}", "country": "🏳️", "points": 0})
                base_points = p["points"]
                
                if player_id == captain_id:
                    icon = "©️"
                    display_points = base_points * 2  
                elif player_id == vice_id:
                    icon = "(V)"
                    display_points = base_points
                else:
                    icon = ""
                    display_points = base_points
                    
                round_points += display_points
                formatted_lineup.append(f"| {p['country']} {p['name']} {icon} - <b>{display_points} pts</b>".strip())
                
        # Format Bench Array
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
        logger.error(f"Failed inside Live Server Fetch Sequence: {e}")
        raise e
