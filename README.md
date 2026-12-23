# League / TFT Discord bot

Install the dependencies with `python -m pip install discord.py riotwatcher`.
Copy `.env.example` to `.env` and set `DISCORD_BOT_TOKEN` and `RIOT_API_KEY`.
TFT defaults to that same key. Set `TFT_API_KEY` only to use a separate key.
Run `python testBot.py`.

TFT uses the same eight Riot IDs in `SUMMONERS_TO_POLL` and posts to the
same `#general` channel as League. It checks each player roughly every 80
seconds, plus API request time. The first successful check establishes a
baseline without announcing old matches. Subsequent checks announce completed
TFT match placements in all queues and LP/rank changes for standard Ranked TFT.
Up to 20 recent games are checked per player to catch games between polls.
LP changes are totals since the previous check, not per-match LP estimates.
Tracking state is held in memory and resets when the bot restarts.

TFT has separate state and uses `na1` for rank and `americas` for match history.
The existing development key was verified to access TFT rank and match APIs.
Riot's [FAQ](https://developer.riotgames.com/docs/faqs) requires a separate
application/key for each game's approved access when registering permanent
products. Configure `TFT_API_KEY` for a separate TFT key when needed.
Development keys expire every 24 hours. See the
[TFT documentation](https://developer.riotgames.com/docs/tft) for API details.

Run the offline TFT tests with `python -m unittest discover -s tests`.
