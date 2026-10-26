"""本計測の結果を表にする。 python summarize.py > results/summary.md
- 性能: 各回(300 フレームの平均)の値を 3 回分集め、中央値と最小〜最大を出す
- 各回の開始時刻と、直前 5 秒の CPU 使用率(logs/run_all.jsonl)を添える
"""
import glob
import json
import os
import re
import statistics

T = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(T, "results", "final")
runs = [json.loads(l) for l in open(os.path.join(T, "logs", "run_all.jsonl"), encoding="utf-8") if '"name"' in l]
runinfo = {(r["name"], r["rep"]): r for r in runs}

ORDER = ["pygame_ce_window", "pygame_ce_headless", "pygame_window", "pygame_headless", "pyglet_window", "pyglet_hidden",
         "arcade_window", "arcade_hidden", "raylib_window", "raylib_hidden", "pyxel_window", "pyxel_headless",
         "ursina_window", "ursina_offscreen", "panda3d_window", "panda3d_offscreen", "rich_offscreen", "textual_headless",
         "textual_line_headless", "canvas_window", "canvas_headless", "pixi_window", "pixi_headless", "phaser_window",
         "phaser_headless", "pygbag_window", "pygbag_headless"]


def load(name):
    out = {}
    for p in sorted(glob.glob(os.path.join(F, f"{name}__r*.json"))):
        rep = int(re.search(r"__r(\d+)\.json$", p).group(1))
        out[rep] = json.load(open(p, encoding="utf-8"))
    return out


def fmt(vals, nd=2):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "—"
    m = statistics.median(vals)
    return f"{m:.{nd}f}" if len(vals) == 1 else f"{m:.{nd}f} ({min(vals):.{nd}f}–{max(vals):.{nd}f})"


print("## 描画性能(本計測)\n")
print("値は「1 フレームの時間 ms」。各回 = 30 フレーム捨てたあと 300 フレームの平均。3 回の中央値(最小–最大)。")
print("frame = 状態更新 + 描画(画面への反映を含む)。draw = 描画だけ。ブラウザ候補の frame は requestAnimationFrame の間隔"
      "(60fps の上限を外したとき)、draw は JS 側の時間。\n")
print("| 候補・方式 | N | frame ms | draw ms | update ms | 回数 | 負荷あり |")
print("|---|---:|---:|---:|---:|---:|---|")
for name in ORDER:
    reps = load(name)
    if not reps:
        print(f"| {name} | — | 結果なし | | | 0 | |")
        continue
    ns = [r["n"] for r in next(iter(reps.values()))["rows"]]
    under = [rep for rep in reps if runinfo.get((name, rep), {}).get("under_load")]
    for n in ns:
        rows = [next((r for r in d["rows"] if r["n"] == n), {}) for d in reps.values()]
        print(f"| {name} | {n} | {fmt([r.get('frame_ms') for r in rows])} | {fmt([r.get('draw_ms') for r in rows])} | "
              f"{fmt([r.get('update_ms') for r in rows], 3)} | {len(rows)} | {','.join(f'r{u}' for u in under) or 'なし'} |")

print("\n## Web(サーバーから押し出す型)\n")
for name in ["nicegui_window", "nicegui_headless", "streamlit_window", "streamlit_headless"]:
    reps = load(name)
    for rep, d in reps.items():
        ri = runinfo.get((name, rep), {})
        print(f"- {name} r{rep}({ri.get('started_at')}, 直前 CPU {ri.get('cpu_load_5s_before_pct')}%)")
        for r in d["rows"]:
            print(f"  - {json.dumps(r, ensure_ascii=False)}")
        if "browser" in d:
            print(f"  - ブラウザ側: {json.dumps(d['browser'], ensure_ascii=False)}")
        if "browser_image_changes" in d:
            print(f"  - ブラウザ側の画像差し替え(累計): {json.dumps(d['browser_image_changes'], ensure_ascii=False)}")

print("\n## 状態の受け渡し(N=1000、エンジン 60Hz × 300 tick)・実際の端末\n")
for name in ["pygame_ce_handoff", "pygame_handoff", "pyglet_handoff", "arcade_handoff", "raylib_handoff", "pyxel_handoff",
             "ursina_handoff", "rich_handoff", "textual_handoff", "textual_line_handoff", "canvas_handoff", "pixi_handoff",
             "phaser_handoff", "pygbag_handoff", "rich_terminal", "textual_line_terminal"]:
    reps = load(name)
    ri = runinfo.get((name, 1), {})
    if not reps:
        print(f"- {name}: 結果なし({ri.get('rc')})")
        continue
    d = reps[1]
    print(f"- {name}({ri.get('started_at')}, 直前 CPU {ri.get('cpu_load_5s_before_pct')}%): "
          + "; ".join(json.dumps({k: v for k, v in r.items() if k != 'note'}, ensure_ascii=False) for r in d["rows"])
          + (f"; server={d['server_stream']}" if d.get("server_stream") else ""))

print("\n## 各回の時刻と負荷\n")
print("| 結果名 | 回 | 開始 | 直前5秒のCPU% | 待った秒 | 負荷あり | 終了コード | 所要秒 |")
print("|---|---:|---|---:|---:|---|---|---:|")
for r in runs:
    print(f"| {r['name']} | {r['rep']} | {r['started_at']} | {r['cpu_load_5s_before_pct']} | {r['waited_s']} | "
          f"{'はい' if r['under_load'] else ''} | {r['rc']} | {r['elapsed_s']} |")
