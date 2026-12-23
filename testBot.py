import os
PYTHON_HOME = r"C:\Users\venka\.cache\codex-runtimes\codex-primary-runtime\dependencies\python"
PYTHON_DLLS = os.path.join(PYTHON_HOME, "DLLs")

if hasattr(os, "add_dll_directory"):
    os.add_dll_directory(PYTHON_HOME)
    os.add_dll_directory(PYTHON_DLLS)

def load_dotenv_file(path=".env"):
    if not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

load_dotenv_file()

import discord
from discord.ext import commands

import asyncio

from helper import Helper
from riotwatcher import LolWatcher, RiotWatcher, TftWatcher
from tft_tracker import TftTracker

# Polling configuration
SUMMONERS_TO_POLL = [
    ("PeteThePikachu18", "NA1"),
    ("NotBvcxiuy", "NA1"),
    ("All Knower", "NA1"),
    ("xarz", "ezpz"),
    ("MrGulabJamunBoi", "booby"),
    ("2 STROKE GOAT", "urmom"),
    ("NigiriSimp", "sushi"),
    ("Scaredrew", "4174"),
]
previous_lp = {}  # Store previous LP for each summoner
previous_rank = {}  # Store previous rank (tier+division) for each summoner
last_match_ids = {}  # Store last match ID for each summoner
poll_channel = None  # Channel to send updates to
poll_task = None  # Background task reference for LP polling
poll_games_task = None  # Background task reference for games polling
poll_tft_task = None  # Background task reference for TFT polling

TIER_ORDER = {
    "IRON": 0,
    "BRONZE": 1,
    "SILVER": 2,
    "GOLD": 3,
    "PLATINUM": 4,
    "EMERALD": 5,
    "DIAMOND": 6,
    "MASTER": 7,
    "GRANDMASTER": 8,
    "CHALLENGER": 9,
}
DIVISION_OFFSET = {"IV": 0, "III": 100, "II": 200, "I": 300}
ELITE_TIERS = {"MASTER", "GRANDMASTER", "CHALLENGER"}

intents = discord.Intents.default()
intents.message_content = True

APPLICATION_ID = 1523874542148391154
APPLICATION_PUBLIC_KEY = "73f337898f9bd064a99d6fce9d34e320f002fe507cc5c13a78f97ccacd635a4b"

bot = commands.Bot(command_prefix="!", intents=intents, application_id=APPLICATION_ID, help_command=None)

helper = Helper()

api_key = os.getenv("RIOT_API_KEY")
if not api_key:
    raise RuntimeError("RIOT_API_KEY is not set. Put it in your environment or .env file.")
watcher = LolWatcher(api_key)
riot_watcher = RiotWatcher(api_key)
tft_api_key = os.getenv("TFT_API_KEY") or api_key
tft_tracker = TftTracker(
    TftWatcher(tft_api_key, timeout=15),
    RiotWatcher(tft_api_key, timeout=15),
    SUMMONERS_TO_POLL,
    lambda: poll_channel,
)

def ladder_points(tier, division, lp):
    """Return a comparable LP total for ranks below Master.

    A tier contains four 100-LP divisions, so this keeps promotions from
    appearing as large LP losses when the displayed LP resets in the new tier.
    """
    tier_index = TIER_ORDER.get(tier)
    division_offset = DIVISION_OFFSET.get(division)
    if tier_index is None:
        return None

    if tier in ELITE_TIERS:
        # Master+ has no meaningful divisions; its displayed LP is already the
        # useful measure within that part of the ladder.
        division_offset = 0
    elif division_offset is None:
        return None

    return tier_index * 400 + division_offset + lp

