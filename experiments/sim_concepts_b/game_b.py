"""案B 公開審問(Open Oracle)の最小シミュレーター。

資料 4.3 のルールどおりに実装。曖昧な箇所の解釈はコメントに `解釈:` で書く。
"""
from __future__ import annotations

import hashlib
import itertools
import random
import time

import numpy as np

COLORS = ["red", "blue", "green", "yellow"]
SHAPES = ["circle", "triangle", "square"]
N_CARDS = 108


def card_index(num: int, color: int, shape: int) -> int:
    # 番号は 数字→色→形 の順(資料 4.3)
    return (num - 1) * 12 + color * 3 + shape


NUM = np.zeros(N_CARDS, dtype=int)
COL = np.zeros(N_CARDS, dtype=int)
SHP = np.zeros(N_CARDS, dtype=int)
for n in range(1, 10):
    for c in range(4):
        for s in range(3):
            i = card_index(n, c, s)
            NUM[i], COL[i], SHP[i] = n, c, s
CARD_NAMES = [f"{NUM[i]}-{COLORS[COL[i]]}-{SHAPES[SHP[i]]}" for i in range(N_CARDS)]


def atoms():
    """基本の条件。解釈: number=k の k の範囲は書かれていないので 1〜9 とする。"""
    out = []
    for k in range(1, 10):
        out.append((f"number={k}", NUM == k))
    for k in range(2, 10):
        out.append((f"number>={k}", NUM >= k))
    for k in range(1, 9):
        out.append((f"number<={k}", NUM <= k))
    out.append(("even", NUM % 2 == 0))
    out.append(("odd", NUM % 2 == 1))
    out.append(("prime", np.isin(NUM, [2, 3, 5, 7])))
    for c in range(4):
        out.append((f"color={COLORS[c]}", COL == c))
    for s in range(3):
        out.append((f"shape={SHAPES[s]}", SHP == s))
    return out


def enumerate_rules(lo=27, hi=81):
    """文法から作れる規則(基本・否定・2つの AND/OR)を列挙し、真偽表で重複をまとめる。"""
    A = atoms()
    lits = []
    for name, t in A:
        lits.append((name, t))
        lits.append((f"NOT {name}", ~t))
    seen = {}
    for name, t in lits:
        key = t.tobytes()
        seen.setdefault(key, (name, t))
    for (n1, t1), (n2, t2) in itertools.combinations(lits, 2):
        for op, t in (("AND", t1 & t2), ("OR", t1 | t2)):
            key = t.tobytes()
            if key not in seen:
                seen[key] = (f"{n1} {op} {n2}", t)
    allrules = list(seen.values())
    cand = [(n, t) for n, t in allrules if lo <= t.sum() <= hi]
    names = [n for n, _ in cand]
    T = np.array([t for _, t in cand], dtype=bool)
    return names, T, len(allrules)


def enumerate_rules3(lo=27, hi=81):
    """修正版の候補: (l1 op l2) op l3 まで(基本の条件3つ。資料の guess の文法の範囲内)。"""
    names2, _, _ = None, None, None
    A = atoms()
    lits = []
    for name, t in A:
        lits.append((name, t)); lits.append((f"NOT {name}", ~t))
    seen = {}
    for name, t in lits:
        seen.setdefault(t.tobytes(), (name, t))
    for (n1, t1), (n2, t2) in itertools.combinations(lits, 2):
        for op, t in (("AND", t1 & t2), ("OR", t1 | t2)):
            seen.setdefault(t.tobytes(), (f"({n1} {op} {n2})", t))
    two = list(seen.values())
    for n12, t12 in two:
        for n3, t3 in lits:
            for op, t in (("AND", t12 & t3), ("OR", t12 | t3)):
                k = t.tobytes()
                if k not in seen:
                    seen[k] = (f"{n12} {op} {n3}", t)
    allrules = list(seen.values())
    cand = [(n, t) for n, t in allrules if lo <= t.sum() <= hi]
    return [n for n, _ in cand], np.array([t for _, t in cand], dtype=bool), len(allrules)


import os
FAMILY = os.environ.get("B_FAMILY", "2")
PRIVATE_N = int(os.environ.get("B_PRIVATE", "4"))
if FAMILY == "3":
    RULE_NAMES, T, N_ALL_RULES = enumerate_rules3()
else:
    RULE_NAMES, T, N_ALL_RULES = enumerate_rules()
N_RULES = len(RULE_NAMES)


