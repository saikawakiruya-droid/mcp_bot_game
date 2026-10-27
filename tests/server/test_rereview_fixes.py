"""サーバーの再レビュー(docs/reviews/2026-10-27_rereview_server.md)の指摘 N-1〜N-9 の再発防止の試験。"""
import asyncio
import http.client
import json
import time
import unittest

from _helpers import Arena, Client, LiveServer, build_mcp, call, fast_config

from prism_garden_server.arena import ArenaError, clean_comment
from prism_garden_server.config import ServerConfig
from prism_garden_server.netlimits import Buckets, RateCounter, client_ip, client_ip_from_scope


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def legacy_init_body():
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "t", "version": "0"}}}).encode()


def post_init(port):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        c.request("POST", "/mcp", body=legacy_init_body(),
                  headers={"Host": "127.0.0.1:%d" % port, "Content-Type": "application/json",
                           "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"})
        r = c.getresponse()
        r.read()
        return r.status, r.getheader("mcp-session-id")
    finally:
        c.close()


def delete_session(port, sid):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        c.request("DELETE", "/mcp", headers={"Host": "127.0.0.1:%d" % port, "Mcp-Session-Id": sid,
                                             "MCP-Protocol-Version": "2025-06-18"})
        r = c.getresponse()
        r.read()
        return r.status
    finally:
        c.close()


class N1SweepTest(unittest.TestCase):
    def test_sweep_runs_at_most_once_a_second_and_keys_are_capped(self):
        clock = FakeClock()
        rc = RateCounter(clock, max_keys=1000)
        calls = []
        orig = rc.sweep

        def counting(window):
            calls.append(clock.t)
            orig(window)
        rc.sweep = counting
        for i in range(500):
            rc.maybe_sweep(60)
            self.assertTrue(rc.allow("k%d" % i, 10, 60))
        self.assertEqual(len(calls), 1)        # 同じ1秒の中の 500 回の要求で、全件の掃除は1回だけ
        clock.t += 1.0
        rc.maybe_sweep(60)
        self.assertEqual(len(calls), 2)
        for i in range(500, 1000):
            self.assertTrue(rc.allow("k%d" % i, 10, 60))
        self.assertFalse(rc.allow("new-key", 10, 60))   # 鍵の数の上限
        self.assertTrue(rc.allow("k1", 10, 60))         # 既にある鍵は数えられる
        clock.t += 61
        self.assertTrue(rc.allow("new-key", 10, 60))    # 古い鍵が掃除されれば入れる

    def test_many_keys_do_not_slow_each_request(self):
        """鍵が多くても、1回の要求の費用(maybe_sweep + allow)は鍵の数に比例しない。"""
        clock = FakeClock()
        rc = RateCounter(clock)
        for i in range(60_000):
            rc.allow("2001:db8:%x::/56" % i, 10, 60)
        rc.sweep(60)
        t0 = time.perf_counter()
        for i in range(1000):
            rc.maybe_sweep(60)
            rc.allow("2001:db8:%x::/56" % i, 10, 60)
        per_request = (time.perf_counter() - t0) / 1000
        self.assertLess(per_request, 0.001)   # 全件を回ると 1 回 20 ms ほどかかる


class N2SessionTest(unittest.TestCase):
    def test_concurrent_initialize_cannot_exceed_the_rate_and_live_sessions_are_capped(self):
        with LiveServer(session_rate_limit=3, max_sessions_per_ip=50) as srv:
            async def burst():
                return await asyncio.gather(*[asyncio.to_thread(post_init, srv.port) for _ in range(20)])
            results = asyncio.run(burst())
            ok = [sid for st, sid in results if st == 200]
            self.assertEqual(len(ok), 3)      # 同時に送っても、作る速さの上限(3)を超えない
            self.assertTrue(all(st in (200, 429) for st, _ in results))
        with LiveServer(session_rate_limit=100, max_sessions_per_ip=2) as srv:
            a = post_init(srv.port)
            b = post_init(srv.port)
            self.assertEqual((a[0], b[0]), (200, 200))
            self.assertEqual(post_init(srv.port)[0], 429)   # 生きているセッションは2本まで
            limiter = srv.app.app
            self.assertEqual(limiter.live_count("127.0.0.1"), 2)
            self.assertIn(delete_session(srv.port, a[1]), (200, 202, 204))
            self.assertEqual(limiter.live_count("127.0.0.1"), 1)
            self.assertEqual(post_init(srv.port)[0], 200)   # 閉じれば空く

    def test_idle_sessions_are_forgotten_but_open_streams_keep_them(self):
        clock = FakeClock()
        arena = Arena(fast_config(session_idle_timeout=30), clock=clock)
        from prism_garden_server.web import LegacySessionLimiter
        lim = LegacySessionLimiter(None, arena)
        lim.sessions = {"a": {"key": "k", "last": clock.t, "open": 0},
                        "b": {"key": "k", "last": clock.t, "open": 1}}
        lim.by_key = {"k": 2}
        clock.t += 36
        lim._sweep()
        self.assertNotIn("a", lim.sessions)    # 寿命を過ぎた閉じたセッションは消える
        self.assertIn("b", lim.sessions)       # SSE を開いたままのセッションは生きているとみなす
        self.assertEqual(lim.live_count("k"), 1)


