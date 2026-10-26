"""案A 法典の苗床(Codex Garden)の最小シミュレーター。資料 4.2 に従う。
解釈は `解釈:` で示す。盤は (B, 20, 20) の int8(0 空 / 1 A / 2 B)でまとめて進める。
"""
from __future__ import annotations

import hashlib
import itertools
import random
import time

import os

import numpy as np

# 修正版の切り替え(既定は資料どおり)
N_INIT = int(os.environ.get("A_NINIT", "12"))          # 初期のマス数
SEED_HALF = os.environ.get("A_SEEDHALF", "0") == "1"   # 種を自分の側の半分のどこにでも置ける
COST_FIX = os.environ.get("A_COST", "base") == "fix"   # 誕生条件 1,2 を高くしたコスト表

H = W = 20
GENS = 12
ROUNDS = 6
BUDGET = 7
BIRTH_COST = {1: 4, 2: 3, 3: 2, 4: 1, 5: 1, 6: 1, 7: 1, 8: 1}
FIX_BIRTH_COST = {1: 7, 2: 5, 3: 3, 4: 2, 5: 1, 6: 1, 7: 1, 8: 1}


def child_rng(seed, purpose):
    h = hashlib.sha256(f"{seed}:{purpose}".encode()).digest()
    return random.Random(int.from_bytes(h[:8], "little"))


def enumerate_rules(budget=BUDGET, birth_cost=None, allow_empty_birth=True):
    """予算内の規則をすべて列挙。解釈: birth の空集合は禁止と書かれていない(0 が不可なだけ)ので許す。"""
    if birth_cost is None:
        birth_cost = FIX_BIRTH_COST if COST_FIX else BIRTH_COST
    rules = []
    bvals = list(range(1, 9))
    for nb in range(0, 9):
        for b in itertools.combinations(bvals, nb):
            if nb == 0 and not allow_empty_birth:
                continue
            cb = sum(birth_cost[k] for k in b)
            if cb > budget:
                continue
            rest = budget - cb
            for ns in range(0, min(9, rest) + 1):
                for s in itertools.combinations(range(9), ns):
                    rules.append((b, s))
    return rules


def rule_arrays(rules):
    B = np.zeros((len(rules), 9), dtype=bool)
    S = np.zeros((len(rules), 9), dtype=bool)
    for i, (b, s) in enumerate(rules):
        B[i, list(b)] = True
        S[i, list(s)] = True
    return B, S


def rule_str(r):
    return "B" + "".join(map(str, r[0])) + "/S" + "".join(map(str, r[1]))


def neigh(mask):
    """mask: (B,20,20) bool -> 周囲8マスの数(端の外は空)"""
    p = np.pad(mask.astype(np.int8), ((0, 0), (1, 1), (1, 1)))
    n = np.zeros(mask.shape, dtype=np.int8)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            if dy == 1 and dx == 1:
                continue
            n += p[:, dy:dy + H, dx:dx + W]
    return n


def step(board, bA, sA, bB, sB):
    """1世代。board (N,20,20); bA,sA,bB,sB は (N,9) bool。"""
    A = board == 1
    Bm = board == 2
    nA = neigh(A)
    nB = neigh(Bm)
    idx = np.arange(board.shape[0])[:, None, None]
    survA = sA[idx, nA] & (nB <= nA)
    survB = sB[idx, nB] & (nA <= nB)
    empty = board == 0
    canA = empty & bA[idx, nA]
    canB = empty & bB[idx, nB]
    new = np.zeros_like(board)
    new[A & survA] = 1
    new[Bm & survB] = 2
    onlyA = canA & ~canB
    onlyB = canB & ~canA
    both = canA & canB
    new[onlyA | (both & (nA > nB))] = 1
    new[onlyB | (both & (nB > nA))] = 2
    return new


def run_gens(board, bA, sA, bB, sB, gens=GENS):
    for _ in range(gens):
        board = step(board, bA, sA, bB, sB)
    return board


