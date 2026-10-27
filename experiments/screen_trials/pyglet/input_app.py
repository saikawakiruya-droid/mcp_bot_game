# pyglet: キー(→)とクリックを受ける試作。y 軸は下から上なので、クリック位置は上下を反転して記録する。
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
import pyglet
from pyglet import shapes
from pyglet.window import key, mouse
from common import *
from inputlog import InputLog

win = pyglet.window.Window(W, H, caption="input-pyglet", vsync=False)
batch = pyglet.graphics.Batch()
w, log = World(1000), InputLog("pyglet")
rects = [shapes.Rectangle(0, 0, UNIT, UNIT, color=COLORS[t], batch=batch) for t in w.team]
cur = shapes.Box(0, 0, CELL, CELL, thickness=3, color=(255, 220, 0), batch=batch)
sel = shapes.Box(-100, -100, CELL, CELL, thickness=3, color=(255, 255, 255), batch=batch)
label = pyglet.text.Label("", x=8, y=H - 8, anchor_y="top", font_size=14, batch=batch)


@win.event
def on_key_press(symbol, mod):
    if symbol == key.RIGHT:
        log.got("key")


@win.event
def on_mouse_press(x, y, button, mod):
    if button == mouse.LEFT:
        log.got("click", [x, H - y])


pyglet.gl.glClearColor(BG[0] / 255, BG[1] / 255, BG[2] / 255, 1)
while not log.done():
    win.dispatch_events()
    w.step()
    for r, x, y in zip(rects, w.x, w.y):
        r.position = (x, H - UNIT - y)
    cur.position = (log.cursor[0] * CELL, H - CELL - log.cursor[1] * CELL)
    if log.selected:
        sel.position = (log.selected[0] * CELL, H - CELL - log.selected[1] * CELL)
    label.text = f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks {sum(e['kind'] == 'click' for e in log.ev)}"
    win.clear()
    batch.draw()
    win.flip()
    log.presented()
log.save({"version": pyglet.version})
win.close()
