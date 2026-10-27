"""common/common.py から World と定数だけを写したもの(pygbag の中で使う)。"""
import random
W, H = 800, 600
CELL = 20
GRID_W, GRID_H = W // CELL, H // CELL
UNIT = 6
COLORS = [(220, 60, 60), (60, 110, 230)]
BG = (20, 20, 28)
GRID = (50, 50, 64)


class World:
    def __init__(self, n, seed=1):
        rng = random.Random(seed)
        self.n = n
        self.tick = 0
        self.x = [rng.uniform(0, W - UNIT) for _ in range(n)]
        self.y = [rng.uniform(0, H - UNIT) for _ in range(n)]
        self.vx = [rng.uniform(-2, 2) for _ in range(n)]
        self.vy = [rng.uniform(-2, 2) for _ in range(n)]
        self.team = [i % 2 for i in range(n)]

    def step(self):
        x, y, vx, vy = self.x, self.y, self.vx, self.vy
        mx, my = W - UNIT, H - UNIT
        for i in range(self.n):
            nx = x[i] + vx[i]
            if nx < 0 or nx > mx:
                vx[i] = -vx[i]
                nx = x[i] + vx[i]
            ny = y[i] + vy[i]
            if ny < 0 or ny > my:
                vy[i] = -vy[i]
                ny = y[i] + vy[i]
            x[i] = nx
            y[i] = ny
        self.tick += 1

    def counts(self):
        # 陣営ごとの数(毎フレーム数え直す)
        red = blue = 0
        for i in range(self.n):
            if self.team[i] == 0:
                red += 1
            else:
                blue += 1
        return red, blue

    def hud(self):
        r, b = self.counts()
        return f"tick {self.tick}  red {r}  blue {b}  N {self.n}"

    def to_state(self):
        r, b = self.counts()
        return {
            "tick": self.tick,
            "counts": [r, b],
            "units": [[round(self.x[i], 1), round(self.y[i], 1), self.team[i]] for i in range(self.n)],
        }


