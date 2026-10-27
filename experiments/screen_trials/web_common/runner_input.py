"""入力の試験用のランナー。runner.py の写しで、60fps の上限を外す指定だけを除いた(ふだんの表示の条件で測る)。
元の説明: ブラウザ候補の共通ランナー(Python 標準ライブラリだけ)。
python runner.py <公開するフォルダ> <ページ> <結果名> [--headless] [--query "a=b&c=d"] [--timeout 秒]

- 127.0.0.1 の空いているポートで <公開するフォルダ> と web_common/ を配る
- POST /result で受けた JSON を results/<結果名>.json に保存する
- GET /stream?n=N&ticks=T&hz=H は、ゲーム処理(Python の World)を回して状態を SSE で送る(状態の受け渡しの試験)
- Edge を作業フォルダ内の専用プロファイルで開き、結果が届いたら(または時間切れで)Edge とサーバーを止める
"""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
TRIAL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(TRIAL, "common"))
from common import RESULTS, World, save  # noqa: E402
from stop import stop_tree  # noqa: E402

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

root, page, name = sys.argv[1], sys.argv[2], sys.argv[3]
headless = "--headless" in sys.argv
query = sys.argv[sys.argv.index("--query") + 1] if "--query" in sys.argv else ""
timeout = float(sys.argv[sys.argv.index("--timeout") + 1]) if "--timeout" in sys.argv else 300
done = threading.Event()
stream_stats = {}


class H(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = urlparse(path).path
        if p.startswith("/web_common/"):
            return os.path.join(HERE, p[len("/web_common/"):])
        return os.path.join(os.path.abspath(root), p.lstrip("/"))

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        data = json.loads(body)
        self.send_response(204)
        self.end_headers()
        if urlparse(self.path).path == "/log":
            print("page:", data, flush=True)
        if urlparse(self.path).path == "/result":
            snap = data.pop("snapshot", None)
            if snap and snap.startswith("data:image/png;base64,"):
                import base64
                with open(os.path.join(RESULTS, f"shot_{name}.png"), "wb") as f:
                    f.write(base64.b64decode(snap.split(",", 1)[1]))
            extra = {k: v for k, v in data.items() if k != "rows"}
            extra.update({"browser": "Edge " + ("headless" if headless else "window"), "server_stream": stream_stats})
            save(name, data.get("rows", []), extra)
            done.set()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/stream":
            return super().do_GET()
        print("stream requested", u.query, flush=True)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        n, ticks, hz = int(q.get("n", 1000)), int(q.get("ticks", 300)), float(q.get("hz", 60))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        w = World(n)
        nxt = time.perf_counter()
        enc = 0.0
        try:
            for _ in range(ticks):
                w.step()
                t = time.perf_counter()
                msg = "data: " + json.dumps(w.to_state(), separators=(",", ":")) + "\n\n"
                enc += time.perf_counter() - t
                self.wfile.write(msg.encode())
                self.wfile.flush()
                nxt += 1 / hz
                d = nxt - time.perf_counter()
                if d > 0:
                    time.sleep(d)
            self.wfile.write(b"event: end\ndata: {}\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        stream_stats.update({"sent": w.tick, "encode_ms_avg": round(enc / max(1, w.tick) * 1000, 3), "bytes_last": len(msg)})


PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 0
srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{port}/{page}" + (f"?{query}" if query else "")
profile = os.path.join(TRIAL, "_edge_profile")
args = [EDGE, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--window-size=840,720", "--new-window",
        # 窓が他の窓に隠れていると Edge がページを止める(画面ありの回が時間切れになった)ので、止めないようにする
        "--hide-crash-restore-bubble", "--noerrdialogs",  # 強制終了のあとの「ページの復元」の窓が手前に出て入力を奪ったため
        "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-background-timer-throttling"]
if headless:
    args.append("--headless=new")
if "--log" in sys.argv:  # ページのコンソールを標準エラーへ(確認用)
    args += ["--enable-logging=stderr", "--v=0"]
print("open", url, flush=True)
edge = None if "--no-browser" in sys.argv else subprocess.Popen(args + [url])  # --no-browser: 配るだけ(確認用)
ok = done.wait(timeout)
print("result" if ok else "TIMEOUT", name, flush=True)
# Edge を止める: 専用プロファイルを使っている msedge.exe だけを終了する
stop_tree(edge.pid) if edge is not None else None  # 自分が起動した Edge(とその子)だけを PID で止める
srv.shutdown()
srv.server_close()
sys.exit(0 if ok else 3)
