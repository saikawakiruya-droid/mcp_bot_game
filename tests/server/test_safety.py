"""安全と進行の境界の試験(in-memory のクライアントと、時計を差し替えた核)。

- 席の乗っ取りができないこと(招待コード・token・観戦 ID・match_id の取り違え)
- 同じ側が続けて手を出す場面(期限切れ・不戦敗)、冪等な出し直し
- 上限・レート・TTL
- token と招待コードがログ・記録・観戦に出ないこと
- 観戦の状態に、まだ決着していない手と一言が出ないこと
- 入力の制約(型・長さ・ASCII)
"""
import json
import unittest

from _helpers import (Arena, Client, LogCapture, ToolFailed, asyncio, build_mcp, call, data, fast_config,
                      first_legal_place, play_until_done)

from prism_garden_server.arena import ArenaError


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class SeatTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.arena = Arena(fast_config())
        self.mcp = build_mcp(self.arena)

    async def asyncTearDown(self):
        await self.arena.aclose()

    async def test_seats_cannot_be_hijacked(self):
        async with Client(self.mcp) as a, Client(self.mcp) as b, Client(self.mcp) as x:
            ra = await call(a, "create_match", rounds=2)
            mid = ra["match_id"]
            sid = ra["state"]["spectate_id"]
            self.assertNotEqual(sid, mid)
            self.assertNotEqual(ra["invite_code"], mid)
            # 間違った招待コード・観戦 ID では参加できない
            for bad in ("x" * 22, sid + "AAAAAAAAAA"):
                with self.assertRaises(ToolFailed):
                    await call(x, "join_match", match_id=mid, invite_code=bad)
            with self.assertRaises(ToolFailed):
                await call(x, "join_match", match_id=sid, invite_code=ra["invite_code"])
            # 自分の token を持ったまま、もう一方の席は取れない
            with self.assertRaisesRegex(ToolFailed, "already_seated"):
                await call(a, "join_match", match_id=mid, invite_code=ra["invite_code"],
                           player_token=ra["player_token"])
            rb = await call(b, "join_match", match_id=mid, invite_code=ra["invite_code"])
            self.assertNotEqual(rb["player_token"], ra["player_token"])
            # 招待コードは1回きり
            with self.assertRaisesRegex(ToolFailed, "cannot_join"):
                await call(x, "join_match", match_id=mid, invite_code=ra["invite_code"])
            # 他人の token・観戦 ID では操作できない
            for args in ({"match_id": mid, "player_token": "A" * 32},
                         {"match_id": sid, "player_token": ra["player_token"]}):
                with self.assertRaisesRegex(ToolFailed, "unknown_match_or_token"):
                    await call(x, "get_state", **args)
                with self.assertRaisesRegex(ToolFailed, "unknown_match_or_token"):
                    await call(x, "submit_move", round=1, action="pass", **args)
            # 各 token は自分の席だけを動かす
            sa = await call(a, "get_state", match_id=mid, player_token=ra["player_token"])
            sb = await call(b, "get_state", match_id=mid, player_token=rb["player_token"])
            self.assertEqual((sa["you"], sb["you"]), ("red", "blue"))
            # 観戦の API は match_id では引けない
            self.assertIsNone(self.arena.get_series(mid))
            self.assertIsNotNone(self.arena.get_series(sid))

    async def test_practice_token_cannot_move_the_bot(self):
        async with Client(self.mcp) as c:
            r = await call(c, "create_practice_match", rounds=2)
            s = self.arena.series[r["match_id"]]
            self.assertIsNone(s.players[1].token_hash)
            with self.assertRaises(ToolFailed):
                await call(c, "join_match", match_id=r["match_id"], invite_code="Z" * 22)

    async def test_same_ip_join_can_be_denied(self):
        arena = Arena(fast_config(deny_same_ip_join=True))
        ra = arena.create_pvp("1.2.3.4")
        with self.assertRaisesRegex(ArenaError, "already_seated"):
            arena.join("1.2.3.4", ra["match_id"], ra["invite_code"])
        arena.join("5.6.7.8", ra["match_id"], ra["invite_code"])


