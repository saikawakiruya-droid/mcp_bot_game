"""練習用ボット。試算 experiments/sim_concepts_a/common.py と同じ考え方・同じ乱数の使い方。

同じ乱数の種を渡せば、試算のボットと同じ手を選ぶ(テストで照合している)。

- random: 合法手から一様に選ぶ
- greedy: 相手はパスと仮定し、自分の得点が最大(同点は相手の得点が少ない方)
- diff:   相手はパスと仮定し、自分 − 相手 の差が最大(同点は自分の得点が多い方)
- look:   自分と相手の候補(それぞれ diff の上位 k=10 手 + パス)の組み合わせの差の表を作り、
          相手の最善の応手を受けた場合(最悪の場合)の差が最大の手を選ぶ(マキシミン。同点は行の合計が大きい方)
- look20: look の候補を 20 手にしたもの
"""
from __future__ import annotations

import random

from .core import PASS, legal_moves, step
from .moves import move_to_json

BOT_NAMES = ("random", "greedy", "diff", "look", "look20")


def _ev(b, locked, p, mine, theirs):
    """p(0=赤, 1=青)が mine、相手が theirs を打ったときの (自分の得点, 相手の得点)。"""
    if p == 0:
        _, _, r, bl, _ = step(b, locked, mine, theirs)
        return r, bl
    _, _, r, bl, _ = step(b, locked, theirs, mine)
    return bl, r


def _argbest(items, key, rng):
    items = list(items)
    rng.shuffle(items)
    best, bk = None, None
    for it in items:
        k = key(it)
        if bk is None or k > bk:
            bk, best = k, it
    return best


def _random(b, locked, p, rng):
    return rng.choice(legal_moves(b, locked))


def _greedy(b, locked, p, rng):
    def key(m):
        a, o = _ev(b, locked, p, m, PASS)
        return (a, -o)
    return _argbest(legal_moves(b, locked), key, rng)


def _diff(b, locked, p, rng):
    def key(m):
        a, o = _ev(b, locked, p, m, PASS)
        return (a - o, a)
    return _argbest(legal_moves(b, locked), key, rng)


def _top_moves(b, locked, p, rng, k):
    ms = legal_moves(b, locked)
    rng.shuffle(ms)
    scored = []
    for m in ms:
        a, o = _ev(b, locked, p, m, PASS)
        scored.append((a - o, a, m))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [t[2] for t in scored[:k]], ms


def payoff_matrix(b, locked, p, k):
    """自分の候補 × 相手の候補 の「自分 − 相手」の表(試算と同じく候補の並べ替えには固定の乱数を使う)。"""
    rng = random.Random(0)
    mine, my_all = _top_moves(b, locked, p, rng, k)
    theirs, th_all = _top_moves(b, locked, 1 - p, rng, k)
    if PASS in my_all and PASS not in mine:
        mine.append(PASS)
    if PASS in th_all and PASS not in theirs:
        theirs.append(PASS)
    M = []
    for mm in mine:
        row = []
        for tm in theirs:
            a, o = _ev(b, locked, p, mm, tm)
            row.append(a - o)
        M.append(row)
    return mine, theirs, M


def _make_look(k):
    def _look(b, locked, p, rng):
        mine, _theirs, M = payoff_matrix(b, locked, p, k)
        best, bk = None, None
        idx = list(range(len(mine)))
        rng.shuffle(idx)
        for i in idx:
            v = (min(M[i]), sum(M[i]))
            if bk is None or v > bk:
                bk, best = v, mine[i]
        return best
    return _look


_FUNCS = {
    "random": _random,
    "greedy": _greedy,
    "diff": _diff,
    "look": _make_look(10),
    "look20": _make_look(20),
}


def choose_internal(name: str, board, locked, color: str, rng: random.Random):
    """内部の表現で手を選ぶ(試算との照合・高速な総当たり用)。"""
    return _FUNCS[name](board, locked, 0 if color == "red" else 1, rng)


class Bot:
    """練習用ボット。choose(match, color) で JSON の手を返す。"""

    def __init__(self, name: str, rng_seed: int | None = None):
        if name not in _FUNCS:
            raise ValueError("unknown bot %r (choose from %s)" % (name, ", ".join(BOT_NAMES)))
        self.name = name
        self.rng = random.Random(rng_seed)

    def choose_internal(self, match, color: str):
        return choose_internal(self.name, match.board, match.locked, color, self.rng)

    def choose(self, match, color: str) -> dict:
        return move_to_json(self.choose_internal(match, color))