def calculate_lp_change(previous_rank, previous_lp, current_tier, current_division, current_lp):
    """Calculate LP movement, including promotions between divisions and tiers."""
    try:
        previous_tier, previous_division = previous_rank.split(maxsplit=1)
    except ValueError:
        return current_lp - previous_lp

    # Master, Grandmaster, and Challenger do not use the four-division ladder.
    # Their displayed LP is the best available comparison, including when a
    # player moves between those three tiers.
    if previous_tier in ELITE_TIERS and current_tier in ELITE_TIERS:
        return current_lp - previous_lp

    previous_total = ladder_points(previous_tier, previous_division, previous_lp)
    current_total = ladder_points(current_tier, current_division, current_lp)
    if previous_total is None or current_total is None:
        return current_lp - previous_lp

    return current_total - previous_total

async def poll_lp_changes():
    global previous_lp, poll_channel
    region = 'na1'
    while True:
        for game_name, tag_line in SUMMONERS_TO_POLL:
            try:
                # Get account info
                account = riot_watcher.account.by_riot_id('AMERICAS', game_name, tag_line)
                puuid = account['puuid']
                
                # Get league entries
                league_entries = watcher.league.by_puuid(region, puuid)
                
                solo_queue = None
                for entry in league_entries:
                    if entry['queueType'] == 'RANKED_SOLO_5x5':
                        solo_queue = entry
                        break
                
                if solo_queue:
                    current_lp = solo_queue['leaguePoints']
                    current_rank = f"{solo_queue['tier']} {solo_queue['rank']}"
                    key = f"{game_name}#{tag_line}"
                    
                    rank_change_text = ""
                    if key in previous_rank and previous_rank[key] != current_rank:
                        rank_change_text = f"\nRank changed: {previous_rank[key]} -> {current_rank}"

                    if key in previous_lp and previous_lp[key] != current_lp:
                        lp_change = calculate_lp_change(
                            previous_rank.get(key, current_rank),
                            previous_lp[key],
                            solo_queue['tier'],
                            solo_queue['rank'],
                            current_lp,
                        )
                        change_type = "gained" if lp_change > 0 else "lost"
                        
                        # Get last match
                        matchlist = watcher.match.matchlist_by_puuid(region, puuid, count=1, queue=420)
                        if matchlist:
                            match_data = watcher.match.by_id(region, matchlist[0])
                            participant = next(p for p in match_data['info']['participants'] if p['puuid'] == puuid)
                            champion = participant['championName']
                            win = participant['win']
                            kda = f"{participant['kills']}/{participant['deaths']}/{participant['assists']}"
                            duration = match_data['info']['gameDuration'] // 60
                            
                            message = f"**LP Change Detected for {key}:**\n"
                            message += f"LP {change_type}: {abs(lp_change)}\n"
                            message += f"{current_rank} ({current_lp} LP)\n"
                            message += f"Last Game: {champion} - {'Win' if win else 'Loss'} | KDA: {kda} | Duration: {duration}min"
                            message += rank_change_text
                
                            if poll_channel:
                                await poll_channel.send(message)

                    previous_lp[key] = current_lp
                    previous_rank[key] = current_rank
                    
            except Exception as e:
                print(f"Error polling {game_name}#{tag_line}: {e}")
            
            await asyncio.sleep(5)

async def poll_new_games():
    global last_match_ids, poll_channel
    region = 'na1'
    while True:
        for game_name, tag_line in SUMMONERS_TO_POLL:
            try:
                # Get account info
                account = riot_watcher.account.by_riot_id('AMERICAS', game_name, tag_line)
                puuid = account['puuid']
                
                # Get last match (any queue)
                matchlist = watcher.match.matchlist_by_puuid(region, puuid, count=1)
                if matchlist:
                    current_match_id = matchlist[0]
                    key = f"{game_name}#{tag_line}"
                    
                    if key not in last_match_ids or last_match_ids[key] != current_match_id:
                        # New match detected
                        match_data = watcher.match.by_id(region, current_match_id)
                        participant = next(p for p in match_data['info']['participants'] if p['puuid'] == puuid)
                        champion = participant['championName']
                        win = participant['win']
                        kda = f"{participant['kills']}/{participant['deaths']}/{participant['assists']}"
                        duration = match_data['info']['gameDuration'] // 60
                        queue_id = match_data['info']['queueId']
                        queue_name = get_queue_name(queue_id)  # Helper function to get queue name
                        
                        message = f"**New Game Detected for {key}:**\n"
                        message += f"Champion: {champion} | Result: {'Win' if win else 'Loss'}\n"
                        message += f"KDA: {kda} | Duration: {duration}min | Queue: {queue_name}"
                        
                        if poll_channel:
                            await poll_channel.send(message)
                        
                        last_match_ids[key] = current_match_id
                    
            except Exception as e:
                print(f"Error polling games for {game_name}#{tag_line}: {e}")
            
            await asyncio.sleep(10)

