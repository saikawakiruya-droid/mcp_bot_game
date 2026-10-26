# pygbag の試作: pygame-ce のコードをブラウザ(WebAssembly)で動かす。
# pygbag の決まり: メインループを async にし、毎フレーム await asyncio.sleep(0) でブラウザに制御を返す。
# 結果は JS の fetch で runner の /result へ送る。モードは URL の ?mode=bench|handoff。
import asyncio
import json
import time

import pygame
import platform

from world import CELL, COLORS, BG, GRID, H, UNIT, W, World

WARMUP, FRAMES, NS = 30, 300, [100, 1000, 10000]


def js(code):
    platform.window.eval(code)


def post(obj):
    js("fetch('/result',{method:'POST',body:JSON.stringify(Object.assign(JSON.parse(" + json.dumps(json.dumps(obj))
       + "),{snapshot:window.__snap||null}))})")


async def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    font = pygame.font.Font(None, 28)
    board = pygame.Surface((W, H))
    board.fill(BG)
    for gx in range(0, W, CELL):
        pygame.draw.line(board, GRID, (gx, 0), (gx, H))
    for gy in range(0, H, CELL):
        pygame.draw.line(board, GRID, (0, gy), (W, gy))

    def draw(units, hud):
        pygame.event.pump()
        screen.blit(board, (0, 0))
        fill = screen.fill
        for x, y, t in units:
            fill(COLORS[t], (x, y, UNIT, UNIT))
        screen.blit(font.render(hud, True, (255, 255, 255)), (8, 8))
        pygame.display.flip()

    q = str(platform.window.location.search)
    rows = []
    if "mode=handoff" not in q:
        for n in NS:
            w = World(n)
            upd, drw, gap = [], [], []
            prev = None
            for i in range(WARMUP + FRAMES):
                t0 = time.perf_counter()
                w.step()
                t1 = time.perf_counter()
                draw(zip(w.x, w.y, w.team), w.hud())
                t2 = time.perf_counter()
                await asyncio.sleep(0)  # ここでブラウザが 1 フレーム進む
                t3 = time.perf_counter()
                if i >= WARMUP:
                    upd.append(t1 - t0); drw.append(t2 - t1)
                    if prev is not None:
                        gap.append(t3 - prev)
                prev = t3
            m = lambda a: round(sum(a) / len(a) * 1000, 3)
            p95 = lambda a: round(sorted(a)[int(len(a) * 0.95) - 1] * 1000, 3)
            rows.append({"name": "pygbag", "n": n, "frames": FRAMES, "warmup": WARMUP, "update_ms": m(upd), "draw_ms": m(drw),
                         "draw_p95_ms": p95(drw), "frame_ms": m(gap), "fps": round(1000 / m(gap), 1),
                         "note": "frame_ms = await asyncio.sleep(0) から次に戻るまでの間隔(ブラウザの 1 フレーム)"})
            if n == 1000:
                js("window.__snap=document.querySelector('canvas').toDataURL('image/png')")
        post({"rows": rows, "userAgent": str(platform.window.navigator.userAgent)})
    else:
        # 状態の受け渡し: JS の EventSource で受けた最新の JSON を、Python 側で毎フレーム読む
        js("window.__n=0;window.__last=null;window.__end=false;"
           "const es=new EventSource('/stream?n=1000&ticks=300&hz=60');"
           "es.onmessage=e=>{window.__last=e.data;window.__n++;};"
           "es.addEventListener('end',()=>{window.__end=true;es.close();});")
        frames, last, dec = 0, -1, 0.0
        t0 = time.perf_counter()
        while not bool(platform.window.__end):
            raw = platform.window.__last
            if raw is not None:
                a = time.perf_counter()
                s = json.loads(str(raw))
                dec += time.perf_counter() - a
                if s["tick"] != last:
                    last = s["tick"]
                    draw(s["units"], f"tick {s['tick']}  red {s['counts'][0]}  blue {s['counts'][1]}")
                    frames += 1
            await asyncio.sleep(0)
        post({"rows": [{"n": 1000, "received": int(platform.window.__n), "rendered_frames": frames, "last_tick": last,
                        "seconds": round(time.perf_counter() - t0, 2), "decode_ms_avg": round(dec / max(1, frames) * 1000, 3)}]})


asyncio.run(main())
