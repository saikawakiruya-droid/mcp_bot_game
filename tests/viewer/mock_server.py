"""観戦画面を確かめるための仮のサーバー(標準ライブラリだけ)。本物のサーバーの代わりではない。

観戦の API の形(GET /api/matches、/api/matches/{id}、/events の SSE、/record.json)と、
静的ファイル(/static/...、/ と /watch/{id} で HTML)を、記録のファイルから作って配る。

    python -B tests/viewer/mock_server.py [--port 8782] [--step 4]

試合(観戦 ID):
- live1: 記録を step 秒ごとに1ラウンドずつ進める(2試合1組の1試合目)。提出の状態と期限も変える。終局で end
- wait1: 相手を待っている(記録なし)
- done1: 終局済み(2試合1組の2試合目)
127.0.0.1 だけで待ち受ける。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
STATIC = os.path.join(ROOT, "src", "prism_garden_server", "static")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


class World:
    def __init__(self, step):
        self.step = step
        self.t0 = time.time()
        self.g1 = load(os.path.join(STATIC, "samples", "pair_s11_g1.json"))
        self.g2 = load(os.path.join(STATIC, "samples", "pair_s11_g2.json"))
        self.lock = threading.Lock()

    def pair(self, index, live_done):
        g1r = self.g1["result"] if live_done else None
        return {"pair_id": "mock-pair", "index": index, "of": 2, "a": "look", "b": "diff",
                "games": [{"index": 1, "spectate_id": "live1", "status": "finished" if live_done else "playing", "result": g1r},
                          {"index": 2, "spectate_id": "done1", "status": "finished", "result": self.g2["result"]}],
                "result": None}

    def live_state(self):
        """live1 の今の状態: (解決済みのラウンド数, 赤が出したか, 青が出したか, 期限, 終局か)"""
        el = time.time() - self.t0
        n = len(self.g1["rounds"])
        k = min(n, int(el // self.step))
        frac = (el % self.step) / self.step
        done = k >= n
        return k, frac > 0.3, frac > 0.65, self.t0 + (k + 1) * self.step + 60, done

    def snapshot(self, sid):
        if sid == "live1":
            k, sr, sb, dl, done = self.live_state()
            rec = dict(self.g1)
            rec["rounds"] = self.g1["rounds"][:k]
            if not done:
                rec["finished"] = False
                rec["result"] = None
            return {"spectate_id": "live1", "status": "finished" if done else "playing",
                    "players": {"red": {"name": "look"}, "blue": {"name": "diff"}},
                    "submitted": {"red": sr and not done, "blue": sb and not done},
                    "deadline_at": None if done else iso(dl), "pair": self.pair(1, done), "record": rec}
        if sid == "wait1":
            return {"spectate_id": "wait1", "status": "waiting", "players": {"red": {"name": "kestrel"}, "blue": {"name": "?"}},
                    "submitted": {"red": False, "blue": False}, "deadline_at": None, "pair": None, "record": None}
        if sid == "done1":
            return {"spectate_id": "done1", "status": "finished", "players": {"red": {"name": "diff"}, "blue": {"name": "look"}},
                    "submitted": {"red": False, "blue": False}, "deadline_at": None, "pair": self.pair(2, True), "record": self.g2}
        return None

    def listing(self):
        out = []
        for sid in ("live1", "wait1", "done1"):
            s = self.snapshot(sid)
            rec = s["record"]
            out.append({"spectate_id": sid, "status": s["status"],
                        "players": s["players"],
                        "pair": {"index": s["pair"]["index"], "of": 2} if s["pair"] else None,
                        "updated_at": iso(time.time() - (0 if sid == "live1" else 300))})
        return out


class Handler(BaseHTTPRequestHandler):
    world: World = None  # type: ignore

    def log_message(self, fmt, *args):  # 静かにする
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path):
        real = os.path.realpath(path)
        if not real.startswith(os.path.realpath(STATIC)) or not os.path.isfile(real):
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(real)[0] or "application/octet-stream"
        if real.endswith(".js"):
            ctype = "text/javascript"
        with open(real, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or ctype.endswith("json") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        w = self.world
        if path == "/":
            return self.send_file(os.path.join(STATIC, "index.html"))
        if path.startswith("/watch/"):
            return self.send_file(os.path.join(STATIC, "watch.html"))
        if path.startswith("/static/"):
            return self.send_file(os.path.join(STATIC, *path[len("/static/"):].split("/")))
        if path == "/api/matches":
            return self.send_json(w.listing())
        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "matches":
            sid = parts[2]
            snap = w.snapshot(sid)
            if snap is None:
                return self.send_json({"error": "not found"}, 404)
            if len(parts) == 3:
                return self.send_json(snap)
            if parts[3] == "record.json":
                if snap["status"] != "finished":
                    return self.send_json({"error": "not finished"}, 409)
                return self.send_json(snap["record"])
            if parts[3] == "events":
                return self.sse(sid)
        self.send_error(404)

    def sse(self, sid):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        seq = 0
        last = None
        last_beat = time.time()
        try:
            while True:
                snap = self.world.snapshot(sid)
                key = json.dumps([snap["status"], snap["submitted"], len((snap["record"] or {}).get("rounds", []))])
                if key != last:
                    seq += 1
                    data = json.dumps(snap, ensure_ascii=False)
                    ev = "end" if snap["status"] == "finished" else "snapshot"
                    self.wfile.write(("event: %s\nid: %d\ndata: %s\n\n" % (ev, seq, data)).encode("utf-8"))
                    self.wfile.flush()
                    last = key
                    if ev == "end":
                        return
                if time.time() - last_beat > 15:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    last_beat = time.time()
                time.sleep(0.25)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8782)
    ap.add_argument("--step", type=float, default=4.0)
    a = ap.parse_args()
    Handler.world = World(a.step)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    srv.daemon_threads = True
    print("mock server on http://127.0.0.1:%d/" % a.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