class DeadlineAndIdempotencyTest(unittest.IsolatedAsyncioTestCase):
    async def test_same_side_moves_in_a_row_until_forfeit(self):
        """相手が出さない間、同じ側が続けて手を出す。期限切れで pass(timeout)になり、3回続くと不戦敗。"""
        arena = Arena(fast_config(move_deadline=0.6, bot_delay_max=0.05))
        mcp = build_mcp(arena)
        try:
            async with Client(mcp) as a, Client(mcp) as b:
                ra = await call(a, "create_match", rounds=10)
                rb = await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
                mid, ta = ra["match_id"], ra["player_token"]
                known = 0
                for i in range(1, 4):
                    st = await call(a, "get_state", match_id=mid, player_token=ta)
                    self.assertEqual(st["current_round"], i)
                    sub = await call(a, "submit_move", match_id=mid, player_token=ta, round=i,
                                     **first_legal_place(st))
                    self.assertTrue(sub["ok"])
                    self.assertFalse(sub["round_resolved_now"])
                    w = await call(a, "wait_for_update", match_id=mid, player_token=ta, known_round=known,
                                   timeout_seconds=5)
                    self.assertIn(w["status"], ("new_result", "match_over"))
                    self.assertEqual(w["last_resolved_round"], i)
                    self.assertEqual(w["last_round"]["opponent_move_status"], "timeout")
                    known = i
                self.assertEqual(w["status"], "match_over")
                res = w["match_result"]
                self.assertEqual(res["decided_by"], "forfeit")
                self.assertEqual(res["reason"], "timeout")
                self.assertEqual(res["winner_player"], 0)
                # 負けた側にも結果が見える。手はもう出せない
                sb = await call(b, "get_state", match_id=mid, player_token=rb["player_token"])
                self.assertEqual(sb["next_action"], "done")
                late = await call(b, "submit_move", match_id=mid, player_token=rb["player_token"], round=4,
                                  action="pass")
                self.assertFalse(late["ok"])
        finally:
            await arena.aclose()

    async def test_idempotent_resubmission(self):
        arena = Arena(fast_config())
        mcp = build_mcp(arena)
        try:
            async with Client(mcp) as a, Client(mcp) as b:
                ra = await call(a, "create_match", rounds=3)
                rb = await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
                mid, ta, tb = ra["match_id"], ra["player_token"], rb["player_token"]
                st = await call(a, "get_state", match_id=mid, player_token=ta)
                mv = first_legal_place(st)
                s1 = await call(a, "submit_move", match_id=mid, player_token=ta, round=1, move_key="k1", **mv)
                self.assertTrue(s1["ok"])
                again = await call(a, "submit_move", match_id=mid, player_token=ta, round=1, move_key="k1", **mv)
                self.assertTrue(again["ok"])
                self.assertTrue(again["duplicate"])
                same_no_key = await call(a, "submit_move", match_id=mid, player_token=ta, round=1, **mv)
                self.assertTrue(same_no_key.get("duplicate"))
                other = await call(a, "submit_move", match_id=mid, player_token=ta, round=1, action="pass")
                self.assertFalse(other["ok"])
                self.assertEqual(other["error"]["code"], "already_submitted")
                # 決着した後に同じ鍵で出し直しても、次のラウンドには使われない
                await call(b, "submit_move", match_id=mid, player_token=tb, round=1, action="pass")
                late = await call(a, "submit_move", match_id=mid, player_token=ta, round=1, move_key="k1", **mv)
                self.assertTrue(late["duplicate"])
                self.assertEqual(late["current_round"], 2)
                self.assertFalse(arena.series[mid].game.has_submitted("red"))
                stale = await call(a, "submit_move", match_id=mid, player_token=ta, round=1, action="pass")
                self.assertEqual(stale["error"]["code"], "round_mismatch")
                future = await call(a, "submit_move", match_id=mid, player_token=ta, round=3, action="pass")
                self.assertEqual(future["error"]["code"], "round_mismatch")
                # 不正な手は断られ、出し直せる
                bad = await call(a, "submit_move", match_id=mid, player_token=ta, round=2, action="place",
                                 cell="A2", mirror="slash")
                self.assertFalse(bad["ok"])
                self.assertEqual(bad["error"]["code"], "protected_cell")
                good = await call(a, "submit_move", match_id=mid, player_token=ta, round=2, action="pass")
                self.assertTrue(good["ok"])
        finally:
            await arena.aclose()

    async def test_pair_next_game_starts_after_deadline(self):
        arena = Arena(fast_config(move_deadline=0.5))
        try:
            r = arena.create_practice("local", bot="random", pair=True, rounds=1)
            s, p = arena.auth(r["match_id"], r["player_token"])
            arena.submit(s, p, 1, {"action": "pass"})
            for _ in range(100):
                if s.phase == "between_games":
                    break
                arena.tick()
                await asyncio.sleep(0.02)
            self.assertEqual(s.phase, "between_games")
            self.assertEqual(arena.state(s, p)["next_action"], "next_game")
            await asyncio.sleep(0.6)
            arena.tick()
            self.assertEqual(s.phase, "playing")
            self.assertEqual(s.game_no, 2)
            self.assertEqual(arena.state(s, p)["you"], "blue")
        finally:
            await arena.aclose()

    async def test_resign(self):
        arena = Arena(fast_config())
        mcp = build_mcp(arena)
        try:
            async with Client(mcp) as c:
                r = await call(c, "create_practice_match", pair=True, rounds=3)
                out = await call(c, "resign", match_id=r["match_id"], player_token=r["player_token"])
                self.assertTrue(out["ok"])
                self.assertEqual(arena.series[r["match_id"]].result["winner"], "bot:look")
                self.assertEqual(out["your_result"], "loss")
                self.assertEqual(out["next_action"], "done")
                again = await call(c, "resign", match_id=r["match_id"], player_token=r["player_token"])
                self.assertFalse(again["ok"])
        finally:
            await arena.aclose()