def child_rng(seed: int, purpose: str) -> random.Random:
    h = hashlib.sha256(f"{seed}:{purpose}".encode()).digest()
    return random.Random(int.from_bytes(h[:8], "little"))


class Game:
    """1局。seat 0 / 1。first: 先手の席。"""

    def __init__(self, seed: int, first: int = 0, max_queries=12, max_moves=40):
        self.seed = seed
        r = child_rng(seed, "rule")
        self.rule = r.randrange(N_RULES)
        self.truth = T[self.rule]
        rp = child_rng(seed, "private")
        while True:
            k = PRIVATE_N
            cards = rp.sample(range(N_CARDS), 2 * k)
            p0, p1 = cards[:k], cards[k:]
            ok = all(0 < self.truth[p].sum() < k for p in (p0, p1)) if k >= 2 else True
            if ok:
                break
        self.private = [p0, p1]
        self.revealed: dict[int, bool] = {}
        self.reveal_kind: dict[int, str] = {}
        self.queries_left = [max_queries, max_queries]
        self.skip = [False, False]
        self.turn = first
        self.first = first
        self.moves = 0
        self.max_moves = max_moves
        self.winner = None  # 0/1, or 'draw'
        self.end_reason = None
        self.moves_to_win = None
        self.extra_turns_after_exhaust = [False, False]
        self.wrong_guesses = []
        self.turns_taken = [0, 0]

    def obs(self, seat):
        return {
            "seat": seat,
            "revealed": dict(self.revealed),
            "private": {c: bool(self.truth[c]) for c in self.private[seat]},
            "queries_left": self.queries_left[seat],
            "opp_queries_left": self.queries_left[1 - seat],
            "moves": self.moves,
            "wrong_guesses": list(self.wrong_guesses),
        }

    def step(self, bots):
        seat = self.turn
        self.moves += 1
        if self.skip[seat]:
            self.skip[seat] = False
            if self.queries_left[0] == 0 and self.queries_left[1] == 0:
                self.extra_turns_after_exhaust[seat] = True
            self.turn = 1 - seat
            return
        both_exhausted_before = self.queries_left[0] == 0 and self.queries_left[1] == 0
        act = bots[seat].act(self.obs(seat))
        self.turns_taken[seat] += 1
        kind, val = act
        if kind == "query":
            if self.queries_left[seat] <= 0 or val in self.revealed:
                kind = "pass"  # 不正な手はパス扱い(簡略化)
            else:
                self.queries_left[seat] -= 1
                self.revealed[val] = bool(self.truth[val])
                self.reveal_kind[val] = "query"
        if kind == "guess":
            g = val  # 真偽表(108 bool)
            diff = np.nonzero(g != self.truth)[0]
            if len(diff) == 0:
                self.winner = seat
                self.end_reason = "guess"
                self.moves_to_win = self.turns_taken[seat]
                return
            ce = int(diff[0])
            self.revealed[ce] = bool(self.truth[ce])
            self.reveal_kind[ce] = "counterexample"
            self.wrong_guesses.append(seat)
            self.skip[seat] = True
        if both_exhausted_before:
            self.extra_turns_after_exhaust[seat] = True
        self.turn = 1 - seat

    def final_answer(self, bots):
        scores = []
        for s in (0, 1):
            g = bots[s].final(self.obs(s))
            scores.append(int((g == self.truth).sum()))
        self.final_scores = scores
        if scores[0] > scores[1]:
            self.winner = 0
        elif scores[1] > scores[0]:
            self.winner = 1
        else:
            self.winner = "draw"
        self.end_reason = "final"

    def play(self, bots):
        for b, s in zip(bots, (0, 1)):
            b.reset(s, self)
        while self.winner is None:
            if self.moves >= self.max_moves:
                self.final_answer(bots)
                break
            # 解釈: 両者が質問を使い切った後、それぞれ1回ずつ手番(休みも1回と数える)が回ったら最終回答
            if all(self.extra_turns_after_exhaust):
                self.final_answer(bots)
                break
            self.step(bots)
            if self.winner is None and self.queries_left[0] == 0 and self.queries_left[1] == 0:
                pass
        return self.winner


# ---------------------------------------------------------------- bots

def consistent(known: dict[int, bool], rows=None):
    idx = np.arange(N_RULES) if rows is None else rows
    if not known:
        return idx
    K = np.array(list(known.keys()))
    y = np.array(list(known.values()))
    m = np.all(T[idx][:, K] == y, axis=1)
    return idx[m]


