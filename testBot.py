import os
from datetime import datetime, timedelta, timezone

from google.oauth2 import service_account
from googleapiclient.discovery import build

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
import re

from helper import Helper
from riotwatcher import LolWatcher, RiotWatcher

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
ready_states = {}

intents = discord.Intents.default()
intents.message_content = True

APPLICATION_ID = 1523874542148391154
APPLICATION_PUBLIC_KEY = "73f337898f9bd064a99d6fce9d34e320f002fe507cc5c13a78f97ccacd635a4b"

bot = commands.Bot(command_prefix="!", intents=intents, application_id=APPLICATION_ID, help_command=None)

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID")
GCP_ZONE = os.getenv("GCP_ZONE")
PALWORLD_INSTANCE = os.getenv("PALWORLD_INSTANCE")
PALWORLD_PORT = os.getenv("PALWORLD_PORT", "8211")


credentials = service_account.Credentials.from_service_account_file(
    os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
)

compute = build(
    "compute",
    "v1",
    credentials=credentials
)

def get_instance():

    return compute.instances().get(
        project=GCP_PROJECT_ID,
        zone=GCP_ZONE,
        instance=PALWORLD_INSTANCE
    ).execute()


def get_vm_status():

    return get_instance()["status"]


def get_external_ip():

    instance = get_instance()

    return (
        instance["networkInterfaces"][0]
        ["accessConfigs"][0]
        ["natIP"]
    )


async def start_vm():

    compute.instances().start(
        project=GCP_PROJECT_ID,
        zone=GCP_ZONE,
        instance=PALWORLD_INSTANCE
    ).execute()


async def stop_vm():

    compute.instances().stop(
        project=GCP_PROJECT_ID,
        zone=GCP_ZONE,
        instance=PALWORLD_INSTANCE
    ).execute()

helper = Helper()

api_key = os.getenv("RIOT_API_KEY")
if not api_key:
    raise RuntimeError("RIOT_API_KEY is not set. Put it in your environment or .env file.")
watcher = LolWatcher(api_key)
riot_watcher = RiotWatcher(api_key)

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
                        lp_change = current_lp - previous_lp[key]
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

def parse_ready_duration(raw_value):
    match = re.fullmatch(r"(\d+)([hm])", raw_value.strip().lower())
    if not match:
        return None

    amount = int(match.group(1))
    if amount <= 0:
        return None

    if match.group(2) == "h":
        return timedelta(hours=amount)
    return timedelta(minutes=amount)

def build_ready_targets(duration_seconds):
    candidates = [
        duration_seconds * 0.5,
        duration_seconds * 0.25,
        duration_seconds * 0.125,
        duration_seconds * 0.0625,
        300,
    ]

    targets = []
    seen = set()
    for candidate in candidates:
        seconds = int(round(candidate))
        if seconds <= 0 or seconds >= duration_seconds or seconds in seen:
            continue
        seen.add(seconds)
        targets.append(seconds)

    targets.sort(reverse=True)
    return targets

def format_duration(value):
    total_seconds = value.total_seconds() if isinstance(value, timedelta) else float(value)
    total_seconds = abs(int(round(total_seconds)))

    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds or not parts:
        parts.append(f"{seconds}s")

    return " ".join(parts)

async def ready_loop(user_id):
    while True:
        state = ready_states.get(user_id)
        if not state:
            return

        now = datetime.now(timezone.utc)
        remaining = state["deadline"] - now
        remaining_seconds = remaining.total_seconds()

        try:
            await asyncio.sleep(1)
        except asyncio.CancelledError:
            return

        state = ready_states.get(user_id)
        if not state:
            return

        now = datetime.now(timezone.utc)
        remaining = state["deadline"] - now
        remaining_seconds = remaining.total_seconds()

        if remaining_seconds > 0:
            for target in state["pre_targets"]:
                if target in state["sent_pre"]:
                    continue
                if remaining_seconds <= target:
                    await state["channel"].send(
                        f"**{state['name']} is ready in {format_duration(target)}.**"
                    )
                    state["sent_pre"].add(target)
            continue

        late_seconds = abs(remaining_seconds)
        for target in state["late_targets"]:
            if target in state["sent_late"]:
                continue
            if late_seconds >= target:
                await state["channel"].send(
                    f"**{state['name']} is late by {format_duration(target)} and should be ready now!**"
                )
                state["sent_late"].add(target)

@bot.event
async def on_ready():
    global poll_channel, poll_task, poll_games_task, previous_lp, last_match_ids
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
                    previous_lp[f"{game_name}#{tag_line}"] = solo_queue['leaguePoints']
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

@bot.command()
async def champions(ctx):
    await ctx.send(helper.generate_role_champ())

@bot.command()
async def help(ctx):
    help_text = (
        "**League Bot Commands**\n"
        "`!ready 30m` or `!ready 3h` - tells the bot you will be ready in that long.\n"
        "`!ready` - clears your countdown and posts that you are ready now.\n"
        "`!champions` - gives a random role/champion assignment.\n\n"
        "**Auto Updates**\n"
        "The bot also watches tracked summoners and posts rank changes and new game updates automatically."
    )
    await ctx.send(help_text)

@bot.command()
async def ready(ctx, when: str = None):
    user_id = ctx.author.id

    if when is None:
        state = ready_states.pop(user_id, None)
        if state and not state["task"].done():
            state["task"].cancel()
        await ctx.send(f"**{ctx.author.display_name} is ready!**")
        return

    duration = parse_ready_duration(when)
    if duration is None:
        await ctx.send("Use `!ready 30m` or `!ready 3h`.")
        return

    state = ready_states.pop(user_id, None)
    if state and not state["task"].done():
        state["task"].cancel()

    ready_states[user_id] = {
        "name": ctx.author.display_name,
        "channel": ctx.channel,
        "deadline": datetime.now(timezone.utc) + duration,
        "pre_targets": build_ready_targets(duration.total_seconds()),
        "late_targets": list(reversed(build_ready_targets(duration.total_seconds()))),
        "sent_pre": set(),
        "sent_late": set(),
        "task": asyncio.create_task(ready_loop(user_id)),
    }

    await ctx.send(f"**{ctx.author.display_name} will be ready in {format_duration(duration)}.**")

@bot.command()
async def play(ctx):

    ip = get_external_ip()
    status = get_vm_status()

    if status == "RUNNING":
        await ctx.send(f"Palworld server is already running at `{ip}:{PALWORLD_PORT}`")
        return

    await ctx.send("Starting Palworld server...")
    await start_vm()
    await ctx.send(f"Palworld server started! Connect at `{ip}:{PALWORLD_PORT}`")


@bot.command()
async def stop(ctx):

    status = get_vm_status()

    if status != "RUNNING":
        await ctx.send("Palworld server is not running.")
        return

    await ctx.send("Stopping Palworld server...")
    await stop_vm()
    await ctx.send("Palworld server stopped.")

discord_token = os.getenv("DISCORD_BOT_TOKEN")
if not discord_token:
    raise RuntimeError("DISCORD_BOT_TOKEN is not set. Put it in your environment or .env file.")

bot.run(discord_token)