def initial(seed):
    r = child_rng(seed, "init")
    b = np.zeros((H, W), dtype=np.int8)
    cells = r.sample([(y, x) for y in range(H) for x in range(10)], N_INIT)
    for y, x in cells:
        b[y, x] = 1
        b[H - 1 - y, W - 1 - x] = 2
    return b


def legal_seed_cells(board, color):
    """空マスで、自分の色からチェビシェフ距離2以内。自分の色が無いときは自分の側の半分。"""
    own = board == color
    if SEED_HALF or not own.any():
        m = np.zeros_like(own)
        if color == 1:
            m[:, :10] = True
        else:
            m[:, 10:] = True
        return m & (board == 0)
    p = np.pad(own, 2)
    near = np.zeros_like(own)
    for dy in range(5):
        for dx in range(5):
            near |= p[dy:dy + H, dx:dx + W]
    return near & (board == 0)


def place_seeds(board, seedsA, seedsB):
    b = board.copy()
    sa = set(map(tuple, seedsA))
    sb = set(map(tuple, seedsB))
    clash = sa & sb
    for y, x in sa - clash:
        b[y, x] = 1
    for y, x in sb - clash:
        b[y, x] = 2
    return b


class Game:
    def __init__(self, seed, rules, RB, RS):
        self.seed = seed
        self.rules, self.RB, self.RS = rules, RB, RS
        self.board = initial(seed)
        self.hist = []  # (rule_idx A, rule_idx B)
        self.scores = []

    def play(self, botA, botB, record=False):
        botA.reset(1, self)
        botB.reset(2, self)
        tot = [0, 0]
        boards = []
        for rnd in range(ROUNDS):
            ra, sa = botA.act(self, rnd)
            rb, sb = botB.act(self, rnd)
            b = place_seeds(self.board, sa, sb)
            b = run_gens(b[None], self.RB[[ra]], self.RS[[ra]], self.RB[[rb]], self.RS[[rb]])[0]
            self.board = b
            ca, cb = int((b == 1).sum()), int((b == 2).sum())
            self.scores.append((ca, cb))
            self.hist.append((ra, rb))
            tot[0] += ca; tot[1] += cb
            if record:
                boards.append(b.copy())
        if tot[0] != tot[1]:
            w = 0 if tot[0] > tot[1] else 1
        else:
            la, lb = self.scores[-1]
            w = 0 if la > lb else (1 if lb > la else "draw")
        self.total = tot
        return w


# ------------------------------------------------------------------ bots

class Bot:
    name = "base"

    def __init__(self, seed=0, **kw):
        self.rng = random.Random(seed)
        self.kw = kw
        self.time = 0.0
        self.calls = 0

    def reset(self, color, game):
        self.color = color
        self.opp = 3 - color

    def act(self, g, rnd):
        t0 = time.perf_counter()
        r = self._act(g, rnd)
        self.time += time.perf_counter() - t0
        self.calls += 1
        return r

    def seeds_random(self, g, k=3):
        m = legal_seed_cells(g.board, self.color)
        cells = list(zip(*np.nonzero(m)))
        return self.rng.sample(cells, min(k, len(cells)))

    def seeds_cluster(self, g):
        """自分の色のマスに隣接し、まとまった形(3マスの L 字)になるよう置く。"""
        m = legal_seed_cells(g.board, self.color)
        cells = list(zip(*np.nonzero(m)))
        if not cells:
            return []
        own = g.board == self.color
        n = neigh(own[None])[0]
        # 自分の隣接数が多い空マスを優先(2〜3 が誕生しやすい)
        cells.sort(key=lambda c: (-min(n[c], 3), self.rng.random()))
        return cells[:3]

    def opp_last_rule(self, g):
        std = g.rules.index(((3,), (2, 3)))
        if not g.hist:
            return std
        return g.hist[-1][1] if self.color == 1 else g.hist[-1][0]

    def evaluate(self, g, cand_rules, opp_rule, seeds_me, seeds_opp=()):
        """候補の規則それぞれで、このラウンドを試算した (自分のマス数 − 相手のマス数) を返す。"""
        n = len(cand_rules)
        if self.color == 1:
            b = place_seeds(g.board, seeds_me, seeds_opp)
        else:
            b = place_seeds(g.board, seeds_opp, seeds_me)
        boards = np.repeat(b[None], n, axis=0)
        me = np.array(cand_rules)
        op = np.full(n, opp_rule)
        if self.color == 1:
            out = run_gens(boards, g.RB[me], g.RS[me], g.RB[op], g.RS[op])
        else:
            out = run_gens(boards, g.RB[op], g.RS[op], g.RB[me], g.RS[me])
        mine = (out == self.color).sum(axis=(1, 2))
        theirs = (out == self.opp).sum(axis=(1, 2))
        return mine, theirs


