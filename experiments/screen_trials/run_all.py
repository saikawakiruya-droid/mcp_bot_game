"""本計測: 全候補を 1 つずつ順番に動かす(同時には動かさない)。標準ライブラリだけ。
python run_all.py [reps] [only=名前,名前]

- 各回の前に、システム全体の CPU 使用率(5 秒平均)が 30% 未満になるまで待つ(最大 20 分)。
  下がらなければそのまま測り、記録に under_load=true を付ける。
- 結果ファイルは results/final/<結果名>__r<回>.json に写し、logs/run_all.jsonl に時刻・負荷・待ち時間を残す。
"""
import json
import os
import shutil
import subprocess
import sys
import time

T = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(T, "common"))
os.environ["BENCH_NO_LOAD"] = "1"
from common import cpu_load  # noqa: E402

R = os.path.join(T, "results")
FINAL = os.path.join(R, "final")
os.makedirs(FINAL, exist_ok=True)
LOG = os.path.join(T, "logs", "run_all.jsonl")
BASEPY = sys.executable
CNC = 0x00000010  # CREATE_NEW_CONSOLE


def v(name):
    return os.path.join(T, name, "venv", "Scripts", "python.exe")


def web(root, page, name, *extra):
    return dict(cmd=[BASEPY, "-I", os.path.join(T, "web_common", "runner.py"), root, page, name, "--timeout", "600", *extra], cwd=T)


C = {}  # 結果名 -> 実行のしかた
for m in ("window", "headless"):
    C[f"pygame_ce_{m}"] = dict(cmd=[v("pygame_ce"), "bench.py", m, "pygame_ce"], cwd=os.path.join(T, "pygame_ce"))
    C[f"pygame_{m}"] = dict(cmd=[v("pygame313"), "bench.py", m, "pygame"], cwd=os.path.join(T, "pygame_ce"))
for m in ("window", "hidden"):
    C[f"pyglet_{m}"] = dict(cmd=[v("pyglet"), "bench.py", m], cwd=os.path.join(T, "pyglet"))
    C[f"arcade_{m}"] = dict(cmd=[v("arcade313"), "bench.py", m], cwd=os.path.join(T, "arcade313"))
    C[f"raylib_{m}"] = dict(cmd=[v("raylib"), "bench.py", m], cwd=os.path.join(T, "raylib"))
for m in ("window", "headless"):
    C[f"pyxel_{m}"] = dict(cmd=[v("pyxel"), "bench.py", m], cwd=os.path.join(T, "pyxel"))
for m in ("window", "offscreen"):
    C[f"ursina_{m}"] = dict(cmd=[v("ursina"), "bench.py", m], cwd=os.path.join(T, "ursina"))
    C[f"panda3d_{m}"] = dict(cmd=[v("ursina"), "bench.py", m], cwd=os.path.join(T, "panda3d"))
C["rich_offscreen"] = dict(cmd=[v("textual"), "bench_rich.py", "offscreen"], cwd=os.path.join(T, "textual"))
C["textual_headless"] = dict(cmd=[v("textual"), "bench_textual.py", "headless"], cwd=os.path.join(T, "textual"))
C["textual_line_headless"] = dict(cmd=[v("textual"), "bench_textual_line.py", "headless"], cwd=os.path.join(T, "textual"))
for m, ex in (("window", ()), ("headless", ("--headless",))):
    C[f"canvas_{m}"] = web("web_canvas", "index.html", f"canvas_{m}", *ex)
    C[f"pixi_{m}"] = web("web_npm", "pixi.html", f"pixi_{m}", *ex)
    C[f"phaser_{m}"] = web("web_npm", "phaser.html", f"phaser_{m}", *ex)
    C[f"pygbag_{m}"] = web(os.path.join("pygbag", "app", "build", "web"), "index.html", f"pygbag_{m}", *ex)
    C[f"nicegui_{m}"] = dict(cmd=[v("nicegui"), "bench.py", m], cwd=os.path.join(T, "nicegui"))
    C[f"streamlit_{m}"] = dict(cmd=[BASEPY, "-I", "run.py", m], cwd=os.path.join(T, "streamlit"))

