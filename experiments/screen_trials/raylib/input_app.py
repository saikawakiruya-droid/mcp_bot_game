# raylib(pyray): キー(→)とクリックを受ける試作。入力は毎フレーム問い合わせる形(is_key_pressed など)。
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
import pyray as rl
from common import *
from inputlog import InputLog

rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)
rl.init_window(W, H, "input-raylib")
cols = [rl.Color(*c, 255) for c in COLORS]
bg, yel, wht = rl.Color(*BG, 255), rl.Color(255, 220, 0, 255), rl.Color(255, 255, 255, 255)
w, log = World(1000), InputLog("raylib")
while not log.done():
    # end_drawing の中でイベントが集められ、次のフレームの頭で問い合わせる
    if rl.is_key_pressed(rl.KeyboardKey.KEY_RIGHT):
        log.got("key")
    if rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT):
        p = rl.get_mouse_position()
        log.got("click", [p.x, p.y])
    w.step()
    rl.begin_drawing()
    rl.clear_background(bg)
    for x, y, t in zip(w.x, w.y, w.team):
        rl.draw_rectangle(int(x), int(y), UNIT, UNIT, cols[t])
    cx, cy = log.cursor
    rl.draw_rectangle_lines_ex(rl.Rectangle(cx * CELL, cy * CELL, CELL, CELL), 3, yel)
    if log.selected:
        rl.draw_rectangle_lines_ex(rl.Rectangle(log.selected[0] * CELL, log.selected[1] * CELL, CELL, CELL), 3, wht)
    rl.draw_text(f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks {sum(e['kind'] == 'click' for e in log.ev)}",
                 8, 8, 20, wht)
    rl.end_drawing()
    log.presented()
log.save()
rl.close_window()