class RandomBot(Bot):
    name = "random"

    def _act(self, g, rnd):
        return self.rng.randrange(len(g.rules)), self.seeds_random(g)


class StandardBot(Bot):
    """ライフゲームの標準 B3/S23 を使い続ける。"""
    name = "b3s23"

    def _act(self, g, rnd):
        return g.rules.index(((3,), (2, 3))), self.seeds_cluster(g)


class FixedBot(Bot):
    """決めた1つの規則を使い続ける(定石・支配的な規則の候補)。"""
    name = "fixed"

    def _act(self, g, rnd):
        return g.rules.index(self.kw["rule"]), self.seeds_cluster(g)


class PreviewBot(Bot):
    """資料の試算ツールの範囲(1ラウンド3回): ランダムな3規則を、相手の前ラウンドの規則で試算し、最善を選ぶ。"""
    name = "preview3"

    def _act(self, g, rnd):
        seeds = self.seeds_cluster(g)
        cand = self.rng.sample(range(len(g.rules)), 3)
        mine, theirs = self.evaluate(g, cand, self.opp_last_rule(g), seeds)
        return cand[int(np.argmax(mine))], seeds


class BruteBot(Bot):
    """自前の試算(回数制限なし): 予算内のすべての規則を、相手の前ラウンドの規則で試算し、
    自分のマス数(=得点)が最大の規則を選ぶ。"""
    name = "brute"

    def _act(self, g, rnd):
        seeds = self.seeds_cluster(g)
        cand = list(range(len(g.rules)))
        mine, theirs = self.evaluate(g, cand, self.opp_last_rule(g), seeds)
        key = mine * 1000 - theirs
        return cand[int(np.argmax(key))], seeds


class SpoilerBot(Bot):
    """妨害: 相手のマス数を最も減らす規則(相手は前ラウンドの規則と仮定)。"""
    name = "spoiler"

    def _act(self, g, rnd):
        seeds = self.seeds_cluster(g)
        cand = list(range(len(g.rules)))
        mine, theirs = self.evaluate(g, cand, self.opp_last_rule(g), seeds)
        key = -theirs * 1000 + mine
        return cand[int(np.argmax(key))], seeds


class RobustBot(Bot):
    """先読み(頑健): 相手の規則として『強い規則の上位 K 個+相手の前の規則』を想定し、
    最悪の場合の (自分 − 相手) が最大の規則を選ぶ(候補は強い規則の上位 M 個)。"""
    name = "robust"

    def _act(self, g, rnd):
        seeds = self.seeds_cluster(g)
        strong = self.kw["strong"]
        opps = list(dict.fromkeys(strong[: self.kw.get("K", 12)] + [self.opp_last_rule(g)]))
        cand = strong[: self.kw.get("M", 60)]
        worst = np.full(len(cand), 10 ** 9)
        for o in opps:
            mine, theirs = self.evaluate(g, cand, o, seeds)
            worst = np.minimum(worst, mine - theirs)
        return cand[int(np.argmax(worst))], seeds
