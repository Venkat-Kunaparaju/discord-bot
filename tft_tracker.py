"""TFT rank and completed-match notifications, independent of League state."""

import asyncio
from urllib.parse import quote


TFT_TIERS = ("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "DIAMOND")
DIVISIONS = {"IV": 0, "III": 100, "II": 200, "I": 300}
QUEUE_NAMES = {
    1090: "Normal TFT",
    1100: "Ranked TFT",
    1130: "Hyper Roll",
    1150: "Double Up",
    1160: "Double Up",
}


def rank_points(entry):
    # TFT has no Emerald tier. Master+ share one continuous LP ladder.
    tier = entry["tier"]
    if tier in ("MASTER", "GRANDMASTER", "CHALLENGER"):
        return len(TFT_TIERS) * 400 + entry["leaguePoints"]
    return (
        TFT_TIERS.index(tier) * 400
        + DIVISIONS[entry["rank"]]
        + entry["leaguePoints"]
    )


def format_rank(entry):
    return f"{entry['tier']} {entry['rank']} ({entry['leaguePoints']} LP)"


def format_placement(placement):
    suffix = {1: "st", 2: "nd", 3: "rd"}.get(placement, "th")
    return f"{placement}{suffix}"


def league_entries_by_puuid(watcher, puuid):
    if hasattr(watcher.league, "by_puuid"):
        return watcher.league.by_puuid("na1", puuid)
    # RiotWatcher 3.3.1 still exposes only the retired by-summoner endpoint.
    # Use its request pipeline to retain authentication and rate limiting.
    return watcher.league._base_api.raw_request(
        "LeagueApi",
        "by_puuid",
        "na1",
        f"https://na1.api.riotgames.com/tft/league/v1/by-puuid/{quote(puuid, safe='')}",
        {},
    )


class TftTracker:
    def __init__(self, watcher, account_watcher, summoners, get_channel):
        self.watcher = watcher
        self.account_watcher = account_watcher
        self.summoners = summoners
        self.get_channel = get_channel
        self.puuids = {}
        self.previous_ranks = {}
        self.last_match_ids = {}

    def get_snapshot(self, key, game_name, tag_line):
        if key not in self.puuids:
            account = self.account_watcher.account.by_riot_id(
                "americas", game_name, tag_line
            )
            self.puuids[key] = account["puuid"]
        puuid = self.puuids[key]
        entries = league_entries_by_puuid(self.watcher, puuid)
        rank = next(
            (entry for entry in entries if entry["queueType"] == "RANKED_TFT"),
            None,
        )
        # Match history uses regional routing; rank uses platform routing.
        matches = self.watcher.match.by_puuid("americas", puuid, count=20)
        return puuid, rank, matches

    async def poll_summoner(self, game_name, tag_line, channel):
        key = f"{game_name}#{tag_line}"
        puuid, rank, matches = await asyncio.to_thread(
            self.get_snapshot, key, game_name, tag_line
        )

        if key not in self.previous_ranks:
            # Establish a baseline without announcing historical games/ranks.
            self.previous_ranks[key] = rank
            self.last_match_ids[key] = matches[0] if matches else None
            return

        previous = self.previous_ranks[key]
        if rank != previous:
            message = None
            if rank and previous:
                changed = any(
                    rank[field] != previous[field]
                    for field in ("tier", "rank", "leaguePoints")
                )
                if changed:
                    delta = rank_points(rank) - rank_points(previous)
                    movement = "gained" if delta >= 0 else "lost"
                    message = (
                        f"**TFT LP Change Detected for {key}:**\n"
                        f"LP {movement}: {abs(delta)} (since last update)\n"
                        f"{format_rank(rank)}"
                    )
                    if (rank["tier"], rank["rank"]) != (
                        previous["tier"], previous["rank"]
                    ):
                        message += (
                            f"\nRank changed: {previous['tier']} {previous['rank']}"
                            f" -> {rank['tier']} {rank['rank']}"
                        )
            elif rank:
                message = (
                    f"**TFT Rank Detected for {key}:**\n{format_rank(rank)}"
                )
            if message:
                await channel.send(message)
            self.previous_ranks[key] = rank

        last_match = self.last_match_ids[key]
        new_matches = []
        for match_id in matches:
            if match_id == last_match:
                break
            new_matches.append(match_id)

        # Announce in game order, advancing only after successful delivery.
        for match_id in reversed(new_matches):
            match = await asyncio.to_thread(
                self.watcher.match.by_id, "americas", match_id
            )
            info = match["info"]
            participant = next(
                player for player in info["participants"] if player["puuid"] == puuid
            )
            placement = format_placement(participant["placement"])
            queue = QUEUE_NAMES.get(info["queue_id"], f"Queue {info['queue_id']}")
            duration = int(info["game_length"] // 60)
            await channel.send(
                f"**New TFT Game Detected for {key}:**\n"
                f"Placement: {placement} | Duration: {duration}min | Queue: {queue}"
            )
            self.last_match_ids[key] = match_id

    async def run(self):
        while True:
            for game_name, tag_line in self.summoners:
                channel = self.get_channel()
                if channel is not None:
                    try:
                        await self.poll_summoner(game_name, tag_line, channel)
                    except Exception as error:
                        print(f"Error polling TFT for {game_name}#{tag_line}: {error}")
                await asyncio.sleep(10)