def get_queue_name(queue_id):
    # Simple mapping for common queues
    queue_map = {
        420: "Ranked Solo/Duo",
        440: "Ranked Flex",
        450: "ARAM",
        400: "Normal Draft",
        430: "Normal Blind",
        700: "Clash",
        1020: "One for All",
        1400: "Ultimate Spellbook",
        1900: "URF",
    }
    return queue_map.get(queue_id, f"Queue {queue_id}")

@bot.event
async def on_ready():
    global poll_channel, poll_task, poll_games_task, poll_tft_task, previous_lp, previous_rank, last_match_ids
    print(f"Connected as {bot.user}")

    # auto-start polling on startup
    guild = bot.guilds[0] if bot.guilds else None
    if guild:
        poll_channel = discord.utils.get(guild.channels, name='general')
    
    if not poll_channel:
        print('No #general channel found; polling output not set.')
    
    if not (poll_task and not poll_task.done()):
        # Initialize LP cache and start LP polling
        region = 'na1'
        for game_name, tag_line in SUMMONERS_TO_POLL:
            try:
                account = riot_watcher.account.by_riot_id('AMERICAS', game_name, tag_line)
                league_entries = watcher.league.by_puuid(region, account['puuid'])
                solo_queue = next((entry for entry in league_entries if entry['queueType'] == 'RANKED_SOLO_5x5'), None)
                if solo_queue:
                    key = f"{game_name}#{tag_line}"
                    previous_lp[key] = solo_queue['leaguePoints']
                    previous_rank[key] = f"{solo_queue['tier']} {solo_queue['rank']}"
            except Exception as e:
                print(f"Error initializing LP for {game_name}#{tag_line}: {e}")
        poll_task = asyncio.create_task(poll_lp_changes())
        print('LP polling started.')

    if not (poll_games_task and not poll_games_task.done()):
        # Initialize last match IDs and start game polling
        region = 'na1'
        for game_name, tag_line in SUMMONERS_TO_POLL:
            try:
                account = riot_watcher.account.by_riot_id('AMERICAS', game_name, tag_line)
                matchlist = watcher.match.matchlist_by_puuid(region, account['puuid'], count=1)
                if matchlist:
                    last_match_ids[f"{game_name}#{tag_line}"] = matchlist[0]
            except Exception as e:
                print(f"Error initializing last match for {game_name}#{tag_line}: {e}")
        poll_games_task = asyncio.create_task(poll_new_games())
        print('Game polling started.')

    if not (poll_tft_task and not poll_tft_task.done()):
        poll_tft_task = asyncio.create_task(tft_tracker.run())
        print('TFT LP and placement polling started.')

@bot.command()
async def champions(ctx):
    await ctx.send(helper.generate_role_champ())

@bot.command()
async def help(ctx):
    help_text = (
        "**League / TFT Bot Commands**\n"
        "`!champions` - gives a random role/champion assignment.\n\n"
        "**Auto Updates**\n"
        "The bot watches tracked summoners and posts League rank changes and new game updates automatically.\n"
        "It also posts TFT ranked LP changes and match placements for the same players."
    )
    await ctx.send(help_text)

discord_token = os.getenv("DISCORD_BOT_TOKEN")
if not discord_token:
    raise RuntimeError("DISCORD_BOT_TOKEN is not set. Put it in your environment or .env file.")

bot.run(discord_token)
