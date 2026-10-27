"""入力の試験をまとめて動かし、遅れを集計する(標準ライブラリだけ)。 python run_input.py [名前,名前...]
各候補: アプリ(またはブラウザのページ)を起動 → inject.py が → キー 20 回・クリック 20 回を 150 ms おきに送る →
アプリが受けた時刻・その変化を描いた画面を出した時刻を記録 → 送った時刻と順番で突き合わせる。
結果: results/input_<名前>.json(生の記録)と results/input_summary.json(集計)。"""
import json
import os
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.dirname(HERE)
R = os.path.join(T, "results")
sys.path.insert(0, os.path.join(T, "common"))
os.environ["BENCH_NO_LOAD"] = "1"
from common import cpu_load  # noqa: E402

BASEPY = sys.executable
CNC = 0x00000010


def v(name):
    return os.path.join(T, name, "venv", "Scripts", "python.exe")


def web(root, page, name):
    return dict(cmd=[BASEPY, "-I", os.path.join(T, "web_common", "runner_input.py"), root, page, f"input_app_{name}",
                     "--timeout", "90"], cwd=T, clock="wall")


SPECS = {
    "pygame_ce": dict(cmd=[v("pygame_ce"), "input_app.py", "pygame_ce"], cwd=os.path.join(T, "pygame_ce"), clock="perf"),
    "pygame": dict(cmd=[v("pygame313"), "input_app.py", "pygame"], cwd=os.path.join(T, "pygame_ce"), clock="perf"),
    "pyglet": dict(cmd=[v("pyglet"), "input_app.py"], cwd=os.path.join(T, "pyglet"), clock="perf"),
    "arcade": dict(cmd=[v("arcade313"), "input_app.py"], cwd=os.path.join(T, "arcade313"), clock="perf"),
    "raylib": dict(cmd=[v("raylib"), "input_app.py"], cwd=os.path.join(T, "raylib"), clock="perf"),
    "pyxel": dict(cmd=[v("pyxel"), "input_app.py"], cwd=os.path.join(T, "pyxel"), clock="perf"),
    "ursina": dict(cmd=[v("ursina"), "input_app.py"], cwd=os.path.join(T, "ursina"), clock="perf"),
    "textual": dict(cmd=["cmd", "/c", os.path.join(T, "textual", "terminal_input.cmd")], cwd=os.path.join(T, "textual"),
                    clock="perf", console=True),
    "canvas": web("web_canvas", "input.html", "canvas"),
    "pixi": web("web_npm", "pixi_input.html", "pixi"),
    "phaser": web("web_npm", "phaser_input.html", "phaser"),
    "pygbag": web(os.path.join("pygbag", "app_input", "build", "web"), "index.html", "pygbag"),
    "nicegui": dict(cmd=[v("nicegui"), "input_app.py"], cwd=os.path.join(T, "nicegui"), clock="wall"),
}


def stats(a):
    a = [x * 1000 for x in a if x is not None]
    if not a:
        return None
    s = sorted(a)
    return {"n": len(a), "mean_ms": round(statistics.mean(a), 1), "median_ms": round(statistics.median(a), 1),
            "p95_ms": round(s[max(0, int(len(s) * 0.95) - 1)], 1), "max_ms": round(s[-1], 1)}


def analyze(name, clock):
    inj = json.load(open(os.path.join(R, f"input_inject_{name}.json"), encoding="utf-8"))
    app_path = os.path.join(R, f"input_app_{name}.json")
    if not os.path.exists(app_path):
        return {"name": name, "error": "アプリ側の記録なし", "inject_aborted": inj.get("aborted"), "sent": len(inj["events"])}
    app = json.load(open(app_path, encoding="utf-8"))
    inj["focus"] = inj.get("focus")
    out = {"name": name, "sent": len(inj["events"]), "inject_aborted": inj.get("aborted"), "clock": clock,
           "skipped_clicks": len(inj.get("skipped_clicks", [])), "focus": inj.get("focus")}
    for kind in ("key", "click"):
        s = [e for e in inj["events"] if e["kind"] == kind]
        g = [e for e in app["events"] if e["kind"] == kind]
        tk_s = "t_perf" if clock == "perf" else "t_wall"
        tk_r = "t_recv" if clock == "perf" else "t_recv_wall"
        tk_p = "t_present" if clock == "perf" else "t_present_wall"
        # 受けた各入力を、それより前に送った同じ種類の入力のうち一番近いものと組にする
        # (最初の数回が届かなかったとき、順番どおりに組むとずれるため)
        pairs = []
        for b in g:
            tr = b.get(tk_r)
            prev = [a for a in s if tr is not None and a[tk_s] <= tr]
            if prev:
                pairs.append((prev[-1], b))
        out[kind] = {"sent": len(s), "received": len(g),
                     "to_receive": stats([b.get(tk_r) - a[tk_s] if b.get(tk_r) else None for a, b in pairs]),
                     "to_screen": stats([b.get(tk_p) - a[tk_s] if b.get(tk_p) else None for a, b in pairs])}
        if any("t_event_wall" in b for b in g):
            out[kind]["to_browser_event"] = stats([b["t_event_wall"] - a["t_wall"] if b.get("t_event_wall") else None for a, b in pairs])
    return out


if len(sys.argv) > 1 and sys.argv[1] == "reanalyze":  # 保存済みの記録から集計だけやり直す
    summary_path = os.path.join(R, "input_summary.json")
    old = json.load(open(summary_path, encoding="utf-8"))
    for name, prev in old.items():
        res = analyze(name, SPECS[name]["clock"])
        res.update({k: prev.get(k) for k in ("started_at", "cpu_load_3s_before_pct", "injector")})
        old[name] = res
    json.dump(old, open(summary_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(0)
names = sys.argv[1].split(",") if len(sys.argv) > 1 else list(SPECS)
summary_path = os.path.join(R, "input_summary.json")
summary = json.load(open(summary_path, encoding="utf-8")) if os.path.exists(summary_path) else {}
for name in names:
    spec = SPECS[name]
    for p in (f"input_inject_{name}.json", f"input_app_{name}.json"):
        if os.path.exists(os.path.join(R, p)):
            os.remove(os.path.join(R, p))
    load = cpu_load(3)
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    app = subprocess.Popen(spec["cmd"], cwd=spec["cwd"], creationflags=CNC if spec.get("console") else 0,
                           stdout=None if spec.get("console") else subprocess.DEVNULL,
                           stderr=None if spec.get("console") else open(os.path.join(T, "logs", f"input_{name}.err.txt"), "w"))
    inj = subprocess.run([BASEPY, "-I", os.path.join(HERE, "inject.py"), f"input-{name}",
                          os.path.join(R, f"input_inject_{name}.json"), "wait_s=60"], capture_output=True, text=True)
    try:
        app.wait(timeout=120)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/PID", str(app.pid), "/T", "/F"], capture_output=True)
    res = analyze(name, spec["clock"])
    res.update(started_at=started, cpu_load_3s_before_pct=load, injector=inj.stdout.strip())
    summary[name] = res
    json.dump(summary, open(summary_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False), flush=True)