ONCE = {  # 1 回だけ測るもの(状態の受け渡し、実際の端末)
    "pygame_ce_handoff": dict(cmd=[v("pygame_ce"), "bench.py", "handoff", "pygame_ce"], cwd=os.path.join(T, "pygame_ce")),
    "pygame_handoff": dict(cmd=[v("pygame313"), "bench.py", "handoff", "pygame"], cwd=os.path.join(T, "pygame_ce")),
    "pyglet_handoff": dict(cmd=[v("pyglet"), "bench.py", "handoff"], cwd=os.path.join(T, "pyglet")),
    "arcade_handoff": dict(cmd=[v("arcade313"), "bench.py", "handoff"], cwd=os.path.join(T, "arcade313")),
    "raylib_handoff": dict(cmd=[v("raylib"), "bench.py", "handoff"], cwd=os.path.join(T, "raylib")),
    "pyxel_handoff": dict(cmd=[v("pyxel"), "bench.py", "handoff"], cwd=os.path.join(T, "pyxel")),
    "ursina_handoff": dict(cmd=[v("ursina"), "bench.py", "handoff"], cwd=os.path.join(T, "ursina")),
    "rich_handoff": dict(cmd=[v("textual"), "bench_rich.py", "handoff"], cwd=os.path.join(T, "textual")),
    "textual_handoff": dict(cmd=[v("textual"), "bench_textual.py", "handoff"], cwd=os.path.join(T, "textual")),
    "textual_line_handoff": dict(cmd=[v("textual"), "bench_textual_line.py", "handoff"], cwd=os.path.join(T, "textual")),
    "canvas_handoff": web("web_canvas", "index.html", "canvas_handoff", "--query", "mode=handoff"),
    "pixi_handoff": web("web_npm", "pixi.html", "pixi_handoff", "--query", "mode=handoff"),
    "phaser_handoff": web("web_npm", "phaser.html", "phaser_handoff", "--query", "mode=handoff"),
    "pygbag_handoff": web(os.path.join("pygbag", "app", "build", "web"), "index.html", "pygbag_handoff", "--query", "mode=handoff"),
    # 実際の端末(新しいコンソール窓)。Rich は 1 回の書き出しが重いのでフレーム数を減らす
    "rich_terminal": dict(cmd=["cmd", "/c", os.path.join(T, "textual", "terminal_rich.cmd")],
                          cwd=os.path.join(T, "textual"), console=True, env={"BENCH_FRAMES": "100", "BENCH_WARMUP": "10"}),
    "textual_line_terminal": dict(cmd=["cmd", "/c", os.path.join(T, "textual", "terminal_textual.cmd")],
                                  cwd=os.path.join(T, "textual"), console=True),
}


def log(rec):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False), flush=True)


GAVE_UP = [False]  # 直前に待ちきれなかったら、次からは短く待つ(負荷が続くと何日もかかるため)


def wait_quiet(limit=float(os.environ.get("RUN_ALL_LIMIT", 30)), max_wait=int(os.environ.get("RUN_ALL_MAXWAIT", 1200))):
    if GAVE_UP[0]:
        max_wait = min(max_wait, 120)
    t0 = time.time()
    while True:
        load = cpu_load(5)
        if load is None or load < limit or time.time() - t0 > max_wait:
            under = load is not None and load >= limit
            GAVE_UP[0] = under
            return load, round(time.time() - t0), under
        time.sleep(25)


def run_one(name, spec, rep):
    src = os.path.join(R, name + ".json")
    if os.path.exists(src):
        os.remove(src)
    load, waited, under = wait_quiet()
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    env = {**os.environ, **spec.get("env", {})}
    env.pop("BENCH_NO_LOAD", None)
    t0 = time.time()
    p = subprocess.Popen(spec["cmd"], cwd=spec["cwd"], env=env, creationflags=CNC if spec.get("console") else 0,
                         stdout=None if spec.get("console") else subprocess.DEVNULL,
                         stderr=None if spec.get("console") else open(os.path.join(T, "logs", f"run_{name}.err.txt"), "w"))
    try:
        rc = p.wait(timeout=900)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        rc = "timeout"
    ok = os.path.exists(src)
    if ok:
        shutil.copy(src, os.path.join(FINAL, f"{name}__r{rep}.json"))
        for ext in (".png", ".svg"):
            shot = os.path.join(R, f"shot_{name}{ext}")
            if os.path.exists(shot):
                shutil.copy(shot, os.path.join(FINAL, f"shot_{name}{ext}"))
    log({"name": name, "rep": rep, "started_at": started, "cpu_load_5s_before_pct": load, "waited_s": waited,
         "under_load": under, "rc": rc, "ok": ok, "elapsed_s": round(time.time() - t0, 1)})


reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
only = None
for a in sys.argv[2:]:
    if a.startswith("only="):
        only = set(a[5:].split(","))
start = int(os.environ.get("RUN_ALL_REP_START", 1))  # やり直し用: この回の番号から始める
for rep in range(start, start + reps):
    for name, spec in C.items():
        if only is None or name in only:
            run_one(name, spec, rep)
for name, spec in ONCE.items():
    if only is None or name in only:
        run_one(name, spec, 1)
log({"done": True, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
