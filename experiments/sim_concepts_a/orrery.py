"""案3 星輪 の最小シミュレーターと、全10ラウンドの完全解(後ろ向き帰納法+各局面の行列ゲーム)。

資料に無い点の解釈(報告書に記載):
- 塗り分け: 各区画を赤・青・空白から等確率。公平にするため「鏡映(区画 s ↔ 11-s)+色の入れ替え」で対称にする
  (資料は「初期の塗り分けのみ」が運としか書いておらず、公平にする方法が無い)。
- スポークの得点: 4本の輪のうち赤の区画の数 > 青の区画の数 なら赤に1点、逆なら青に1点、同数は0点。
- パスは無い(資料の手の形どおり)。
- 乱数は random.Random(seed)。
"""
import random
import sys
import time
import json
import common as C

S = 12
NR = 4
ACTS = [(r, k) for r in range(NR) for k in (-2, -1, 1, 2)]
NULL = ("x",)


class Orrery:
    def __init__(self, rounds=10, rings=4, paint=False, steps=(-2, -1, 1, 2), pass_ok=False):
        self.rounds = rounds
        self.nr = rings
        self.paint = paint  # 修正案: 動かした輪の、自分の陣のスポーク位置の区画を自色に塗る
        self.acts = [(r, k) for r in range(rings) for k in steps]
        if pass_ok:
            self.acts.append(NULL)
        self.NULL = NULL

    def init(self, seed):
        rng = random.Random(seed)
        cols = []
        for r in range(self.nr):
            c = [0] * S
            for s in range(S // 2):
                v = rng.choice((1, -1, 0))
                c[s] = v
                c[S - 1 - s] = -v
            cols.append(tuple(c))
        return (tuple(cols), tuple([0] * self.nr))

    def spokes(self, cols, off):
        r = b = 0
        for j in range(S):
            v = 0
            for k in range(self.nr):
                v += cols[k][(j - off[k]) % S]
            if v > 0:
                r += 1
            elif v < 0:
                b += 1
        return r, b

    def moves(self, s, p):
        return list(self.acts)

    def step(self, s, m0, m1):
        cols, off = s
        off = list(off)
        coll = False
        if m0 != NULL and m1 != NULL and m0[0] == m1[0]:
            coll = True
        for m in (m0, m1):
            if m != NULL:
                off[m[0]] = (off[m[0]] + m[1]) % S
        off = tuple(off)
        r, b = self.spokes(cols, off)
        return (cols, off), r, b, {"collision": coll,
                                   "cancel": coll and (m0[1] + m1[1]) % S == 0}


# ---------------- 完全解 ----------------

def solve_game(g, cols, iters=200):
    """相対オフセット(輪0基準)の 12^(n-1) 状態 × 残りラウンドごとに、赤の(合計差)の均衡を求める。
    戻り値: pol[t][state] = (赤の混合, 青の混合, 値)  t = 残りラウンド数"""
    nr = g.nr
    acts = g.acts
    nA = len(acts)
    states = []
    def enc(off):
        return tuple((off[k] - off[0]) % S for k in range(1, nr))
    import itertools
    allst = list(itertools.product(range(S), repeat=nr - 1))
    rew = {}
    for st in allst:
        off = (0,) + st
        r, b = g.spokes(cols, off)
        rew[st] = r - b
    # 遷移表
    trans = {}
    for st in allst:
        off = (0,) + st
        row = []
        for a in acts:
            rr = []
            for bb in acts:
                o = list(off)
                for m in (a, bb):
                    if m != NULL:
                        o[m[0]] = (o[m[0]] + m[1]) % S
                rr.append(enc(o))
            row.append(rr)
        trans[st] = row
    V = {st: 0.0 for st in allst}
    pol = {}
    nsaddle = 0
    ntot = 0
    for t in range(1, g.rounds + 1):
        nV = {}
        pt = {}
        for st in allst:
            tr = trans[st]
            M = [[rew[tr[i][j]] + V[tr[i][j]] for j in range(nA)] for i in range(nA)]
            sad, mx, mn = C.pure_saddle(M)
            ntot += 1
            if sad:
                nsaddle += 1
                i = max(range(nA), key=lambda i: min(M[i]))
                j = min(range(nA), key=lambda j: max(M[ii][j] for ii in range(nA)))
                pr = [0.0] * nA; pr[i] = 1.0
                pc = [0.0] * nA; pc[j] = 1.0
                val = float(mx)
            else:
                pr, pc, val = C.solve_zero_sum(M, iters)
            nV[st] = val
            pt[st] = (pr, pc)
        V = nV
        pol[t] = pt
    return pol, V, nsaddle / ntot


def make_solver_bot(pol, nr):
    def bot(g, s, p, rng, ctx):
        cols, off = s
        st = tuple((off[k] - off[0]) % S for k in range(1, nr))
        t = g.rounds - ctx.get("r", 0)
        ctx["r"] = ctx.get("r", 0) + 1
        pr, pc = pol[t][st]
        dist = pr if p == 0 else pc
        x = rng.random()
        acc = 0.0
        for i, q in enumerate(dist):
            acc += q
            if x <= acc:
                return g.acts[i]
        return g.acts[-1]
    return bot


BOTS = {
    "random": C.bot_random,
    "greedy": C.bot_greedy,
    "spoil": C.bot_spoil,
    "diff": C.bot_diff,
    "look": C.make_look(16),
    "mixed": C.make_mixed(16, 300),
}
VARIANTS = {"base": {}}


def worker(task):
    var, an, bn, seed, aside = task
    g = Orrery(**VARIANTS[var])
    bots = (BOTS[an], BOTS[bn]) if aside == 0 else (BOTS[bn], BOTS[an])
    rec = C.play(g, bots, seed, record_moves=False)
    return (an, bn, aside, rec)


def solver_worker(task):
    """1つのシードについて完全解を求め、solver 対 各ボットを両陣営で対戦。"""
    var, seed, opps = task
    g = Orrery(**VARIANTS[var])
    s0 = g.init(seed)
    t0 = time.time()
    pol, V, sadfrac = solve_game(g, s0[0])
    el = time.time() - t0
    v0 = V[tuple([0] * (g.nr - 1))]
    sb = make_solver_bot(pol, g.nr)
    out = []
    for o in opps:
        for aside in (0, 1):
            for rep in range(2):
                ob = make_solver_bot(pol, g.nr) if o == "solver" else BOTS[o]
                bots = (sb, ob) if aside == 0 else (ob, sb)
                rec = C.play(g, bots, seed, rng_seed=seed * 10 + rep)
                out.append(("solver", o, aside, rec))
    return {"seed": seed, "solve_sec": el, "v0": v0, "saddle_frac": sadfrac, "games": out}


def main():
    mode = sys.argv[1]
    var = sys.argv[2]
    nseed = int(sys.argv[3])
    if mode == "bots":
        names = list(BOTS)
        tasks = []
        for i, a in enumerate(names):
            for b in names[i:]:
                for s in range(nseed):
                    for aside in (0, 1):
                        tasks.append((var, a, b, 1000 + s, aside))
        t0 = time.time()
        res = C.run_tournament(worker, tasks)
        json.dump(res, open("out_orrery_%s.json" % var, "w"))
        print("elapsed", time.time() - t0, len(res))
    else:
        opps = list(BOTS) + ["solver"]
        tasks = [(var, 1000 + s, opps) for s in range(nseed)]
        t0 = time.time()
        res = C.run_tournament(solver_worker, tasks)
        json.dump(res, open("out_orrery_solver_%s.json" % var, "w"))
        print("elapsed", time.time() - t0)


if __name__ == "__main__":
    main()
