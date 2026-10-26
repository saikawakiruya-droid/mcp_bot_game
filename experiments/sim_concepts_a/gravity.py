"""案7 重力の井戸 の最小シミュレーター。

資料にはルールが数行しかないため、数値はすべてこちらで決めた(報告書に記載):
- 場: 半径 6 の円。格子点は x,y = -6..6(列 A..M, 行 1..13、G7 が中心)。井戸は円内の格子点(中心を除く)。
- 粒子: 中心から速さ 0.1/ステップ、向きは毎ラウンド乱数(一様)。200 ステップ。円の外に出た時点の角度で判定。
  赤のゴール = 左の弧(角度 180°±45°)、青のゴール = 右の弧(0°±45°)。上下の弧・200ステップ内に出ないものは無得点。
- 引力: a = G*強さ*d/(|d|^2+eps^2)^1.5, G=0.02, eps=0.7(近づきすぎの発散を防ぐ軟化)。
- 井戸はラウンドごとに残り続ける(累積)。同じ点に両者が置いたら、両方置く(強さが足される)。
- 粒子の向きは置く前には分からない。ボットは 16 本の等間隔の向きで期待値を見積もる。
"""
import math
import random
import sys
import time
import json
import common as C

R = 6.0
G = 0.02
EPS2 = 0.49
V0 = 0.1
STEPS = 200
NPART = 20
POINTS = [(x, y) for x in range(-6, 7) for y in range(-6, 7) if x * x + y * y <= 36 and (x, y) != (0, 0)]
NULL = ("x",)


def simulate(wells, angles):
    left = right = 0
    R2 = R * R
    ws = [(wx, wy, G * s) for (wx, wy, s) in wells]
    for th in angles:
        x = y = 0.0
        vx = V0 * math.cos(th)
        vy = V0 * math.sin(th)
        for _ in range(STEPS):
            ax = ay = 0.0
            for wx, wy, gs in ws:
                dx = wx - x
                dy = wy - y
                d2 = dx * dx + dy * dy + EPS2
                f = gs / (d2 * math.sqrt(d2))
                ax += f * dx
                ay += f * dy
            vx += ax
            vy += ay
            x += vx
            y += vy
            if x * x + y * y > R2:
                if x < 0 and abs(y) < -x:   # 左の弧 (|角度-180°|<45°)
                    left += 1
                elif x > 0 and abs(y) < x:
                    right += 1
                break
    return left, right


class Gravity:
    def __init__(self, rounds=8, mirror_particles=False, budget=None, est_dirs=16, ncand=30):
        self.rounds = rounds
        self.mirror = mirror_particles  # 修正案: 粒子を左右対称の組で放つ
        self.budget = budget            # 修正案: 強さの総量の上限
        self.est = [2 * math.pi * (k + 0.5) / est_dirs for k in range(est_dirs)]
        self.ncand = ncand
        self.NULL = NULL

    def init(self, seed):
        # 状態: (井戸の列, ラウンド, シード, 残り予算)
        b = self.budget if self.budget else 10 ** 6
        return (tuple(), 0, seed, (b, b))

    def angles(self, seed, rnd):
        rng = random.Random(seed * 1000 + rnd)
        if self.mirror:
            h = [rng.random() * 2 * math.pi for _ in range(NPART // 2)]
            return h + [math.pi - a for a in h]
        return [rng.random() * 2 * math.pi for _ in range(NPART)]

    def moves(self, s, p):
        bud = s[3][p]
        return [(x, y, k) for (x, y) in POINTS for k in (1, 2, 3) if k <= bud]

    def _apply(self, s, m0, m1):
        wells, rnd, seed, bud = s
        w = list(wells)
        bud = list(bud)
        for p, m in ((0, m0), (1, m1)):
            if m != NULL:
                w.append(m)
                bud[p] -= m[2]
        return tuple(w), rnd, seed, tuple(bud)

    def step(self, s, m0, m1, angles=None):
        wells, rnd, seed, bud = self._apply(s, m0, m1)
        ang = angles if angles is not None else self.angles(seed, rnd)
        left, right = simulate(wells, ang)
        coll = m0 != NULL and m1 != NULL and m0[:2] == m1[:2]
        info = {"collision": coll, "str": (m0[2] if m0 != NULL else 0, m1[2] if m1 != NULL else 0)}
        return (wells, rnd + 1, seed, bud), left, right, info


class Estimator:
    """ボットが使う見積もり用のゲーム: 粒子の向きを等間隔の 16 本に置き換え、候補手を間引く。"""
    def __init__(self, g, rng):
        self.g = g
        self.rng = rng
        self.NULL = NULL
        self.rounds = g.rounds
        self._cand = {}

    def moves(self, s, p):
        key = (s[1], p)
        if key not in self._cand:
            ms = self.g.moves(s, p)
            pts = self.rng.sample(POINTS, min(self.g.ncand, len(POINTS)))
            self._cand[key] = [m for m in ms if (m[0], m[1]) in set(pts)]
        return list(self._cand[key])

    def step(self, s, m0, m1):
        return self.g.step(s, m0, m1, angles=self.g.est)


def wrap(botf):
    def bot(g, s, p, rng, ctx):
        if botf is C.bot_random:
            return rng.choice(g.moves(s, p))
        return botf(Estimator(g, rng), s, p, rng, ctx)
    return bot


def bot_strong_near(g, s, p, rng, ctx):
    """定石の候補: 自分のゴール側の弧の手前(x=∓3, y=0)に強さ3を置き続ける(その点が埋まっていても重ねる)。"""
    x = -3 if p == 0 else 3
    return (x, rng.choice((-1, 0, 1)), min(3, s[3][p]))


BOTS = {
    "random": wrap(C.bot_random),
    "greedy": wrap(C.bot_greedy),
    "spoil": wrap(C.bot_spoil),
    "diff": wrap(C.bot_diff),
    "look": wrap(C.make_look(6)),
    "mixed": wrap(C.make_mixed(6, 300)),
    "fixed3": bot_strong_near,
}
VARIANTS = {"base": {}, "mirror": {"mirror_particles": True}, "mirror_budget": {"mirror_particles": True, "budget": 12}}


def worker(task):
    var, an, bn, seed, aside = task
    g = Gravity(**VARIANTS[var])
    bots = (BOTS[an], BOTS[bn]) if aside == 0 else (BOTS[bn], BOTS[an])
    rec = C.play(g, bots, seed, record_moves=False)
    return (an, bn, aside, rec)


def main():
    var = sys.argv[1]
    nseed = int(sys.argv[2])
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(BOTS)
    tasks = []
    for i, a in enumerate(names):
        for b in names[i:]:
            for s in range(nseed):
                for aside in (0, 1):
                    tasks.append((var, a, b, 1000 + s, aside))
    t0 = time.time()
    res = C.run_tournament(worker, tasks)
    json.dump(res, open("out_gravity_%s.json" % var, "w"))
    print("elapsed", time.time() - t0, len(res))


if __name__ == "__main__":
    main()
