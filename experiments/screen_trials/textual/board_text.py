# 端末用: 盤面(40x30 マス、1 マス = 2 文字)を Rich の Text にする。Rich 版と Textual 版で共用。
from rich.text import Text

from common import CELL, GRID_H, GRID_W, UNIT

STY = ["bold red on grey11", "bold dodger_blue1 on grey11", "bold magenta on grey11"]  # 赤 / 青 / 両方いる
EMPTY = "grey30 on grey11"


def board_text(units, hud):
    occ = [[-1] * GRID_W for _ in range(GRID_H)]
    for x, y, t in units:
        cx, cy = int(x + UNIT / 2) // CELL, int(y + UNIT / 2) // CELL
        cur = occ[cy][cx]
        occ[cy][cx] = t if cur in (-1, t) else 2
    out = Text(hud + "\n", style="bold white")
    for row in occ:
        for v in row:
            if v < 0:
                out.append("· ", style="grey30 on grey11")
            else:
                out.append("■ ", style=STY[v])
        out.append("\n")
    return out
