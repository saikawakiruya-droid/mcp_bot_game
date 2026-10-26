# Arcade: キー(→)とクリックを受ける試作。y 軸は下から上。
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
import arcade
from common import *
from inputlog import InputLog

w, log = World(1000), InputLog("arcade")


class Win(arcade.Window):
    def on_key_press(self, symbol, mod):
        if symbol == arcade.key.RIGHT:
            log.got("key")

    def on_mouse_press(self, x, y, button, mod):
        if button == arcade.MOUSE_BUTTON_LEFT:
            log.got("click", [x, H - y])


win = Win(W, H, "input-arcade", vsync=False)
win.background_color = (*BG, 255)
sprites = arcade.SpriteList()
for t in w.team:
    sprites.append(arcade.SpriteSolidColor(UNIT, UNIT, color=(*COLORS[t], 255)))
text = arcade.Text("", 8, H - 8, (255, 255, 255, 255), 14, anchor_y="top")
while not log.done():
    win.dispatch_events()
    w.step()
    for s, x, y in zip(sprites, w.x, w.y):
        s.position = (x + UNIT / 2, H - y - UNIT / 2)
    text.text = f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks {sum(e['kind'] == 'click' for e in log.ev)}"
    win.clear()
    sprites.draw()
    cx, cy = log.cursor
    arcade.draw_lbwh_rectangle_outline(cx * CELL, H - CELL - cy * CELL, CELL, CELL, (255, 220, 0, 255), 3)
    if log.selected:
        arcade.draw_lbwh_rectangle_outline(log.selected[0] * CELL, H - CELL - log.selected[1] * CELL, CELL, CELL,
                                           (255, 255, 255, 255), 3)
    text.draw()
    win.flip()
    log.presented()
log.save({"version": arcade.version.VERSION})
win.close()
