# Pyxel: キー(→)とクリックを受ける試作。入力は毎フレーム問い合わせる形(btnp)。
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
import pyxel
from common import *
from inputlog import InputLog

pyxel.init(W, H, title="input-pyxel", fps=1000, display_scale=1)
pyxel.mouse(True)
w, log = World(1000), InputLog("pyxel")
while not log.done():
    if pyxel.btnp(pyxel.KEY_RIGHT):
        log.got("key")
    if pyxel.btnp(pyxel.MOUSE_BUTTON_LEFT):
        log.got("click", [pyxel.mouse_x, pyxel.mouse_y])
    w.step()
    pyxel.cls(0)
    for x, y, t in zip(w.x, w.y, w.team):
        pyxel.rect(x, y, UNIT, UNIT, (8, 12)[t])
    cx, cy = log.cursor
    pyxel.rectb(cx * CELL, cy * CELL, CELL, CELL, 10)
    if log.selected:
        pyxel.rectb(log.selected[0] * CELL, log.selected[1] * CELL, CELL, CELL, 7)
    pyxel.text(8, 8, f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks {sum(e['kind'] == 'click' for e in log.ev)}", 7)
    pyxel.flip()
    log.presented()
log.save({"version": pyxel.VERSION})
pyxel.quit()