class Bot:
    name = "base"
    remember = False

    def __init__(self, rng_seed=0, **kw):
        self.rng = random.Random(rng_seed)
        self.kw = kw
        self.memory_rule = None

    def reset(self, seat, game):
        self.seat = seat
        self.time = 0.0
        self.calls = 0

    def known(self, obs):
        k = dict(obs["revealed"])
        k.update(obs["private"])
        return k

    def unrevealed(self, obs):
        return [c for c in range(N_CARDS) if c not in obs["revealed"] and c not in obs["private"]]

    def act(self, obs):
        t0 = time.perf_counter()
        if self.remember and self.memory_rule is not None:
            r = ("guess", T[self.memory_rule])
        else:
            r = self._act(obs)
        self.time += time.perf_counter() - t0
        self.calls += 1
        return r

    def final(self, obs):
        C = consistent(self.known(obs))
        if len(C) == 0:
            return T[0]
        # 候補の中で、他の候補との一致枚数の合計が最大のもの(メドイド)
        sub = T[C]
        agree = (sub[:, None, :] == sub[None, :, :]).sum(axis=2).sum(axis=1) if len(C) < 400 else None
        if agree is None:
            return sub[self.rng.randrange(len(C))]
        return sub[int(np.argmax(agree))]

    def best_split(self, C, cards):
        if len(cards) == 0:
            return None
        cnt = T[C][:, cards].sum(axis=0)
        bal = np.minimum(cnt, len(C) - cnt)
        best = np.flatnonzero(bal == bal.max())
        return cards[int(best[self.rng.randrange(len(best))])], bal.max()


class RandomBot(Bot):
    """ランダムに質問。候補が1つに絞れたら当てる。質問を使い切ったら候補からランダムに当てる。"""
    name = "random"

    def _act(self, obs):
        C = consistent(self.known(obs))
        if len(C) == 1:
            return ("guess", T[C[0]])
        if obs["queries_left"] > 0:
            return ("query", self.rng.choice(self.unrevealed(obs)))
        return ("guess", T[C[self.rng.randrange(len(C))]])


class GreedyBot(Bot):
    """自分の候補を最もよく二分する質問を選ぶ(情報量最大)。1つに絞れたら当てる。"""
    name = "greedy"

    def _act(self, obs):
        C = consistent(self.known(obs))
        if len(C) == 1:
            return ("guess", T[C[0]])
        if obs["queries_left"] > 0:
            cards = np.array(self.unrevealed(obs))
            c, bal = self.best_split(C, cards)
            if bal > 0:
                return ("query", int(c))
        return ("guess", T[C[self.rng.randrange(len(C))]])


class GamblerBot(GreedyBot):
    """候補が k 個以下になったら、絞り切る前に当てに行く。"""
    name = "gambler"

    def _act(self, obs):
        k = self.kw.get("k", 2)
        C = consistent(self.known(obs))
        if len(C) <= k:
            return ("guess", T[C[self.rng.randrange(len(C))]])
        return super()._act(obs)


class HiderBot(GreedyBot):
    """妨害: 自分の候補を割りつつ、公開情報だけの候補(相手の上限)はなるべく割らない質問を選ぶ。"""
    name = "hider"

    def _act(self, obs):
        lam = self.kw.get("lam", 0.7)
        C = consistent(self.known(obs))
        if len(C) == 1:
            return ("guess", T[C[0]])
        if obs["queries_left"] > 0:
            P = consistent(obs["revealed"])
            cards = np.array(self.unrevealed(obs))
            def ent(S):
                cnt = T[S][:, cards].sum(axis=0)
                p = cnt / len(S)
                with np.errstate(divide="ignore", invalid="ignore"):
                    h = -(np.nan_to_num(p * np.log2(p)) + np.nan_to_num((1 - p) * np.log2(1 - p)))
                return h
            score = ent(C) - lam * ent(P)
            hc = ent(C)
            score[hc == 0] = -1e9
            if score.max() > -1e8:
                best = np.flatnonzero(score >= score.max() - 1e-12)
                return ("query", int(cards[best[self.rng.randrange(len(best))]]))
        return ("guess", T[C[self.rng.randrange(len(C))]])


