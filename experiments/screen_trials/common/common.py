"""全候補で共通に使う「盤面の状態」と「計測の枠組み」。

- World: 格子(40x30 マス, 1 マス 20px, 画面 800x600)の上を N 個のユニットが動く。
  陣営は 0(赤)と 1(青)。毎 tick 全ユニットが 1 歩動き、壁で跳ね返る。
- Bench: 1 フレームの時間を「状態更新」と「描画(画面への反映を含む)」に分けて記録する。
- EngineClient: ゲーム処理を別プロセス(engine.py)で動かし、JSON 1 行 = 1 tick で受け取る。
"""
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time

W, H = 800, 600
CELL = 20
GRID_W, GRID_H = W // CELL, H // CELL
UNIT = 6
COLORS = [(220, 60, 60), (60, 110, 230)]
BG = (20, 20, 28)
GRID = (50, 50, 64)

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(os.path.dirname(HERE), "results")

def cpu_load(sec=1.0):
    """直前 sec 秒のシステム全体の CPU 使用率(%)。Windows の GetSystemTimes を使う。他の OS では None。"""
    try:
        import ctypes
        from ctypes import wintypes

        def times():
            i, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
            ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
            f = lambda t: (t.dwHighDateTime << 32) | t.dwLowDateTime
            return f(i), f(k), f(u)

        i0, k0, u0 = times()
        time.sleep(sec)
        i1, k1, u1 = times()
        tot = (k1 - k0) + (u1 - u0)  # kernel には idle が含まれる
        return round(100 * (tot - (i1 - i0)) / tot, 1) if tot else None
    except Exception:
        return None


STARTED_AT = time.strftime("%Y-%m-%d %H:%M:%S")
CPU_BEFORE = cpu_load() if os.environ.get("BENCH_NO_LOAD") != "1" else None

WARMUP = int(os.environ.get("BENCH_WARMUP", 30))
FRAMES = int(os.environ.get("BENCH_FRAMES", 300))
NS = [int(x) for x in os.environ.get("BENCH_NS", "100,1000,10000").split(",")]


class World:
    def __init__(self, n, seed=1):
        rng = random.Random(seed)
        self.n = n
        self.tick = 0
        self.x = [rng.uniform(0, W - UNIT) for _ in range(n)]
        self.y = [rng.uniform(0, H - UNIT) for _ in range(n)]
        self.vx = [rng.uniform(-2, 2) for _ in range(n)]
        self.vy = [rng.uniform(-2, 2) for _ in range(n)]
        self.team = [i % 2 for i in range(n)]

    def step(self):
        x, y, vx, vy = self.x, self.y, self.vx, self.vy
        mx, my = W - UNIT, H - UNIT
        for i in range(self.n):
            nx = x[i] + vx[i]
            if nx < 0 or nx > mx:
                vx[i] = -vx[i]
                nx = x[i] + vx[i]
            ny = y[i] + vy[i]
            if ny < 0 or ny > my:
                vy[i] = -vy[i]
                ny = y[i] + vy[i]
            x[i] = nx
            y[i] = ny
        self.tick += 1

    def counts(self):
        # 陣営ごとの数(毎フレーム数え直す)
        red = blue = 0
        for i in range(self.n):
            if self.team[i] == 0:
                red += 1
            else:
                blue += 1
        return red, blue

    def hud(self):
        r, b = self.counts()
        return f"tick {self.tick}  red {r}  blue {b}  N {self.n}"

    def to_state(self):
        r, b = self.counts()
        return {
            "tick": self.tick,
            "counts": [r, b],
            "units": [[round(self.x[i], 1), round(self.y[i], 1), self.team[i]] for i in range(self.n)],
        }


class Bench:
    """1 フレームの時間を計る。update() と draw() の間に lap() を呼ぶ。"""

    def __init__(self, name, n, note=""):
        self.name, self.n, self.note = name, n, note
        self.upd, self.drw, self.tot = [], [], []
        self.i = 0

    def frame(self, update, draw):
        t0 = time.perf_counter()
        update()
        t1 = time.perf_counter()
        draw()
        t2 = time.perf_counter()
        if self.i >= WARMUP:
            self.upd.append(t1 - t0)
            self.drw.append(t2 - t1)
            self.tot.append(t2 - t0)
        self.i += 1
        return self.done()

    def done(self):
        return len(self.tot) >= FRAMES

    def summary(self):
        def ms(a):
            return round(statistics.mean(a) * 1000, 3) if a else None

        def p95(a):
            return round(sorted(a)[int(len(a) * 0.95) - 1] * 1000, 3) if a else None

        t = ms(self.tot)
        return {
            "name": self.name,
            "n": self.n,
            "frames": len(self.tot),
            "warmup": WARMUP,
            "update_ms": ms(self.upd),
            "draw_ms": ms(self.drw),
            "draw_p95_ms": p95(self.drw),
            "frame_ms": t,
            "fps": round(1000 / t, 1) if t else None,
            "note": self.note,
        }


def save(name, rows, extra=None):
    os.makedirs(RESULTS, exist_ok=True)
    out = {"name": name, "python": sys.version.split()[0], "started_at": STARTED_AT,
           "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"), "cpu_load_before_pct": CPU_BEFORE, "rows": rows}
    if extra:
        out.update(extra)
    with open(os.path.join(RESULTS, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))


class EngineClient:
    """engine.py を子プロセスで起動し、標準出力の JSON 行を別スレッドで読む。
    latest() は最新の状態(dict)を返す。"""

    def __init__(self, n, ticks=200, hz=0):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "engine.py"), str(n), str(ticks), str(hz)],
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
            env={**os.environ, "BENCH_NO_LOAD": "1"},
        )
        self.state = None
        self.received = 0
        self.decode_s = 0.0
        self.th = threading.Thread(target=self._read, daemon=True)
        self.th.start()

    def _read(self):
        for line in self.proc.stdout:
            t = time.perf_counter()
            s = json.loads(line)
            self.decode_s += time.perf_counter() - t
            self.state = s
            self.received += 1

    def latest(self):
        return self.state

    def finished(self):
        return self.proc.poll() is not None and not self.th.is_alive()

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
