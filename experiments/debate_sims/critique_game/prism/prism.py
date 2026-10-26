"""案1 プリズム・ガーデン の最小シミュレーター(資料 4章のルールどおり)。"""
import math
import random
import sys
import time
import json
import common as C

N = 9
PASS = ("x",)


def mulberry32(seed):
    a = seed & 0xFFFFFFFF

    def nxt():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return nxt


class Prism:
    def __init__(self, rounds=15, rows=(1, 4, 7), lens=2, crystals=2, mirrors=1, scoring="excl",
                 lock=False, weight=None, sym=True):
        self.rounds = rounds
        self.rows = rows            # 発射行(y)
        self.lens = lens            # 保護マスの数(各発射口から)
        self.ncrys = crystals       # 初期水晶の組数(×2)
        self.nmir = mirrors         # 初期鏡の組数(×2)
        self.scoring = scoring
        self.lock = lock            # 修正案: 直前のラウンドに置いた/裏返した鏡は次のラウンドに裏返せない
        self.sym = sym              # 修正案: False なら初期配置を非対称にする(色を入れ替えた2試合で1組)
        self.weight = weight        # 修正案: ラウンド r の得点に掛ける重み(関数)
        self.NULL = PASS
        prot = set()
        for y in rows:
            for k in range(lens):
                prot.add(y * N + k)
                prot.add((N - 1 - y) * N + (N - 1 - k))
        self.prot = prot
        self.max_steps_seen = 0

    # ---- 初期配置(4.6)
    def init(self, seed):
        rnd = mulberry32(seed)
        b = ["."] * (N * N)
        if not self.sym:
            cand = [i for i in range(81) if i not in self.prot and (i // N) not in self.rows and i != 40]
            for k in range(len(cand) - 1, 0, -1):
                j = math.floor(rnd() * (k + 1))
                cand[k], cand[j] = cand[j], cand[k]
            for i in cand[:2 * self.ncrys]:
                b[i] = "#"
            for i in cand[2 * self.ncrys:2 * self.ncrys + 2 * self.nmir]:
                b[i] = "/" if rnd() < 0.5 else "\\"
            return (tuple(b), frozenset(), 0)
        cand = [i for i in range(40) if i not in self.prot and (i // N) not in self.rows]
        for k in range(len(cand) - 1, 0, -1):
            j = math.floor(rnd() * (k + 1))
            cand[k], cand[j] = cand[j], cand[k]
        p = 0
        for _ in range(self.ncrys):
            i = cand[p]; p += 1
            b[i] = "#"; b[80 - i] = "#"
        for _ in range(self.nmir):
            i = cand[p]; p += 1
            ch = "/" if rnd() < 0.5 else "\\"
            b[i] = ch; b[80 - i] = ch
        return (tuple(b), frozenset(), 0)

    # ---- 光線(4.3)
    def trace(self, b, x, y, dx, dy):
        lit = 0
        steps = 0
        seen = set()
        while 0 <= x < N and 0 <= y < N:
            steps += 1
            if steps > 4 * 81:
                raise RuntimeError("loop?")
            i = y * N + x
            c = b[i]
            if c == "#":
                break
            lit |= 1 << i
            if c == "/":
                dx, dy = -dy, -dx
            elif c == "\\":
                dx, dy = dy, dx
            x += dx
            y += dy
        if steps > self.max_steps_seen:
            self.max_steps_seen = steps
        return lit

    def light(self, b):
        R = 0
        B = 0
        for y in self.rows:
            R |= self.trace(b, 0, y, 1, 0)
            B |= self.trace(b, N - 1, N - 1 - y, -1, 0)
        return R, B

    def score(self, b):
        R, B = self.light(b)
        r = (R & ~B).bit_count()
        bl = (B & ~R).bit_count()
        return r, bl

    def moves(self, st, p):
        b, locked, _ = st
        ms = [PASS]
        for i, c in enumerate(b):
            if c == ".":
                if i not in self.prot:
                    ms.append(("p", i, "/"))
                    ms.append(("p", i, "\\"))
            elif (c == "/" or c == "\\") and i not in locked:
                ms.append(("f", i))
        return ms

    def step(self, st, m0, m1):
        b, locked, rnd = st
        nb = list(b)
        coll = False
        if m0[0] == "p" and m1[0] == "p" and m0[1] == m1[1]:
            nb[m0[1]] = "#"
            coll = True
        else:
            for m in (m0, m1):
                if m[0] == "p":
                    nb[m[1]] = m[2]
                elif m[0] == "f":
                    nb[m[1]] = "\\" if nb[m[1]] == "/" else "/"
        nb = tuple(nb)
        r, bl = self.score(nb)
        if self.weight:
            w = self.weight(rnd + 1)
            r, bl = r * w, bl * w
        nl = frozenset(m[1] for m in (m0, m1) if m[0] in "pf") if self.lock else locked
        same_flip = m0[0] == "f" and m1[0] == "f" and m0[1] == m1[1]
        return (nb, nl, rnd + 1), r, bl, {"collision": coll, "kinds": (m0[0], m1[0]), "same_flip": same_flip}

    def tiebreak(self, rec):
        a, b = rec["gains"][-1]
        if a != b:
            return 0 if a > b else 1
        wa = sum(1 for x, y in rec["gains"] if x > y)
        wb = sum(1 for x, y in rec["gains"] if y > x)
        if wa != wb:
            return 0 if wa > wb else 1
        return None


def cellname(i):
    return "ABCDEFGHI"[i % N] + str(i // N + 1)


def bot_copy(g, s, p, rng, ctx):
    """180度回転の物まね: 相手の前のラウンドの手を回転した位置で打つ。打てなければ look。"""
    last = ctx.get("opp_last")
    b = s[0]
    if last is not None:
        if last[0] == "p":
            m = ("p", 80 - last[1], last[2])
        elif last[0] == "f":
            m = ("f", 80 - last[1])
        else:
            m = PASS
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
    "copy": bot_copy,
    "mixed": C.make_mixed(10, 300),
}

VARIANTS = {
    "base": {},
    "lock": {"lock": True},
    "lockw": {"lock": True, "weight": (lambda r: r)},
    "w": {"weight": (lambda r: r)},
    "asym": {"sym": False},
    "asymlock": {"sym": False, "lock": True},
}


def worker(task):
    var, an, bn, seed, aside = task
    g = Prism(**VARIANTS[var])
    bots = (BOTS[an], BOTS[bn]) if aside == 0 else (BOTS[bn], BOTS[an])
    rec = C.play(g, bots, seed, record_moves=True)
    # 軽くする
    rec["moves"] = [[list(m) for m in ms] for ms in rec["moves"]]
    rec["max_steps"] = g.max_steps_seen
    return (an, bn, aside, rec)


def loop_check(trials=20000, seed=1):
    """可逆性の主張の確認: ランダムな盤(鏡・水晶を高密度に置く)で、盤外から入った光が必ず終わるか。"""
    rng = random.Random(seed)
    g = Prism()
    maxs = 0
    revisit = 0
    for t in range(trials):
        dens = rng.random()
        b = []
        for i in range(81):
            r = rng.random()
            if r < dens * 0.9:
                b.append(rng.choice("/\\"))
            elif r < dens:
                b.append("#")
            else:
                b.append(".")
        b = tuple(b)
        # 4辺すべての入口から
        for k in range(N):
            for (x, y, dx, dy) in ((0, k, 1, 0), (N - 1, k, -1, 0), (k, 0, 0, 1), (k, N - 1, 0, -1)):
                g.max_steps_seen = 0
                # 同じ (位置, 向き) に2度来たら閉路
                xx, yy, ddx, ddy = x, y, dx, dy
                st = set()
                steps = 0
                cells = set()
                while 0 <= xx < N and 0 <= yy < N:
                    key = (xx, yy, ddx, ddy)
                    if key in st:
                        raise RuntimeError("cycle found")
                    st.add(key)
                    steps += 1
                    i = yy * N + xx
                    c = b[i]
                    if c == "#":
                        break
                    if i in cells:
                        revisit += 1
                    cells.add(i)
                    if c == "/":
                        ddx, ddy = -ddy, -ddx
                    elif c == "\\":
                        ddx, ddy = ddy, ddx
                    xx += ddx
                    yy += ddy
                maxs = max(maxs, steps)
    return {"trials": trials, "entries_per_trial": 36, "max_steps": maxs, "cell_revisits": revisit}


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
    el = time.time() - t0
    with open("out_prism_%s.json" % var, "w", encoding="utf-8") as f:
        json.dump(res, f)
    print("elapsed", el, "games", len(res))


if __name__ == "__main__":
    main()
