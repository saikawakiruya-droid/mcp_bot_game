"""案2 水路回し の最小シミュレーター。

資料に無い点の解釈(報告書に記載):
- タイルの種類は直線・L字・T字を等確率、向きも乱数。180°対称: (x,y) と (6-x,6-y) は同じ種類で向きが180°違う。
- 中央 D4 は自分自身と対になるので、180°対称にできるのは直線だけ(L字・T字は180°回すと別の向き)。中央は直線に固定。
- 「つながる」= 隣り合う2枚のタイルの口が向かい合っているとき(両方の口が必要)。水源は左辺中央 A4 の西、右辺中央 G4 の東。
- 乱数生成器は資料に無いので Python の random.Random(seed)。
"""
import random
import sys
import time
import json
from collections import deque
import common as C

N = 7
PASS = ("x",)
NB, EB, SB, WB = 1, 2, 4, 8
DIRS = ((NB, 0, -1, SB), (EB, 1, 0, WB), (SB, 0, 1, NB), (WB, -1, 0, EB))
TYPES = (NB | SB, NB | EB, NB | EB | SB)  # 直線, L, T


def rot(m, k):
    for _ in range(k % 4):
        m = ((m << 1) | (m >> 3)) & 15
    return m


class Flow:
    def __init__(self, rounds=12, scoring="conn", protect=False, size=7, sym=True, weights=(1, 1, 1)):
        self.sym = sym          # 修正案: False なら非対称の盤(色を入れ替えた2試合で1組)
        self.weights = weights  # タイルの出やすさ(直線, L, T)
        self.rounds = rounds
        self.scoring = scoring
        self.protect = protect
        self.NULL = PASS
        self.src = (3 * N + 0, 3 * N + 6)

    def init(self, seed):
        rng = random.Random(seed)
        t = [0] * (N * N)
        if not self.sym:
            for i in range(N * N):
                t[i] = rot(rng.choices(TYPES, self.weights)[0], rng.randrange(4))
            if self.protect:
                t[self.src[0]] = WB | EB | NB
                t[self.src[1]] = rot(t[self.src[0]], 2)
            return tuple(t)
        for i in range(N * N // 2):
            ty = rng.choice(TYPES) if self.weights == (1, 1, 1) else rng.choices(TYPES, self.weights)[0]
            m = rot(ty, rng.randrange(4))
            t[i] = m
            t[N * N - 1 - i] = rot(m, 2)
        t[N * N // 2] = rot(TYPES[0], rng.randrange(2))
        if self.protect:
            # 修正案: 水源のタイルは T 字で水源側に口を向けて固定(回せない)
            t[self.src[0]] = NB | SB | WB | 0 if False else (WB | EB | NB)
            t[self.src[1]] = rot(t[self.src[0]], 2)
        return tuple(t)

    def bfs(self, t, start, need):
        if not (t[start] & need):
            return {}
        dist = {start: 0}
        q = deque([start])
        while q:
            i = q.popleft()
            x, y = i % N, i // N
            m = t[i]
            for bit, dx, dy, opp in DIRS:
                if m & bit:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < N and 0 <= ny < N:
                        j = ny * N + nx
                        if j not in dist and (t[j] & opp):
                            dist[j] = dist[i] + 1
                            q.append(j)
        return dist

    def score(self, t):
        R = self.bfs(t, self.src[0], WB)
        B = self.bfs(t, self.src[1], EB)
        merged = bool(set(R) & set(B))
        if self.scoring == "conn":
            r = sum(1 for i in R if i not in B)
            b = sum(1 for i in B if i not in R)
        else:  # dist: 近い水源の色(同距離は混ざる)
            r = sum(1 for i, d in R.items() if i not in B or B[i] > d)
            b = sum(1 for i, d in B.items() if i not in R or R[i] > d)
        return r, b, merged

    def moves(self, t, p):
        ms = [PASS]
        for i in range(N * N):
            if self.protect and i in self.src:
                continue
            ms.append(("r", i, 1))
            ms.append(("r", i, 3))
            if t[i] != TYPES[0] and t[i] != rot(TYPES[0], 1):
                ms.append(("r", i, 2))  # 直線の180°は変化しないので省く
        return ms

    def step(self, t, m0, m1):
        nt = list(t)
        coll = False
        if m0[0] == "r" and m1[0] == "r" and m0[1] == m1[1]:
            coll = True
        for m in (m0, m1):
            if m[0] == "r":
                nt[m[1]] = rot(nt[m[1]], m[2])
        nt = tuple(nt)
        r, b, merged = self.score(nt)
        return nt, r, b, {"collision": coll, "merged": merged,
                          "cancel": coll and (m0[2] + m1[2]) % 4 == 0}


def bot_copy(g, s, p, rng, ctx):
    last = ctx.get("opp_last")
    if last is not None:
        m = ("r", N * N - 1 - last[1], last[2]) if last[0] == "r" else PASS
        if m in g.moves(s, p):
            ctx["copied"] = ctx.get("copied", 0) + 1
            return m
    return LOOK(g, s, p, rng, ctx)


LOOK = C.make_look(10)
BOTS = {
    "random": C.bot_random,
    "greedy": C.bot_greedy,
    "spoil": C.bot_spoil,
    "diff": C.bot_diff,
    "look": LOOK,
    "look20": C.make_look(20),
    "mixed": C.make_mixed(10, 300),
    "copy": bot_copy,
}
VARIANTS = {
    "base": {},
    "dist": {"scoring": "dist"},
    "distp": {"scoring": "dist", "protect": True},
    "protect": {"protect": True},
    "asymdp": {"scoring": "dist", "protect": True, "sym": False},
    "asymdpT": {"scoring": "dist", "protect": True, "sym": False, "weights": (1, 1, 3)},
    "distpT": {"scoring": "dist", "protect": True, "weights": (1, 1, 3)},
}


def show(t):
    ch = {}
    # 簡易表示用の記号
    for m in range(16):
        ch[m] = "?"
    ch[NB | SB] = "│"; ch[EB | WB] = "─"
    ch[NB | EB] = "└"; ch[EB | SB] = "┌"; ch[SB | WB] = "┐"; ch[WB | NB] = "┘"
    ch[NB | EB | SB] = "├"; ch[EB | SB | WB] = "┬"; ch[SB | WB | NB] = "┤"; ch[WB | NB | EB] = "┴"
    return "\n".join("".join(ch[t[y * N + x]] for x in range(N)) for y in range(N))


def worker(task):
    var, an, bn, seed, aside = task
    g = Flow(**VARIANTS[var])
    bots = (BOTS[an], BOTS[bn]) if aside == 0 else (BOTS[bn], BOTS[an])
    rec = C.play(g, bots, seed, record_moves=True)
    rec["moves"] = [[list(m) for m in ms] for ms in rec["moves"]]
    return (an, bn, aside, rec)


def main():
    var = sys.argv[1] if len(sys.argv) > 1 else "base"
    nseed = int(sys.argv[2]) if len(sys.argv) > 2 else 150
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(BOTS)
    tasks = []
    for i, a in enumerate(names):
        for b in names[i:]:
            for s in range(nseed):
                for aside in (0, 1):
                    tasks.append((var, a, b, 1000 + s, aside))
    t0 = time.time()
    res = C.run_tournament(worker, tasks)
    with open("out_flow_%s.json" % var, "w", encoding="utf-8") as f:
        json.dump(res, f)
    print("elapsed", time.time() - t0, "games", len(res))


if __name__ == "__main__":
    main()
