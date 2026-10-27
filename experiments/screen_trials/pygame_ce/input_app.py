# pygame-ce / pygame: キー(→)とクリックを受ける試作。 python input_app.py [名前]
# N=1000 のユニットを動かしながら、→ キーで黄色の枠が右へ進み、クリックしたマスが白い枠になる。
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
name = sys.argv[1] if len(sys.argv) > 1 else "pygame_ce"
import pygame
from common import *
from inputlog import InputLog

pygame.init()
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption(f"input-{name}")
font = pygame.font.Font(None, 28)
w, log = World(1000), InputLog(name)
while not log.done():
    for e in pygame.event.get():
        if e.type == pygame.KEYDOWN and e.key == pygame.K_RIGHT:
            log.got("key")
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            log.got("click", list(e.pos))
    w.step()
    screen.fill(BG)
    for x, y, t in zip(w.x, w.y, w.team):
        screen.fill(COLORS[t], (x, y, UNIT, UNIT))
    cx, cy = log.cursor
    pygame.draw.rect(screen, (255, 220, 0), (cx * CELL, cy * CELL, CELL, CELL), 3)
    if log.selected:
        pygame.draw.rect(screen, (255, 255, 255), (log.selected[0] * CELL, log.selected[1] * CELL, CELL, CELL), 3)
    screen.blit(font.render(f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks {sum(e['kind'] == 'click' for e in log.ev)}",
                            True, (255, 255, 255)), (8, 8))
    pygame.display.flip()
    log.presented()
log.save({"version": pygame.version.ver})
pygame.quit()