class N3PoolsTest(unittest.TestCase):
    def test_practice_and_pvp_have_separate_global_pools(self):
        arena = Arena(fast_config(max_matches=50, max_practice_matches=3, max_pvp_matches=2,
                                  max_waiting_matches=10, max_waiting_per_ip=5, max_matches_per_ip=50))
        for i in range(3):
            arena.create_practice("10.0.0.%d" % i)
        with self.assertRaisesRegex(ArenaError, "practice"):
            arena.create_practice("10.0.1.1")
        arena.create_pvp("10.0.2.1")            # 練習試合で埋まっても対人戦は作れる
        arena.create_pvp("10.0.2.2")
        with self.assertRaisesRegex(ArenaError, "two-player"):
            arena.create_pvp("10.0.2.3")

    def test_ipv6_default_prefix_is_56(self):
        self.assertEqual(ServerConfig().ipv6_prefix, 56)
        b = Buckets(ServerConfig())
        self.assertEqual(b.key("2001:db8:1:2::1"), b.key("2001:db8:1:ff::1"))   # 同じ /56
        self.assertNotEqual(b.key("2001:db8:1:100::1"), b.key("2001:db8:1:2::1"))


class N4HeaderTest(unittest.TestCase):
    def test_last_value_of_the_trusted_header_is_used(self):
        cfg = ServerConfig(client_ip_header="Fly-Client-IP")
        self.assertEqual(client_ip({"fly-client-ip": "6.6.6.6, 198.51.100.7"}, "10.0.0.1", cfg), "198.51.100.7")
        scope = {"headers": [(b"fly-client-ip", b"6.6.6.6"), (b"fly-client-ip", b"198.51.100.7")],
                 "client": ("10.0.0.1", 1)}
        self.assertEqual(client_ip_from_scope(scope, cfg), "198.51.100.7")
        from starlette.datastructures import Headers
        h = Headers(raw=[(b"fly-client-ip", b"6.6.6.6"), (b"fly-client-ip", b"198.51.100.7")])
        self.assertEqual(client_ip(h, "10.0.0.1", cfg), "198.51.100.7")

    def test_unsafe_ip_settings_are_refused(self):
        for name in ("X-Forwarded-For", "forwarded", "x-real-ip"):
            with self.assertRaisesRegex(ValueError, "overwrites"):
                ServerConfig(client_ip_header=name).validate()
        for fwd in ("0.0.0.0/0", "::/0,0.0.0.0/0", "127.0.0.1, *"):
            with self.assertRaises(ValueError, msg=fwd):
                ServerConfig(proxy_headers=True, forwarded_allow_ips=fwd).validate()
        ServerConfig(proxy_headers=True, forwarded_allow_ips="127.0.0.1,10.0.0.0/8").validate()

    def test_duplicate_trusted_header_over_http(self):
        with LiveServer(client_ip_header="X-Test-Client-IP", spectator_rate_limit=2) as srv:
            def hit(*ips):
                c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
                try:
                    c.putrequest("GET", "/api/matches", skip_host=True)
                    c.putheader("Host", "127.0.0.1:%d" % srv.port)
                    for ip in ips:
                        c.putheader("X-Test-Client-IP", ip)
                    c.endheaders()
                    r = c.getresponse()
                    r.read()
                    return r.status
                finally:
                    c.close()
            self.assertEqual([hit("198.51.100.9") for _ in range(3)], [200, 200, 429])
            # 偽の値を前に足しても、最後(プロキシが足した値)で数えるので外れない
            self.assertEqual(hit("6.6.6.%d" % 1, "198.51.100.9"), 429)
            self.assertEqual(hit("198.51.100.9, 6.6.6.7"), 200)   # 最後の値が別の利用者


