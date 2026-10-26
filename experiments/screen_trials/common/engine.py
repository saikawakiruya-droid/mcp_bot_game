"""ゲーム処理だけを行う別プロセス。1 tick ごとに状態を JSON 1 行で標準出力へ書く。
使い方: python engine.py N TICKS HZ   (HZ=0 なら待たずに出せるだけ出す)"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import World

n, ticks, hz = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
w = World(n)
period = 1 / hz if hz > 0 else 0
nxt = time.perf_counter()
out = sys.stdout
for _ in range(ticks):
    w.step()
    out.write(json.dumps(w.to_state(), separators=(",", ":")) + "\n")
    out.flush()
    if period:
        nxt += period
        d = nxt - time.perf_counter()
        if d > 0:
            time.sleep(d)
