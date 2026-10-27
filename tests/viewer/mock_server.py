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
    """サーバーの観戦の API の形(feature/server の web.py・arena.py)をまねる。

    live1: 2試合1組。1試合目を step 秒ごとに1ラウンド進め、試合の間を 2*step 秒置いて、2試合目を進める。
    wait1: 相手を待っている。done1: 終局済みの2試合1組。
    """

    def __init__(self, step, start_at=0.0):
        self.step = step
        self.t0 = time.time() - start_at
        self.g1 = load(os.path.join(STATIC, "samples", "pair_s11_g1.json"))
        self.g2 = load(os.path.join(STATIC, "samples", "pair_s11_g2.json"))
        self.names = ["look", "diff"]  # 1試合目の赤が player0

    @staticmethod
    def color_names(game_no):
        a, b = "look", "diff"
        red, blue = (a, b) if game_no == 1 else (b, a)
        return {"red": {"name": red, "kind": "bot"}, "blue": {"name": blue, "kind": "bot"}}

    @staticmethod
    def partial(rec, k, game_no, sid):
        r = json.loads(json.dumps(rec))
        r["rounds"] = r["rounds"][:k]
        r["meta"] = {"spectate_id": sid, "game_number": game_no}
        if k < len(rec["rounds"]):
            r["finished"] = False
            r["result"] = None
        return r

    def series_result(self):
        g1, g2 = self.g1["result"], self.g2["result"]
        margin = (g1["score"]["red"] - g1["score"]["blue"]) + (g2["score"]["blue"] - g2["score"]["red"])
        w = 0 if margin > 0 else 1 if margin < 0 else None
        return {"games": [{"game": 1, "red": "look", "blue": "diff", "result": g1},
                          {"game": 2, "red": "diff", "blue": "look", "result": g2}],
                "winner_player": w, "decided_by": "margin" if w is not None else "draw", "margin_player0": margin,
                "games_won": {"player0": 1, "player1": 1}, "winner": self.names[w] if w is not None else "draw"}

    def live_state(self):
        """(phase, 試合の番号, 解決済みのラウンド数, 赤が出したか, 青が出したか, 期限)"""
        el = time.time() - self.t0
        n1, n2 = len(self.g1["rounds"]), len(self.g2["rounds"])
        frac = (el % self.step) / self.step
        if el < n1 * self.step:
            return "playing", 1, int(el // self.step), frac > 0.3, frac > 0.65, self.t0 + (int(el // self.step) + 1) * self.step + 60
        gap_end = (n1 + 2) * self.step
        if el < gap_end:
            return "between_games", 1, n1, False, False, self.t0 + gap_end
        e2 = el - gap_end
        if e2 < n2 * self.step:
            k = int(e2 // self.step)
            return "playing", 2, k, frac > 0.3, frac > 0.65, self.t0 + gap_end + (k + 1) * self.step + 60
        return "finished", 2, n2, False, False, None

    def snapshot(self, sid):
        now = time.time()
        base = {"spectate_id": sid, "version": int(now - self.t0) if sid == "live1" else 1, "updated_at": iso(now),
                "server_time": iso(now), "mode": "practice", "max_rounds": 15, "deadline_at": None, "round": None}
        if sid == "live1":
            phase, gno, k, sr, sb, dl = self.live_state()
            status = {"playing": "playing", "between_games": "playing", "finished": "finished"}[phase]
            g1 = self.partial(self.g1, k if gno == 1 else len(self.g1["rounds"]), 1, sid)
            games = [{"game": 1, "players": self.color_names(1), "result": g1["result"]}]
            prev = []
            rec = g1
            if gno == 2:
                g2 = self.partial(self.g2, k, 2, sid)
                games.append({"game": 2, "players": self.color_names(2), "result": g2["result"]})
                prev, rec = [g1], g2
            base.update(status=status, phase=phase, players=self.color_names(gno),
                        submitted={"red": sr, "blue": sb} if phase == "playing" else {"red": False, "blue": False},
                        pair={"enabled": True, "game_number": gno, "games_in_match": 2, "games": games, "previous_records": prev},
                        record=rec)
            if phase == "playing":
                base["round"] = k + 1
                base["deadline_at"] = iso(dl)
            elif phase == "between_games":
                base["next_game_starts_by"] = iso(dl)
            else:
                base["result"] = self.series_result()
                base["end_reason"] = "completed"
            return base
        if sid == "wait1":
            base.update(status="waiting", phase="waiting_for_opponent",
                        players={"red": {"name": "kestrel", "kind": "llm"}, "blue": {"name": None, "kind": None}},
                        submitted={"red": False, "blue": False},
                        pair={"enabled": True, "game_number": 0, "games_in_match": 2, "games": [], "previous_records": []},
                        record=None)
            return base
        if sid == "done1":
            g1 = self.partial(self.g1, len(self.g1["rounds"]), 1, sid)
            g2 = self.partial(self.g2, len(self.g2["rounds"]), 2, sid)
            base.update(status="finished", phase="finished", players=self.color_names(2),
                        submitted={"red": False, "blue": False},
                        pair={"enabled": True, "game_number": 2, "games_in_match": 2,
                              "games": [{"game": 1, "players": self.color_names(1), "result": g1["result"]},
                                        {"game": 2, "players": self.color_names(2), "result": g2["result"]}],
                              "previous_records": [g1]},
                        record=g2, result=self.series_result(), end_reason="completed")
            return base
        return None

    def series_record(self, sid):
        snap = self.snapshot(sid)
        games = list(snap["pair"]["previous_records"]) + ([snap["record"]] if snap["record"] else [])
        return {"format": "prism_garden/match_record", "format_version": 1, "spectate_id": sid, "mode": "practice",
                "pair": True, "rounds": 15, "seed": 11, "players": [{"name": "look", "kind": "bot"}, {"name": "diff", "kind": "bot"}],
                "status": snap["status"], "phase": snap["phase"], "end_reason": snap.get("end_reason"),
                "result": snap.get("result"), "games": games}

    def listing(self):
        out = []
        for sid in ("live1", "wait1", "done1"):
            s = self.snapshot(sid)
            rec = s["record"]
            out.append({"spectate_id": sid, "status": s["status"], "phase": s["phase"], "mode": "practice",
                        "players": s["players"], "pair": True, "game_number": s["pair"]["game_number"],
                        "games_in_match": 2, "round": len(rec["rounds"]) if rec else 0, "max_rounds": 15,
                        "score": (rec["rounds"][-1]["total"] if rec and rec["rounds"] else None),
                        "updated_at": iso(time.time() - (0 if sid == "live1" else 300)),
                        "winner": (s.get("result") or {}).get("winner")})
        return {"matches": out}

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

    def send_file(self, path, root=STATIC, base=False):
        real = os.path.realpath(path)
        if not real.startswith(os.path.realpath(root) + os.sep) or not os.path.isfile(real):
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(real)[0] or "application/octet-stream"
        if real.endswith(".js"):
            ctype = "text/javascript"
        with open(real, "rb") as f:
            body = f.read()
        if base:  # 本物のサーバーと同じく、/ と /watch/{id} では静的ファイルを /static/ から読ませる
            body = body.replace(b"<head>", b'<head>\n<base href="/static/">', 1)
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
            return self.send_file(os.path.join(STATIC, "index.html"), base=True)
        if path.startswith("/watch/"):
            return self.send_file(os.path.join(STATIC, "watch.html"), base=True)
        if path.startswith("/static/"):
            return self.send_file(os.path.join(STATIC, *path[len("/static/"):].split("/")))
        if path.startswith("/tests/viewer/"):  # ブラウザ内の確認のページと、テスト用の記録
            return self.send_file(os.path.join(HERE, *path[len("/tests/viewer/"):].split("/")), root=HERE)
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
                return self.send_json(w.series_record(sid))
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
                key = json.dumps([snap["status"], snap["phase"], snap["submitted"], snap["pair"]["game_number"],
                                  len((snap["record"] or {}).get("rounds", []))])
                if key != last:
                    seq += 1
                    data = json.dumps(snap, ensure_ascii=False)
                    # 本物のサーバーと同じ: 状態は event: snapshot、終局のあとに中身のない event: end
                    self.wfile.write(("id: %d\nevent: snapshot\ndata: %s\n\n" % (seq, data)).encode("utf-8"))
                    self.wfile.flush()
                    last = key
                    if snap["status"] == "finished":
                        self.wfile.write(b"event: end\ndata: {}\n\n")
                        self.wfile.flush()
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
    ap.add_argument("--start-at", type=float, default=0.0, help="start the live match this many seconds in")
    a = ap.parse_args()
    Handler.world = World(a.step, a.start_at)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    srv.daemon_threads = True
    print("mock server on http://127.0.0.1:%d/" % a.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
