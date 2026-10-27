"""MCP の in-memory クライアントで、試合を最後まで進める試験。

- 練習試合(単発)・練習試合(2試合1組)・2人の対戦(単発と組)の完走
- 待ちの起床の取りこぼしがないこと(相手の提出と待ちが重なる場合)
- 相手が先に出していても混乱しないこと
"""
import json
import os
import time
import unittest

from _helpers import Arena, Client, asyncio, build_mcp, call, fast_config, first_legal_place, play_until_done


def read_records(cfg):
    out = []
    for name in sorted(os.listdir(cfg.records_dir)):
        with open(os.path.join(cfg.records_dir, name), encoding="utf-8") as f:
            out += [json.loads(line) for line in f if line.strip()]
    return out


class GamesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.cfg = fast_config()
        self.arena = Arena(self.cfg)
        self.mcp = build_mcp(self.arena)

    async def asyncTearDown(self):
        await self.arena.aclose()

    async def test_tools_have_titles_and_annotations(self):
        async with Client(self.mcp) as c:
            tools = (await c.list_tools()).tools
        names = {t.name for t in tools}
        self.assertEqual(names, {"get_rules", "create_practice_match", "create_match", "join_match", "get_state",
                                 "preview", "submit_move", "wait_for_update", "next_game", "resign"})
        for t in tools:
            self.assertTrue(t.title, t.name)
            self.assertIsNotNone(t.annotations, t.name)
            self.assertIsNotNone(t.annotations.read_only_hint, t.name)
            self.assertTrue(t.description and t.description.isascii(), t.name)
        ro = {t.name for t in tools if t.annotations.read_only_hint}
        self.assertEqual(ro, {"get_rules", "get_state", "preview", "wait_for_update"})
        destructive = {t.name for t in tools if t.annotations.destructive_hint}
        self.assertEqual(destructive, {"resign"})

    async def test_rules_tool_and_short_instructions(self):
        from prism_garden_server.tools import FLOW, INSTRUCTIONS
        async with Client(self.mcp) as c:
            r = await call(c, "get_rules")
        self.assertIn("max_rounds", r["rules"])
        self.assertNotIn("15 rounds", r["rules"])  # 試合ごとにラウンド数が違う
        self.assertIn("wait_for_update", r["flow"])
        self.assertTrue(any("counts once" in n for n in r["notes"]))
        # 実機の Claude Code は約 2 KB で instructions を切ったので、十分に短く保つ
        self.assertLess(len(INSTRUCTIONS + FLOW), 1500)
        self.assertTrue((INSTRUCTIONS + FLOW).isascii())

    async def test_rules_follow_the_match_settings(self):
        async with Client(self.mcp) as c:
            r = await call(c, "create_practice_match", rounds=4)
            self.assertIn("4 rounds", r["rules"])
            self.assertIn("3 rounds in a row", r["rules"])
            g = await call(c, "get_rules", match_id=r["match_id"], player_token=r["player_token"])
            self.assertIn("4 rounds", g["rules"])
            generic = await call(c, "get_rules")
            self.assertIn("3 rounds in a row", generic["rules"])
            st = r["state"]
            self.assertEqual(st["timeouts_in_a_row"], {"you": 0, "opponent": 0})
            self.assertEqual(st["forfeit_after_timeouts_in_a_row"], 3)

    async def test_round_meta_has_seconds(self):
        async with Client(self.mcp) as c:
            r = await call(c, "create_practice_match", rounds=2)
            await play_until_done(c, r["match_id"], r["player_token"], r["state"])
        s = self.arena.series[r["match_id"]]
        rec = self.arena.series_record(s)
        for h in rec["games"][0]["rounds"]:
            self.assertIn("seconds", h["meta"])
            self.assertIn("red", h["meta"]["submitted_after"])
            self.assertIn("blue", h["meta"]["submitted_after"])
        from prism_garden import verify_record
        self.assertEqual(verify_record(rec["games"][0]), [])

    async def test_practice_single_game_completes(self):
        async with Client(self.mcp) as c:
            r = await call(c, "create_practice_match", bot="look", rounds=5, player_name="tester")
            self.assertEqual(r["state"]["you"], "red")
            self.assertEqual(r["state"]["next_action"], "submit_move")
            self.assertIn("/watch/" + r["state"]["spectate_id"], r["state"]["watch_url"])
            st = await play_until_done(c, r["match_id"], r["player_token"], r["state"], choose=first_legal_place)
        self.assertEqual(st["phase"], "finished")
        res = st["match_result"]
        self.assertEqual(res["games"][0]["result"]["rounds_played"], 5)
        self.assertNotIn("winner", res)  # 表示名はプレイヤーの応答に入れない
        winner = self.arena.series[r["match_id"]].result["winner"]
        self.assertIn(winner, ("tester", "bot:look", "draw"))
        self.assertEqual(st["you_are_player"], 0)
        self.assertEqual(st["your_result"], {"tester": "win", "bot:look": "loss", "draw": "draw"}[winner])
        self.assertNotIn("tester", json.dumps(st))
        recs = read_records(self.cfg)
        self.assertEqual(len(recs), 1)
        self.assertEqual(len(recs[0]["games"][0]["rounds"]), 5)
        self.assertNotIn(r["player_token"], json.dumps(recs))
        self.assertNotIn(r["match_id"], json.dumps(recs))

    async def test_practice_pair_completes_with_colour_swap(self):
        async with Client(self.mcp) as c:
            r = await call(c, "create_practice_match", bot="diff", pair=True, rounds=3)
            seen = []
            colours = []

            def choose(st):
                colours.append((st["game_number"], st["you"]))
                return {"action": "pass"}
            st = await play_until_done(c, r["match_id"], r["player_token"], r["state"], choose=choose, log=seen)
        self.assertIn("next_game", seen)
        self.assertEqual({col for g, col in colours if g == 1}, {"red"})
        self.assertEqual({col for g, col in colours if g == 2}, {"blue"})
        res = st["match_result"]
        self.assertEqual(len(res["games"]), 2)
        self.assertIn(res["decided_by"], ("margin", "games_won", "draw"))
        self.assertEqual(res["games"][1]["you_were"], "blue")
        rec = read_records(self.cfg)[0]
        self.assertEqual(len(rec["games"]), 2)
        self.assertEqual(rec["games"][0]["seed"], rec["games"][1]["seed"])

    async def test_pvp_single_and_pair_complete(self):
        for pair in (False, True):
            async with Client(self.mcp) as a, Client(self.mcp) as b:
                ra = await call(a, "create_match", pair=pair, rounds=3, player_name="alice")
                self.assertEqual(ra["state"]["phase"], "waiting_for_opponent")
                rb = await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"],
                                player_name="bob")
                self.assertEqual(rb["state"]["you"], "blue")
                sa = await call(a, "get_state", match_id=ra["match_id"], player_token=ra["player_token"])
                fa, fb = await asyncio.gather(
                    play_until_done(a, ra["match_id"], ra["player_token"], sa, choose=first_legal_place),
                    play_until_done(b, rb["match_id"], rb["player_token"], rb["state"]))
            for k in ("winner_player", "decided_by"):
                self.assertEqual(fa["match_result"][k], fb["match_result"][k])
            self.assertEqual(fa["you_are_player"], 0)
            self.assertEqual(fb["you_are_player"], 1)
            self.assertNotIn("alice", json.dumps(fb))   # 相手の表示名は相手に届かない
            self.assertNotIn("bob", json.dumps(fa))
            self.assertEqual(len(fa["match_result"]["games"]), 2 if pair else 1)
            for g in fa["match_result"]["games"]:
                self.assertEqual(g["result"]["rounds_played"], 3)
        self.assertEqual(len(read_records(self.cfg)), 2)

    async def test_wait_wakes_promptly_when_submissions_overlap(self):
        """待ちと相手の提出が重なっても、起床を取りこぼさない(遅れは 0.5 秒未満)。"""
        delays = [0.0, 0.0, 0.001, 0.005, 0.02, 0.05, 0.1, 0.3]
        async with Client(self.mcp) as a, Client(self.mcp) as b:
            ra = await call(a, "create_match", rounds=len(delays))
            rb = await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
            for i, d in enumerate(delays, start=1):
                ok = await call(a, "submit_move", match_id=ra["match_id"], player_token=ra["player_token"],
                                round=i, action="pass")
                self.assertTrue(ok["ok"])

                async def opponent():
                    await asyncio.sleep(d)
                    t = time.monotonic()
                    r = await call(b, "submit_move", match_id=rb["match_id"], player_token=rb["player_token"],
                                   round=i, action="pass")
                    self.assertTrue(r["ok"])
                    return t

                async def waiter():
                    r = await call(a, "wait_for_update", match_id=ra["match_id"], player_token=ra["player_token"],
                                   known_round=i - 1, timeout_seconds=10)
                    return r, time.monotonic()

                (w, t_wake), t_sub = await asyncio.gather(waiter(), opponent())
                self.assertIn(w["status"], ("new_result", "your_move", "match_over"))
                self.assertEqual(w["last_resolved_round"], i)
                self.assertLess(t_wake - t_sub, 0.5, "delay %.3f" % d)

    async def test_opponent_moved_first_is_not_confusing(self):
        """練習用ボットが先に出している場合: 提出でそのラウンドが決着し、次の手を求められる。古い known_round の待ちはすぐ返る。"""
        async with Client(self.mcp) as c:
            r = await call(c, "create_practice_match", bot="greedy", rounds=3)
            mid, tok = r["match_id"], r["player_token"]
            s = self.arena.series[mid]
            for _ in range(100):  # ボットが出すまで待つ
                if s.game.has_submitted("blue"):
                    break
                await asyncio.sleep(0.02)
            self.assertTrue(s.game.has_submitted("blue"))
            st = await call(c, "get_state", match_id=mid, player_token=tok)
            self.assertEqual(st["next_action"], "submit_move")  # 相手の手は見えない・自分の番のまま
            sub = await call(c, "submit_move", match_id=mid, player_token=tok, round=1, action="pass")
            self.assertTrue(sub["ok"])
            self.assertTrue(sub["round_resolved_now"])
            self.assertIn("opponent_move", sub["round_result"])
            self.assertEqual(sub["last_resolved_round"], 1)
            self.assertEqual(sub["next_action"], "submit_move")
            self.assertEqual(sub["current_round"], 2)
            # 決着したときは、次の手のための盤もそのまま返る
            self.assertEqual(sub["state"]["current_round"], 2)
            self.assertIn("board", sub["state"])
            self.assertIn("legal_moves", sub["state"])
            self.assertNotIn("round", sub["state"])  # current_round と重ならない
            t0 = time.monotonic()
            w = await call(c, "wait_for_update", match_id=mid, player_token=tok, known_round=0)
            self.assertLess(time.monotonic() - t0, 1.0)
            self.assertEqual(w["status"], "new_result")
            self.assertEqual(w["last_resolved_round"], 1)
            self.assertEqual(w["next_action"], "submit_move")

    async def test_wait_returns_still_waiting_and_is_read_only(self):
        async with Client(self.mcp) as a, Client(self.mcp) as b:
            ra = await call(a, "create_match", rounds=2)
            await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
            await call(a, "submit_move", match_id=ra["match_id"], player_token=ra["player_token"], round=1,
                       action="pass")
            v0 = self.arena.series[ra["match_id"]].version
            w = await call(a, "wait_for_update", match_id=ra["match_id"], player_token=ra["player_token"],
                           known_round=0, timeout_seconds=1)
            self.assertEqual(w["status"], "still_waiting")
            self.assertEqual(w["next_action"], "wait")
            self.assertEqual(w["last_resolved_round"], 0)
            self.assertGreaterEqual(w["waited_seconds"], 0.9)
            self.assertEqual(self.arena.series[ra["match_id"]].version, v0)  # 何も変えていない


if __name__ == "__main__":
    unittest.main()
