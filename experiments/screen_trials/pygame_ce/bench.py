# pygame-ce / pygame 共通の試作。 python bench.py [window|headless|handoff] [名前]
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
name = sys.argv[2] if len(sys.argv) > 2 else "pygame_ce"
if mode == "headless":
    os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame
from common import *

pygame.init()
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption(name)
font = pygame.font.Font(None, 28)
board = pygame.Surface((W, H))
board.fill(BG)
for gx in range(0, W, CELL):
    pygame.draw.line(board, GRID, (gx, 0), (gx, H))
for gy in range(0, H, CELL):
    pygame.draw.line(board, GRID, (0, gy), (W, gy))


def draw(units, hud):
    for e in pygame.event.get():
        pass
    screen.blit(board, (0, 0))
    fill = screen.fill
    for x, y, t in units:
        fill(COLORS[t], (x, y, UNIT, UNIT))
    screen.blit(font.render(hud, True, (255, 255, 255)), (8, 8))
    pygame.display.flip()


rows = []
if mode in ("window", "headless"):
    for n in NS:
        w = World(n)
        b = Bench(name, n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
        if n == 1000:
            pygame.image.save(screen, os.path.join(RESULTS, f"shot_{name}_{mode}.png"))
    save(f"{name}_{mode}", rows, {"driver": pygame.display.get_driver(), "version": pygame.version.ver})
else:
    # 状態の受け渡し: 別プロセスのエンジンから JSON を受け取って描く
    n = 1000
    eng = EngineClient(n, ticks=300, hz=60)
    frames, last = 0, -1
    t0 = time.perf_counter()
    while not eng.finished():
        s = eng.latest()
        if s and s["tick"] != last:
            last = s["tick"]
            draw(s["units"], f"tick {s['tick']}  red {s['counts'][0]}  blue {s['counts'][1]}")
            frames += 1
        else:
            time.sleep(0.001)
    el = time.perf_counter() - t0
    eng.close()
    save(f"{name}_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                              "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])
pygame.quit()
