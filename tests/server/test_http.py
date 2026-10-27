"""実際の uvicorn(127.0.0.1 の空きポート)での試験。

- MCP の HTTP(Streamable HTTP)で練習試合を完走する
- Host と Origin の許可リスト(MCP と観戦の両方)
- 観戦: 一覧・スナップショット・SSE(event: snapshot、id、Last-Event-ID での再接続、終局で end)・record.json・静的ページ
- 観戦の接続数の上限、token がアクセスログに出ないこと
- 複数ワーカーでの起動を断る、設定の読み込み
"""
import http.client
import re
import json
import socket
import unittest

from _helpers import Client, LiveServer, LogCapture, asyncio, call, play_until_done

from prism_garden_server.app import MultipleWorkersError, check_single_process
from prism_garden_server.config import load_config


def get(port, path, headers=None, method="GET", body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        h = {"Host": "127.0.0.1:%d" % port}
        h.update(headers or {})
        conn.request(method, path, body=body, headers=h)
        r = conn.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    finally:
        conn.close()


class SSEReader:
    """EventSource の代わり(素の HTTP で text/event-stream を1イベントずつ読む)。"""

    def __init__(self, port, path, last_event_id=None, timeout=10):
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        h = {"Host": "127.0.0.1:%d" % port, "Accept": "text/event-stream"}
        if last_event_id is not None:
            h["Last-Event-ID"] = str(last_event_id)
        self.conn.request("GET", path, headers=h)
        self.resp = self.conn.getresponse()

    def next_event(self):
        """次のイベント(コメントと retry だけの塊は飛ばす)。{"event","id","data"}。時間切れは socket.timeout。"""
        ev = {}
        while True:
            line = self.resp.readline()
            if not line:
                return None
            line = line.decode("utf-8").rstrip("\r\n")
            if line == "":
                if "event" in ev or "data" in ev:
                    return ev
                ev = {}
                continue
            if line.startswith(":"):
                continue
            k, _, v = line.partition(":")
            ev[k] = v[1:] if v.startswith(" ") else v

    def settimeout(self, t):
        self.conn.sock.settimeout(t)

    def close(self):
        self.conn.close()


class HttpTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.cap = LogCapture().__enter__()
        cls.srv = LiveServer(max_spectators_per_ip=3, bot_delay_min=0.2, bot_delay_max=0.4).__enter__()
        cls.port = cls.srv.port
        cls.tokens = []

    @classmethod
    def tearDownClass(cls):
        cls.srv.__exit__(None, None, None)
        cls.cap.__exit__(None, None, None)
        text = cls.cap.text()
        assert "uvicorn.access" in cls.cap.names, "access log was not captured"
        assert len(cls.tokens) >= 5
        for t in cls.tokens:
            assert t not in text, "a token appeared in the logs"

    async def _practice(self, c, rounds=3, bot="diff"):
        r = await call(c, "create_practice_match", bot=bot, rounds=rounds)
        self.tokens.append(r["player_token"])
        return r

    async def test_practice_game_over_http(self):
        async with Client(self.srv.url + "/mcp") as c:
            r = await self._practice(c, rounds=3)
            st = await play_until_done(c, r["match_id"], r["player_token"], r["state"])
        self.assertEqual(st["phase"], "finished")
        self.assertEqual(st["match_result"]["games"][0]["result"]["rounds_played"], 3)
        sid = r["state"]["spectate_id"]
        status, headers, body = get(self.port, "/api/matches/%s/record.json" % sid)
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["content-disposition"])
        rec = json.loads(body)
        self.assertEqual(rec["status"], "finished")
        self.assertEqual(len(rec["games"][0]["rounds"]), 3)
        self.assertNotIn(r["player_token"].encode(), body)
        self.assertNotIn(r["match_id"].encode(), body)

    async def test_host_and_origin_allow_lists(self):
        init = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode()
        mcp_headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        # 悪い Host は MCP も観戦も 421
        for path, method, body, extra in (("/mcp", "POST", init, mcp_headers), ("/api/matches", "GET", None, {})):
            h = dict(extra)
            h["Host"] = "evil.example.com"
            status, _, _ = get(self.port, path, h, method, body)
            self.assertEqual(status, 421, path)
            h = dict(extra)
            h["Host"] = "localhost"  # ポートを省いた形も許可リストにない
            self.assertEqual(get(self.port, path, h, method, body)[0], 421, path)
            # 悪い Origin は 403
            h = dict(extra)
            h["Origin"] = "https://evil.example.com"
            self.assertEqual(get(self.port, path, h, method, body)[0], 403, path)
            h["Origin"] = "null"
            self.assertEqual(get(self.port, path, h, method, body)[0], 403, path)
        # 自分のオリジンと Origin なしは通る
        for origin in ("http://127.0.0.1:%d" % self.port, "http://localhost:%d" % self.port, None):
            h = {} if origin is None else {"Origin": origin}
            status, _, _ = get(self.port, "/api/matches", h)
            self.assertEqual(status, 200, origin)
        async with Client(self.srv.url + "/mcp") as c:  # 許可された Host の MCP は動く
            r = await call(c, "get_rules")
            self.assertIn("rules", r)

    async def test_spectator_sse_snapshot_reconnect_and_end(self):
        async with Client(self.srv.url + "/mcp") as c:
            r = await self._practice(c, rounds=2, bot="random")
            mid, tok = r["match_id"], r["player_token"]
            sid = r["state"]["spectate_id"]
            # 一覧とスナップショット
            status, _, body = get(self.port, "/api/matches")
            lst = json.loads(body)["matches"]
            row = next(m for m in lst if m["spectate_id"] == sid)
            self.assertEqual(row["status"], "playing")
            self.assertIn("updated_at", row)
            self.assertNotIn(mid.encode(), body)
            status, headers, body = get(self.port, "/api/matches/%s" % sid)
            self.assertEqual(status, 200)
            snap = json.loads(body)
            for k in ("spectate_id", "status", "players", "submitted", "deadline_at", "pair", "record"):
                self.assertIn(k, snap)
            self.assertEqual(snap["players"]["red"]["name"], "player")
            self.assertEqual(get(self.port, "/api/matches/%s" % mid)[0], 404)  # match_id では引けない

            sse = SSEReader(self.port, "/api/matches/%s/events" % sid)
            self.assertEqual(sse.resp.status, 200)
            self.assertTrue(sse.resp.getheader("content-type").startswith("text/event-stream"))
            first = await asyncio.to_thread(sse.next_event)
            self.assertEqual(first["event"], "snapshot")
            v0 = int(first["id"])
            self.assertEqual(json.loads(first["data"])["spectate_id"], sid)

            # 手を出すと、新しい id の snapshot が届く
            await call(c, "submit_move", match_id=mid, player_token=tok, round=1, action="pass")
            ev = await asyncio.to_thread(sse.next_event)
            self.assertEqual(ev["event"], "snapshot")
            self.assertGreater(int(ev["id"]), v0)
            sse.close()

            # Last-Event-ID = 今の版で再接続すると、変化があるまで何も来ない(相手が来るまで動かない対人戦で確かめる)
            async with Client(self.srv.url + "/mcp") as other:
                pv = await call(other, "create_match", rounds=1)
                self.tokens += [pv["player_token"], pv["invite_code"]]
                psid = pv["state"]["spectate_id"]
                pcur = json.loads(get(self.port, "/api/matches/%s" % psid)[2])["version"]
                sse2 = SSEReader(self.port, "/api/matches/%s/events" % psid, last_event_id=pcur, timeout=1.0)
                with self.assertRaises((socket.timeout, TimeoutError)):
                    await asyncio.to_thread(sse2.next_event)
                sse2.close()
                sse2 = SSEReader(self.port, "/api/matches/%s/events" % psid, last_event_id=pcur, timeout=10)
                joined = await call(c, "join_match", match_id=pv["match_id"], invite_code=pv["invite_code"])
                self.tokens.append(joined["player_token"])
                ev = await asyncio.to_thread(sse2.next_event)
                self.assertEqual(ev["event"], "snapshot")
                self.assertGreater(int(ev["id"]), pcur)
                self.assertEqual(json.loads(ev["data"])["status"], "playing")
                sse2.close()
                await call(other, "resign", match_id=pv["match_id"], player_token=pv["player_token"])
            cur = json.loads(get(self.port, "/api/matches/%s" % sid)[2])["version"]
            # 古い id で再接続すると、すぐに最新が届く
            sse3 = SSEReader(self.port, "/api/matches/%s/events" % sid, last_event_id=0)
            ev = await asyncio.to_thread(sse3.next_event)
            self.assertEqual(ev["event"], "snapshot")
            self.assertGreaterEqual(int(ev["id"]), cur)
            # 最後まで進めると end が届く
            st = await call(c, "get_state", match_id=mid, player_token=tok)
            await play_until_done(c, mid, tok, st)

            def until_end():
                last = None
                while True:
                    e = sse3.next_event()
                    if e is None or e.get("event") == "end":
                        return e, last
                    last = e
            end, last = await asyncio.to_thread(until_end)
            self.assertEqual(end["event"], "end")
            self.assertEqual(json.loads(last["data"])["status"], "finished")
            sse3.close()

    async def test_spectator_connection_limit(self):
        async with Client(self.srv.url + "/mcp") as c:
            r = await self._practice(c, rounds=15)
            sid = r["state"]["spectate_id"]
            readers = []
            try:
                for _ in range(3):
                    s = SSEReader(self.port, "/api/matches/%s/events" % sid)
                    await asyncio.to_thread(s.next_event)  # 流れ始めて数えられるまで読む
                    readers.append(s)
                status, _, _ = get(self.port, "/api/matches/%s/events" % sid)
                self.assertEqual(status, 503)
            finally:
                for s in readers:
                    s.close()
            await call(c, "resign", match_id=r["match_id"], player_token=r["player_token"])

    async def test_pages_and_static(self):
        async with Client(self.srv.url + "/mcp") as c:
            r = await self._practice(c, rounds=1)
            sid = r["state"]["spectate_id"]
            await call(c, "resign", match_id=r["match_id"], player_token=r["player_token"])
        status, headers, body = get(self.port, "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertIn("content-security-policy", headers)
        status, headers, body = get(self.port, "/watch/%s" % sid)
        self.assertEqual(status, 200)
        # サーバーが <base href="/static/"> を入れる。インラインのスクリプトは無く、CSP もインラインを許さない
        self.assertIn(b'<head>\n<base href="/static/">', body)
        self.assertIsNone(re.search(rb"<script(?![^>]*\bsrc=)[^>]*>", body))
        csp = headers["content-security-policy"]
        script_src = next(d for d in csp.split(";") if d.strip().startswith("script-src"))
        self.assertNotIn("unsafe-inline", script_src)
        self.assertIn("base-uri 'self'", csp)
        status, _, body = get(self.port, "/")
        self.assertIn(b'<base href="/static/">', body)
        self.assertNotIn(b"<base", get(self.port, "/static/watch.html")[2])  # 直接開くときは隣から読む
        self.assertEqual(get(self.port, "/static/js/watch.js")[0], 200)
        status, headers, body = get(self.port, "/watch/doesnotexist")
        self.assertEqual(status, 404)
        self.assertIn("text/html", headers["content-type"])
        self.assertIn(b'<a href="/">', body)            # 一覧へ戻るリンク
        status, headers, body = get(self.port, "/favicon.ico")
        self.assertEqual(status, 200)
        self.assertIn("svg", headers["content-type"])
        self.assertEqual(get(self.port, "/static/favicon.svg")[0], 200)
        self.assertIn(b'rel="icon"', get(self.port, "/")[2])
        self.assertEqual(get(self.port, "/static/watch.html")[0], 200)
        for bad in ("/static/../app.py", "/static/..%2Fapp.py", "/static/app.py", "/static/x/../../arena.py"):
            self.assertEqual(get(self.port, bad)[0], 404, bad)
        self.assertEqual(get(self.port, "/api/matches/doesnotexist/record.json")[0], 404)


class StartupTest(unittest.TestCase):
    def test_refuses_multiple_workers(self):
        with self.assertRaises(MultipleWorkersError):
            check_single_process(environ={"WEB_CONCURRENCY": "2"}, argv=["x"])
        with self.assertRaises(MultipleWorkersError):
            check_single_process(environ={}, argv=["uvicorn", "app", "--workers", "4"])
        with self.assertRaises(MultipleWorkersError):
            check_single_process(environ={}, argv=["uvicorn", "--workers=2"])
        check_single_process(environ={"WEB_CONCURRENCY": "1"}, argv=["x", "--workers", "1"])

    def test_config_from_env_and_args(self):
        import os
        old = dict(os.environ)
        try:
            os.environ["PRISM_MOVE_DEADLINE"] = "45"
            os.environ["PRISM_ALLOWED_HOSTS"] = "game.example.com,game.example.com:*"
            os.environ["PRISM_DENY_SAME_IP_JOIN"] = "true"
            cfg = load_config(["--port", "9001", "--max-matches", "7"])
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.assertEqual(cfg.host, "127.0.0.1")
        self.assertEqual(cfg.port, 9001)
        self.assertEqual(cfg.move_deadline, 45.0)
        self.assertEqual(cfg.max_matches, 7)
        self.assertTrue(cfg.deny_same_ip_join)
        self.assertEqual(cfg.effective_allowed_hosts(), ["game.example.com", "game.example.com:*"])
        self.assertIn("https://game.example.com", cfg.effective_allowed_origins())
        with self.assertRaises(ValueError):
            load_config(["--bot-delay-max", "500"])


if __name__ == "__main__":
    unittest.main()