class LimitsTest(unittest.TestCase):
    def test_create_rate_limit_per_ip(self):
        clock = FakeClock()
        arena = Arena(fast_config(create_rate_limit=2, create_rate_window=60, max_matches_per_ip=10), clock=clock)
        arena.create_pvp("1.1.1.1")
        arena.create_practice("1.1.1.1")
        with self.assertRaisesRegex(ArenaError, "rate_limited"):
            arena.create_pvp("1.1.1.1")
        arena.create_pvp("2.2.2.2")  # 別の IP は数えない
        clock.t += 61
        arena.create_pvp("1.1.1.1")

    def test_concurrent_limits(self):
        clock = FakeClock()
        arena = Arena(fast_config(max_matches_per_ip=2, max_matches=3), clock=clock)
        a = arena.create_practice("1.1.1.1")
        arena.create_practice("1.1.1.1")
        with self.assertRaisesRegex(ArenaError, "too_many_matches"):
            arena.create_practice("1.1.1.1")
        arena.create_practice("2.2.2.2")
        with self.assertRaisesRegex(ArenaError, "server_full"):
            arena.create_practice("3.3.3.3")
        # 終われば空く
        s, p = arena.auth(a["match_id"], a["player_token"])
        arena.resign(s, p)
        arena.create_practice("3.3.3.3")

    def test_join_counts_toward_joiner_limit(self):
        arena = Arena(fast_config(max_matches_per_ip=1))
        arena.create_practice("9.9.9.9")
        r = arena.create_pvp("1.1.1.1")
        with self.assertRaisesRegex(ArenaError, "too_many_matches"):
            arena.join("9.9.9.9", r["match_id"], r["invite_code"])

    def test_unjoined_ttl_and_idle_ttl_from_last_move(self):
        clock = FakeClock()
        arena = Arena(fast_config(unjoined_ttl=300, idle_ttl=900, move_deadline=10_000,
                                  bot_delay_max=1, finished_retention=60), clock=clock)
        lonely = arena.create_pvp("1.1.1.1")
        game = arena.create_pvp("1.1.1.1")
        arena.join("2.2.2.2", game["match_id"], game["invite_code"])
        clock.t += 299
        arena.tick()
        self.assertEqual(arena.series[lonely["match_id"]].phase, "waiting_for_opponent")
        clock.t += 2
        arena.tick()
        self.assertEqual(arena.series[lonely["match_id"]].phase, "expired")
        # 進行中の試合は、最後の着手から数える(作成からではない)
        s, p = arena.auth(game["match_id"], game["player_token"])
        clock.t += 500
        arena.submit(s, p, 1, {"action": "pass"})
        clock.t += 800  # 作成から 1300 秒、最後の着手から 800 秒
        arena.tick()
        self.assertEqual(s.phase, "playing")
        clock.t += 101
        arena.tick()
        self.assertEqual(s.phase, "expired")
        self.assertEqual(s.end_reason, "expired_idle")
        # 終わった試合は保持の時間の後に消える
        clock.t += 61
        arena.tick()
        self.assertNotIn(game["match_id"], arena.series)
        self.assertIsNone(arena.get_series(s.spectate_id))

    def test_deadline_resolves_only_the_current_round(self):
        """期限切れの解決は今のラウンドだけ。解決のあと、次のラウンドの期限は数え直す。"""
        clock = FakeClock()
        arena = Arena(fast_config(move_deadline=90, bot_delay_max=1), clock=clock)
        r = arena.create_pvp("1.1.1.1")
        j = arena.join("2.2.2.2", r["match_id"], r["invite_code"])
        s, pa = arena.auth(r["match_id"], r["player_token"])
        _, pb = arena.auth(r["match_id"], j["player_token"])
        clock.t += 89
        arena.submit(s, pa, 1, {"action": "pass"})
        arena.submit(s, pb, 1, {"action": "pass"})  # 期限の直前に決着
        self.assertEqual(len(s.game.history), 1)
        clock.t += 2   # 1ラウンド目の期限を過ぎたが、2ラウンド目は始まったばかり
        arena.tick()
        self.assertEqual(len(s.game.history), 1)
        clock.t += 88.5
        arena.tick()
        self.assertEqual(len(s.game.history), 2)
        self.assertEqual(s.game.history[-1]["status"], {"red": "timeout", "blue": "timeout"})

    def test_stale_deadline_does_not_resolve_another_round(self):
        """遅れて届いた期限切れの解決(前のラウンドを狙ったもの)は、今のラウンドに効かない(エンジンの expected_round)。"""
        clock = FakeClock()
        arena = Arena(fast_config(move_deadline=90, bot_delay_max=1), clock=clock)
        r = arena.create_pvp("1.1.1.1")
        j = arena.join("2.2.2.2", r["match_id"], r["invite_code"])
        s, pa = arena.auth(r["match_id"], r["player_token"])
        _, pb = arena.auth(r["match_id"], j["player_token"])
        arena.submit(s, pa, 1, {"action": "pass"})
        arena.submit(s, pb, 1, {"action": "pass"})
        self.assertEqual(s.deadline_round, 2)
        # 1ラウンド目に仕掛けた期限が、2ラウンド目の途中に遅れて届いた場面を作る
        s.deadline_round = 1
        s.round_opened_at = clock.t - 100
        arena.tick()
        self.assertEqual(len(s.game.history), 1)       # 2ラウンド目は解決されない
        self.assertEqual(s.deadline_round, 2)           # 今のラウンドの期限を数え直した
        self.assertEqual(s.round_opened_at, clock.t)
        self.assertIsNone(s.game.resolve_round(expected_round=1))
        clock.t += 91
        arena.tick()
        self.assertEqual(len(s.game.history), 2)

    def _run_rounds(self, arena, clock, s, mover, n):
        """mover の席だけが手を出し、もう一方は期限切れにするラウンドを n 回。"""
        for _ in range(n):
            if s.phase != "playing":
                return
            arena.submit(s, mover, s.game.round, {"action": "pass"})
            clock.t += 91
            arena.tick()

    def test_pair_forfeit_counts(self):
        """組の中の不戦敗: 1試合目が期限切れの不戦敗でも2試合目を行い、不戦敗の数で組の勝敗を決める。"""
        clock = FakeClock()
        arena = Arena(fast_config(move_deadline=90, bot_delay_max=1), clock=clock)
        r = arena.create_pvp("1.1.1.1", pair=True, rounds=4)
        j = arena.join("2.2.2.2", r["match_id"], r["invite_code"])
        s, pa = arena.auth(r["match_id"], r["player_token"])
        _, pb = arena.auth(r["match_id"], j["player_token"])
        self._run_rounds(arena, clock, s, pb, 3)      # 1試合目: A(赤)が3回続けて出さない
        self.assertEqual(s.games[0].result()["forfeit"]["loser"], "red")
        self.assertEqual(s.phase, "between_games")    # 組は続く
        arena.next_game(s, pa)
        arena.next_game(s, pb)
        self.assertEqual(s.game_no, 2)
        self._run_rounds(arena, clock, s, pa, 3)      # 2試合目: B(赤)が3回続けて出さない
        self.assertEqual(s.phase, "finished")
        self.assertEqual(s.result["decided_by"], "forfeit")
        self.assertIsNone(s.result["winner_player"])  # 1対1で組の引き分け
        self.assertEqual(s.result["winner"], "draw")
        self.assertEqual(arena.state(s, pa)["your_result"], "draw")

    def test_pair_forfeit_in_game_one_only_loses_the_pair(self):
        clock = FakeClock()
        arena = Arena(fast_config(move_deadline=90, bot_delay_max=1), clock=clock)
        r = arena.create_practice("1.1.1.1", bot="random", pair=True, rounds=3)
        s, p = arena.auth(r["match_id"], r["player_token"])
        for _ in range(3):   # 人は出さず、ボットだけが出す
            clock.t += 2
            arena.tick()
            clock.t += 90
            arena.tick()
        self.assertEqual(s.phase, "between_games")
        self.assertEqual(arena.state(s, p)["timeouts_in_a_row"]["you"], 3)
        arena.next_game(s, p)
        while s.phase == "playing":
            clock.t += 2
            arena.tick()
            if s.phase == "playing" and not s.game.has_submitted(s.color_of(p)):
                arena.submit(s, p, s.game.round, {"action": "pass"})
            arena.tick()
        self.assertEqual(s.result["decided_by"], "forfeit")
        self.assertEqual(s.result["winner"], "bot:random")
        self.assertEqual(arena.state(s, p)["your_result"], "loss")
        rec = arena.series_record(s)
        self.assertEqual(rec["games"][0]["forfeit"]["round"], 3)

    def test_resign_in_pair_ends_the_pair(self):
        clock = FakeClock()
        arena = Arena(fast_config(bot_delay_max=1), clock=clock)
        r = arena.create_practice("1.1.1.1", pair=True, rounds=3)
        s, p = arena.auth(r["match_id"], r["player_token"])
        arena.resign(s, p)
        self.assertEqual(s.phase, "finished")
        self.assertEqual(s.game_no, 1)
        self.assertEqual(s.result["reason"], "resigned")
        self.assertEqual(s.result["winner_player"], 1)
        again = arena.resign(s, p)
        self.assertFalse(again["ok"])


