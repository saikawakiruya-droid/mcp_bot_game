# Ursina: キー(→)とクリックを受ける試作。Ursina は input(key) という名前の関数を置くと呼ばれる。
# ユニットは N=1000 を Entity 1 個ずつだと重い(1 フレーム約 48 ms)ので、ここでは 100 個にした。
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
from panda3d.core import loadPrcFileData

loadPrcFileData("", "sync-video false\nwindow-title input-ursina")
from ursina import *
from common import *
from inputlog import InputLog

app = Ursina(size=(W, H), vsync=False, development_mode=False, title="input-ursina")
window.title = "input-ursina"
window.color = color.rgb32(*BG)
S = 1 / H
w, log = World(100), InputLog("ursina")
ents = [Entity(parent=camera.ui, model="quad", scale=UNIT * S, color=color.rgb32(*COLORS[t])) for t in w.team]
cur = Entity(parent=camera.ui, model=Quad(mode="line", thickness=3), scale=CELL * S, color=color.yellow)
sel = Entity(parent=camera.ui, model=Quad(mode="line", thickness=3), scale=CELL * S, color=color.white, enabled=False)
hud = Text("", position=window.top_left + Vec2(0.01, -0.01))


def to_ui(px, py):  # 画素(左上が原点)→ camera.ui の座標
    return ((px - W / 2) * S, (H / 2 - py) * S)


def input(key):
    if key == "right arrow":
        log.got("key")
    elif key == "left mouse down":
        mx, my = mouse.position[0], mouse.position[1]  # camera.ui の座標
        log.got("click", [mx / S + W / 2, H / 2 - my / S])


while not log.done():
    w.step()
    for e, x, y in zip(ents, w.x, w.y):
        e.position = to_ui(x + UNIT / 2, y + UNIT / 2)
    cur.position = to_ui(log.cursor[0] * CELL + CELL / 2, log.cursor[1] * CELL + CELL / 2)
    if log.selected:
        sel.enabled = True
        sel.position = to_ui(log.selected[0] * CELL + CELL / 2, log.selected[1] * CELL + CELL / 2)
    hud.text = f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks {sum(e['kind'] == 'click' for e in log.ev)}"
    app.step()
    log.presented()
log.save({"units": 100})
sys.stdout.flush()
os._exit(0)
