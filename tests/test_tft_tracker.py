import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from tft_tracker import TftTracker, league_entries_by_puuid, rank_points


def ranked(tier="GOLD", division="IV", lp=50, **extra):
    return dict(
        queueType="RANKED_TFT", tier=tier, rank=division, leaguePoints=lp, **extra
    )


def game(placement=1, queue=1100):
    return {
        "info": {
            "participants": [{"puuid": "player-id", "placement": placement}],
            "queue_id": queue,
            "game_length": 1830.5,
        }
    }


class RankPointsTests(unittest.TestCase):
    def test_current_endpoint_with_older_riotwatcher(self):
        base_api = Mock()
        base_api.raw_request.return_value = [ranked()]
        watcher = SimpleNamespace(league=SimpleNamespace(_base_api=base_api))
        self.assertEqual(league_entries_by_puuid(watcher, "player/id"), [ranked()])
        base_api.raw_request.assert_called_once_with(
            "LeagueApi", "by_puuid", "na1",
            "https://na1.api.riotgames.com/tft/league/v1/by-puuid/player%2Fid", {},
        )

    def test_tft_promotions_and_elite_ladder(self):
        cases = [
            (ranked("GOLD", "IV", 90), ranked("GOLD", "III", 15), 25),
            (ranked("PLATINUM", "I", 95), ranked("DIAMOND", "IV", 20), 25),
            (ranked("DIAMOND", "I", 95), ranked("MASTER", "I", 20), 25),
            (ranked("MASTER", "I", 200), ranked("GRANDMASTER", "I", 225), 25),
            (ranked("GOLD", "III", 0), ranked("GOLD", "IV", 75), -25),
        ]
        for previous, current, expected in cases:
            with self.subTest(previous=previous, current=current):
                self.assertEqual(rank_points(current) - rank_points(previous), expected)


class TrackerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.watcher = Mock()
        self.accounts = Mock()
        self.accounts.account.by_riot_id.return_value = {"puuid": "player-id"}
        self.watcher.league.by_puuid.return_value = [ranked()]
        self.watcher.match.by_puuid.return_value = ["old"]
        self.watcher.match.by_id.return_value = game()
        self.channel = Mock(send=AsyncMock())
        self.tracker = TftTracker(
            self.watcher, self.accounts, [("Player", "NA1")], lambda: self.channel
        )

    async def poll(self):
        await self.tracker.poll_summoner("Player", "NA1", self.channel)

    async def test_baseline_is_silent_and_uses_tft_routing(self):
        await self.poll()
        self.channel.send.assert_not_awaited()
        self.watcher.league.by_puuid.assert_called_once_with("na1", "player-id")
        self.watcher.match.by_puuid.assert_called_once_with(
            "americas", "player-id", count=20
        )
        await self.poll()
        self.accounts.account.by_riot_id.assert_called_once()
        self.channel.send.assert_not_awaited()

    async def test_lp_change_and_placement_are_independent_and_deduplicated(self):
        await self.poll()
        self.watcher.league.by_puuid.return_value = [ranked(lp=75)]
        self.watcher.match.by_puuid.return_value = ["new", "old"]
        await self.poll()
        messages = [call.args[0] for call in self.channel.send.await_args_list]
        self.assertIn("LP gained: 25", messages[0])
        self.assertIn("Placement: 1st", messages[1])
        self.assertIn("Ranked TFT", messages[1])
        await self.poll()
        self.assertEqual(self.channel.send.await_count, 2)

    async def test_rank_change_with_same_displayed_lp(self):
        await self.poll()
        self.watcher.league.by_puuid.return_value = [ranked(division="III")]
        await self.poll()
        self.assertIn("Rank changed: GOLD IV -> GOLD III", self.channel.send.call_args.args[0])
        self.assertIn("LP gained: 100", self.channel.send.call_args.args[0])

    async def test_unranked_matches_and_first_rank(self):
        self.watcher.league.by_puuid.return_value = []
        self.watcher.match.by_puuid.return_value = []
        await self.poll()
        self.watcher.match.by_puuid.return_value = ["first"]
        self.watcher.match.by_id.return_value = game(8, 1090)
        await self.poll()
        self.assertIn("Placement: 8th", self.channel.send.call_args.args[0])
        self.assertIn("Normal TFT", self.channel.send.call_args.args[0])
        self.watcher.league.by_puuid.return_value = [ranked()]
        await self.poll()
        self.assertIn("TFT Rank Detected", self.channel.send.call_args.args[0])

    async def test_games_with_unchanged_lp_are_reported_in_order(self):
        await self.poll()
        self.watcher.match.by_puuid.return_value = ["newest", "middle", "old"]
        self.watcher.match.by_id.side_effect = [game(3), game(2)]
        await self.poll()
        self.assertEqual(
            [call.args for call in self.watcher.match.by_id.call_args_list],
            [("americas", "middle"), ("americas", "newest")],
        )
        messages = [call.args[0] for call in self.channel.send.await_args_list]
        self.assertIn("Placement: 3rd", messages[0])
        self.assertIn("Placement: 2nd", messages[1])

    async def test_failed_delivery_is_retried_without_repeating_delivered_games(self):
        await self.poll()
        self.watcher.match.by_puuid.return_value = ["newest", "middle", "old"]
        self.channel.send.side_effect = [None, RuntimeError("Discord unavailable")]
        with self.assertRaises(RuntimeError):
            await self.poll()
        self.assertEqual(self.tracker.last_match_ids["Player#NA1"], "middle")
        self.channel.send.side_effect = None
        self.watcher.match.by_id.reset_mock()
        await self.poll()
        self.watcher.match.by_id.assert_called_once_with("americas", "newest")

    async def test_delayed_rank_update_does_not_repeat_placement(self):
        await self.poll()
        self.watcher.match.by_puuid.return_value = ["new", "old"]
        await self.poll()
        self.watcher.league.by_puuid.return_value = [ranked(lp=20)]
        await self.poll()
        messages = [call.args[0] for call in self.channel.send.await_args_list]
        self.assertEqual(len(messages), 2)
        self.assertIn("Placement", messages[0])
        self.assertIn("LP lost: 30", messages[1])

    async def test_rank_reset_does_not_create_false_lp_loss(self):
        await self.poll()
        self.watcher.league.by_puuid.return_value = []
        await self.poll()
        self.channel.send.assert_not_awaited()
        self.watcher.league.by_puuid.return_value = [ranked(lp=10)]
        await self.poll()
        self.assertIn("TFT Rank Detected", self.channel.send.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