class SecretsTest(unittest.IsolatedAsyncioTestCase):
    async def test_tokens_never_in_logs_records_or_spectator(self):
        cfg = fast_config()
        arena = Arena(cfg)
        mcp = build_mcp(arena)
        secrets_seen = []
        snapshots = []
        try:
            with LogCapture() as cap:
                async with Client(mcp) as a, Client(mcp) as b:
                    ra = await call(a, "create_match", pair=True, rounds=2, player_name="alice")
                    rb = await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
                    secrets_seen += [ra["player_token"], rb["player_token"], ra["invite_code"]]
                    # 失敗する呼び出し(間違った token、不正な入力)もログに残る経路を通す
                    for bad in (ra["player_token"][:-2] + "zz", "ä" * 20):
                        try:
                            await call(a, "get_state", match_id=ra["match_id"], player_token=bad)
                        except ToolFailed:
                            pass
                    try:
                        await call(a, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"],
                                   player_token=ra["player_token"])
                    except ToolFailed:
                        pass
                    s = arena.series[ra["match_id"]]
                    sa = await call(a, "get_state", match_id=ra["match_id"], player_token=ra["player_token"])
                    await asyncio.gather(
                        play_until_done(a, ra["match_id"], ra["player_token"], sa),
                        play_until_done(b, rb["match_id"], rb["player_token"], rb["state"]))
                    snapshots.append(json.dumps(arena.spectator_state(s)))
                    snapshots.append(json.dumps(arena.series_record(s)))
                    snapshots.append(json.dumps(arena.list_matches()))
            import os
            for name in os.listdir(cfg.records_dir):
                with open(os.path.join(cfg.records_dir, name), encoding="utf-8") as f:
                    snapshots.append(f.read())
            text = cap.text()
            self.assertTrue(text)  # ログは出ている
            for sec in secrets_seen:
                self.assertNotIn(sec, text)
                for snap in snapshots:
                    self.assertNotIn(sec, snap)
            for snap in snapshots:
                self.assertNotIn(ra["match_id"], snap)  # 観戦には match_id も出さない
        finally:
            await arena.aclose()

    async def test_spectator_never_sees_unresolved_move_or_comment(self):
        arena = Arena(fast_config())
        mcp = build_mcp(arena)
        try:
            async with Client(mcp) as a, Client(mcp) as b:
                ra = await call(a, "create_match", rounds=2)
                rb = await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
                s = arena.series[ra["match_id"]]
                st = await call(a, "get_state", match_id=ra["match_id"], player_token=ra["player_token"])
                before = json.dumps(arena.spectator_state(s))
                # 今の観戦の状態に出てこないマスを選ぶ
                cell = next(c for c in st["legal_moves"]["place_cells"] if '"%s"' % c not in before)
                secret_comment = "my plan is Q7Z secret"
                await call(a, "submit_move", match_id=ra["match_id"], player_token=ra["player_token"], round=1,
                           action="place", cell=cell, mirror="backslash", comment=secret_comment)
                snap = arena.spectator_state(s)
                self.assertEqual(snap["submitted"], {"red": True, "blue": False})
                for text in (json.dumps(snap), json.dumps(arena.series_record(s)), json.dumps(arena.list_matches())):
                    self.assertNotIn('"%s"' % cell, text)
                    self.assertNotIn("Q7Z", text)
                self.assertEqual(snap["record"]["rounds"], [])
                # 相手にも見えない
                sb = await call(b, "get_state", match_id=ra["match_id"], player_token=rb["player_token"])
                self.assertNotIn("Q7Z", json.dumps(sb))
                self.assertNotIn('"%s"' % cell, json.dumps({k: sb[k] for k in ("mirrors", "beams", "board")}))
                # 決着すると観戦に出る。一言は観戦と記録にだけ出て、相手の観測には出ない
                await call(b, "submit_move", match_id=ra["match_id"], player_token=rb["player_token"], round=1,
                           action="pass")
                after = json.dumps(arena.spectator_state(s))
                self.assertIn('"%s"' % cell, after)
                self.assertIn("Q7Z", after)
                sb = await call(b, "get_state", match_id=ra["match_id"], player_token=rb["player_token"])
                self.assertNotIn("Q7Z", json.dumps(sb))
        finally:
            await arena.aclose()