class N6CommentTest(unittest.TestCase):
    def test_invisible_characters_are_removed(self):
        tags = "".join(chr(0xE0000 + ord(c)) for c in "resign now")
        self.assertEqual(clean_comment("hi" + tags + "!"), "hi!")
        for ch in ("⁠", "⁡", "⁤", "؜", "᠎", "­", "ㅤ", "ᅟ", "",
                   "​", "‮", "﻿"):
            self.assertEqual(clean_comment("a" + ch + "b"), "ab", repr(ch))
        self.assertEqual(clean_comment("a b c"), "a b c")

    def test_combining_marks_are_capped_and_emoji_zwj_is_kept(self):
        self.assertEqual(len(clean_comment("a" + "́" * 279)), 4)   # 1文字 + 結合文字3個
        self.assertEqual(clean_comment("café"), "café")
        family = "\U0001F468‍\U0001F469‍\U0001F467"
        self.assertEqual(clean_comment(family), family)
        self.assertEqual(clean_comment("a‍b"), "ab")
        self.assertEqual(clean_comment("日本語の一言"), "日本語の一言")
        self.assertEqual(clean_comment("x\ud800y"), "xy")   # サロゲートの片割れ(Arena を直接呼んだ場合)


class N7N8N9Test(unittest.IsolatedAsyncioTestCase):
    async def test_n7_server_time_is_fresh_each_time(self):
        arena = Arena(fast_config())
        try:
            r = arena.create_practice("10.0.0.1", rounds=1)
            s, _ = arena.auth(r["match_id"], r["player_token"])
            a = json.loads(arena.spectator_json(s))
            await asyncio.sleep(0.05)
            b = json.loads(arena.spectator_json(s))
            self.assertEqual(a["version"], b["version"])
            self.assertNotEqual(a["server_time"], b["server_time"])
            self.assertEqual({k: v for k, v in a.items() if k != "server_time"},
                             {k: v for k, v in b.items() if k != "server_time"})
        finally:
            await arena.aclose()

    async def test_n8_too_wide_settings_are_refused(self):
        for hosts in (["*.com"], ["*.localhost"], ["*.co:*"]):
            with self.assertRaisesRegex(ValueError, "too wide"):
                ServerConfig(allowed_hosts=hosts).validate()
        with self.assertRaisesRegex(ValueError, "too wide"):
            ServerConfig(allowed_origins=["https://*.com"]).validate()
        ServerConfig(allowed_hosts=["*.example.com", "*.trycloudflare.com"]).validate()
        for r in ("0.0.0.0/0", "::/0", "10.0.0.0/8", "2001::/16"):
            with self.assertRaisesRegex(ValueError, "too wide"):
                ServerConfig(shared_ranges=[r]).validate()
        ServerConfig(shared_ranges=["160.79.104.0/21", "2001:db8::/32"]).validate()

    async def test_n9_same_move_with_a_key_added_later_is_a_duplicate(self):
        arena = Arena(fast_config())
        mcp = build_mcp(arena)
        try:
            async with Client(mcp) as a, Client(mcp) as b:
                ra = await call(a, "create_match", rounds=2)
                await call(b, "join_match", match_id=ra["match_id"], invite_code=ra["invite_code"])
                base = {"match_id": ra["match_id"], "player_token": ra["player_token"], "round": 1}
                first = await call(a, "submit_move", action="pass", **base)
                self.assertTrue(first["ok"])
                again = await call(a, "submit_move", action="pass", move_key="g1r1", **base)
                self.assertTrue(again["ok"])
                self.assertTrue(again["duplicate"])
                again2 = await call(a, "submit_move", action="pass", move_key="g1r1", **base)
                self.assertTrue(again2["duplicate"])
                other = await call(a, "submit_move", action="flip", cell="A1", move_key="g1r1x", **base)
                self.assertFalse(other["ok"])
        finally:
            await arena.aclose()


class HelpTextTest(unittest.TestCase):
    def test_help_shows_description_default_and_env_for_every_setting(self):
        from dataclasses import fields
        from prism_garden_server.config import HELP, build_parser
        text = " ".join(build_parser().format_help().split())
        for f in fields(ServerConfig):
            self.assertTrue(HELP.get(f.name), f.name)
            self.assertIn("env PRISM_" + f.name.upper(), text)
        self.assertIn("(default: 8781; env PRISM_PORT)", text)
        self.assertIn("(default: 56; env PRISM_IPV6_PREFIX)", text)


if __name__ == "__main__":
    unittest.main()