class SpamBot(Bot):
    """推理(guess)を質問の代わりに使う: 候補の中から、反例の出方で候補を最もよく割る規則を当てに行く。
    当たればそのまま勝ち。質問の回数を減らさないので、質問12回の上限の外で情報が取れる。"""
    name = "spam"

    def _act(self, obs):
        C = consistent(self.known(obs))
        if len(C) == 1:
            return ("guess", T[C[0]])
        thr = self.kw.get("thr", 6)
        if len(C) > thr and obs["queries_left"] > 0:
            cards = np.array(self.unrevealed(obs))
            c, bal = self.best_split(C, cards)
            return ("query", int(c))
        # 反例の分割の最大の塊が最小になる候補を当てる
        sub = T[C]
        best, bestv = None, None
        for gi in range(len(C)):
            g = sub[gi]
            d = sub != g
            first = np.where(d.any(axis=1), d.argmax(axis=1), -1)
            lab = sub[np.arange(len(C)), np.maximum(first, 0)]
            keys = first * 2 + lab
            _, cnts = np.unique(keys, return_counts=True)
            v = cnts.max()
            if bestv is None or v < bestv:
                best, bestv = gi, v
        return ("guess", sub[best])


class LookaheadBot(GreedyBot):
    """先読み: 相手の秘密のカードを標本で想定し、『自分の質問で相手が先に絞り切る確率』を見積もって、
    質問・推理・妨害寄りの質問を選ぶ。"""
    name = "lookahead"

    def p_opp_knows(self, obs, extra: dict, C, nsamp=40):
        """extra を公開した後に、相手の候補が1つになる確率(秘密規則は C から一様、相手の4枚は標本)。"""
        pub = dict(obs["revealed"])
        pub.update(extra)
        P = consistent(pub)
        if len(P) == 1:
            return 1.0
        excl = set(pub) | set(obs["private"])
        pool = [c for c in range(N_CARDS) if c not in excl]
        hits = 0
        for _ in range(nsamp):
            s = C[self.rng.randrange(len(C))]
            tr = T[s]
            k = PRIVATE_N
            for _t in range(20):
                pc = self.rng.sample(pool, k)
                v = tr[pc].sum()
                if k < 2 or 0 < v < k:
                    break
            m = np.all(T[P][:, pc] == tr[pc], axis=1)
            if m.sum() == 1:
                hits += 1
        return hits / nsamp

    def _act(self, obs):
        C = consistent(self.known(obs))
        n = len(C)
        if n == 1:
            return ("guess", T[C[0]])
        # 候補: 上位の二分質問いくつか
        options = []
        if obs["queries_left"] > 0:
            cards = np.array(self.unrevealed(obs))
            cnt = T[C][:, cards].sum(axis=0)
            bal = np.minimum(cnt, n - cnt)
            order = np.argsort(-bal)[:6]
            for oi in order:
                c = int(cards[oi])
                if bal[oi] == 0:
                    continue
                val = 0.0
                for lab in (True, False):
                    Cn = C[T[C][:, c] == lab]
                    if len(Cn) == 0:
                        continue
                    pr = len(Cn) / n
                    po = self.p_opp_knows(obs, {c: lab}, Cn, nsamp=20)
                    mine = 1.0 if len(Cn) == 1 else 0.5 / max(1, np.log2(len(Cn)))
                    val += pr * (1 - po) * mine
                options.append((val, ("query", c)))
        if n <= 8:
            # 推理: 当たれば勝ち。外れれば反例が公開され、相手は2手続けて指せる
            sub = T[C]
            for gi in range(n):
                g = sub[gi]
                val = 1.0 / n
                for si in range(n):
                    if si == gi:
                        continue
                    d = np.nonzero(sub[si] != g)[0][0]
                    po = self.p_opp_knows(obs, {int(d): bool(sub[si][d])}, C[sub[:, d] == sub[si][d]], nsamp=8)
                    po2 = 1 - (1 - po) * (1 - po)  # 相手が2手番ある
                    val += (1.0 / n) * (1 - po2) * 0.5
                options.append((val, ("guess", g)))
        if not options:
            return ("guess", T[C[self.rng.randrange(n)]])
        options.sort(key=lambda x: -x[0])
        return options[0][1]


BOTS = {
    "random": lambda s: RandomBot(s),
    "greedy": lambda s: GreedyBot(s),
    "gambler2": lambda s: GamblerBot(s, k=2),
    "gambler4": lambda s: GamblerBot(s, k=4),
    "hider": lambda s: HiderBot(s),
    "spam": lambda s: SpamBot(s),
    "lookahead": lambda s: LookaheadBot(s),
}