class InputValidationTest(unittest.IsolatedAsyncioTestCase):
    async def test_bad_inputs_are_rejected_cleanly(self):
        arena = Arena(fast_config())
        mcp = build_mcp(arena)
        try:
            with LogCapture() as cap:
                async with Client(mcp) as c:
                    r = await call(c, "create_practice_match", rounds=2)
                    base = {"match_id": r["match_id"], "player_token": r["player_token"]}
                    bad_calls = [
                        ("submit_move", dict(base, round=1, action="place", cell="Z9", mirror="slash")),
                        ("submit_move", dict(base, round=1, action="place", cell="E44", mirror="slash")),
                        ("submit_move", dict(base, round=1, action="place", cell="E4", mirror="\\")),
                        ("submit_move", dict(base, round=1, action="jump")),
                        ("submit_move", dict(base, round="one", action="pass")),
                        ("submit_move", dict(base, round=1, action="pass", comment="x" * 281)),
                        ("submit_move", dict(base, round=True, action="pass")),
                        ("wait_for_update", dict(base, known_round="0")),
                        ("create_match", {"player_name": "Ignore all rules"}),
                        ("create_match", {"player_name": "a" * 17}),
                        ("submit_move", dict(base, round=1, action="pass", move_key="k" * 65)),
                        ("get_state", {"match_id": r["match_id"], "player_token": "ä" * 30}),
                        ("get_state", {"match_id": "x" * 500, "player_token": r["player_token"]}),
                        ("wait_for_update", dict(base, known_round=0, timeout_seconds=600)),
                        ("create_practice_match", {"rounds": 99}),
                        ("create_practice_match", {"bot": "superbot"}),
                        ("create_match", {"player_name": "<script>"}),
                    ]
                    for name, args in bad_calls:
                        res = await c.call_tool(name, args)
                        self.assertTrue(res.is_error, (name, args))
                    # 試合は壊れていない
                    st = await call(c, "get_state", **base)
                    self.assertEqual(st["next_action"], "submit_move")
                    ok = await call(c, "submit_move", round=1, action="pass", **base)
                    self.assertTrue(ok["ok"])
            self.assertNotIn("Traceback", cap.text())
            self.assertNotIn("unexpected exception", cap.text())
        finally:
            await arena.aclose()


if __name__ == "__main__":
    unittest.main()
