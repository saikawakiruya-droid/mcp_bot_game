"""試作の行数を数える(空行とコメントだけの行は除く)。 python loc.py"""
import os
FILES = {
    "pygame-ce / pygame": ["pygame_ce/bench.py"],
    "pyglet": ["pyglet/bench.py"],
    "Arcade": ["arcade313/bench.py"],
    "raylib (pyray)": ["raylib/bench.py"],
    "Pyxel": ["pyxel/bench.py"],
    "Ursina": ["ursina/bench.py"],
    "Panda3D (まとめ描き)": ["panda3d/bench.py"],
    "Rich": ["textual/bench_rich.py", "textual/board_text.py"],
    "Textual (Static)": ["textual/bench_textual.py", "textual/board_text.py"],
    "Textual (Line API)": ["textual/bench_textual_line.py"],
    "Canvas (素の HTML/JS)": ["web_canvas/index.html"],
    "PixiJS": ["web_npm/pixi.html"],
    "Phaser": ["web_npm/phaser.html"],
    "pygbag": ["pygbag/app/main.py"],
    "NiceGUI": ["nicegui/bench.py"],
    "Streamlit": ["streamlit/app.py", "streamlit/run.py"],
    "(共通) common.py + engine.py": ["common/common.py", "common/engine.py"],
    "(共通) ブラウザ用 bench.js + runner.py + errlog.js": ["web_common/bench.js", "web_common/runner.py", "web_common/errlog.js"],
}


def count(path):
    n = 0
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        if not s or s.startswith(("#", "//", "<!--")):
            continue
        n += 1
    return n


for k, fs in FILES.items():
    print(f"{k}\t{sum(count(os.path.join(os.path.dirname(__file__), f)) for f in fs)}\t{' + '.join(fs)}")
