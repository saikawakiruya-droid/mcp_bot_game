# pygbag: キー(→)とクリックを受ける試作(ブラウザの中の pygame-ce)。時刻は time.time()(ブラウザの Date.now 相当)。
import asyncio
import json
import time

import platform
import pygame

from world import BG, CELL, COLORS, H, UNIT, W, World


async def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    font = pygame.font.Font(None, 28)
    w = World(1000)
    ev, pending, cursor, selected = [], [], [0, 15], None
    t_end = time.time() + 45
    while len(ev) < 40 and time.time() < t_end:
        for e in pygame.event.get():
            r = None
            if e.type == pygame.KEYDOWN and e.key == pygame.K_RIGHT:
                r = {"kind": "key", "t_recv_wall": time.time(), "detail": None}
                cursor[0] = (cursor[0] + 1) % 40
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                r = {"kind": "click", "t_recv_wall": time.time(), "detail": list(e.pos)}
                selected = [e.pos[0] // CELL, e.pos[1] // CELL]
            if r:
                ev.append(r)
                pending.append(r)
        w.step()
        screen.fill(BG)
        for x, y, t in zip(w.x, w.y, w.team):
            screen.fill(COLORS[t], (x, y, UNIT, UNIT))
        pygame.draw.rect(screen, (255, 220, 0), (cursor[0] * CELL, cursor[1] * CELL, CELL, CELL), 3)
        if selected:
            pygame.draw.rect(screen, (255, 255, 255), (selected[0] * CELL, selected[1] * CELL, CELL, CELL), 3)
        screen.blit(font.render(f"keys {sum(e['kind'] == 'key' for e in ev)}  clicks {sum(e['kind'] == 'click' for e in ev)}",
                                True, (255, 255, 255)), (8, 8))
        pygame.display.flip()
        await asyncio.sleep(0)  # ここでブラウザがこのフレームを出す
        if pending:
            t = time.time()
            for r in pending:
                r["t_present_wall"] = t
            pending = []
    platform.window.eval("fetch('/result',{method:'POST',body:" + json.dumps(json.dumps({"rows": [], "events": ev})) + "})")


asyncio.run(main())
