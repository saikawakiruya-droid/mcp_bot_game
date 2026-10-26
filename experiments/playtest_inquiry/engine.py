"""公開審問(修正版)の最小エンジン。

修正版 = 試算 b_fix_f3_p2 と同じ:
  - 秘密の規則は「(l1 op l2) op l3」まで(基本の条件3つ)。真偽表でまとめ、合うカードが27〜81枚のもの
  - 秘密のカードは各自2枚(「合う」「合わない」を1枚ずつ含むよう引き直す)
  - 局ごとに別の規則(この試験は1局ずつ)
手順・終了条件は試算 experiments/sim_concepts_b/game_b.py の解釈に合わせた。
"""
from __future__ import annotations

import hashlib
import itertools
import os
import random
import re

import numpy as np

COLORS = ["red", "blue", "green", "yellow"]
SHAPES = ["circle", "triangle", "square"]
N_CARDS = 108
PRIVATE_N = 2
MAX_QUERIES = 12
MAX_MOVES = 40


def card_index(num, color, shape):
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
CARD_ID = {n: i for i, n in enumerate(CARD_NAMES)}


def atom_table(name: str):
    """基本の条件の名前 -> 真偽表。不正なら None。"""
    m = re.fullmatch(r"number(=|>=|<=)([1-9])", name)
    if m:
        op, k = m.group(1), int(m.group(2))
        if op == "=":
            return NUM == k
        if op == ">=" and 2 <= k <= 9:
            return NUM >= k
        if op == "<=" and 1 <= k <= 8:
            return NUM <= k
        return None
    if name == "even":
        return NUM % 2 == 0
    if name == "odd":
        return NUM % 2 == 1
    if name == "prime":
        return np.isin(NUM, [2, 3, 5, 7])
    m = re.fullmatch(r"color=(\w+)", name)
    if m and m.group(1) in COLORS:
        return COL == COLORS.index(m.group(1))
    m = re.fullmatch(r"shape=(\w+)", name)
    if m and m.group(1) in SHAPES:
        return SHP == SHAPES.index(m.group(1))
    return None


def atoms():
    out = []
    for k in range(1, 10):
        out.append(f"number={k}")
    for k in range(2, 10):
        out.append(f"number>={k}")
    for k in range(1, 9):
        out.append(f"number<={k}")
    out += ["even", "odd", "prime"]
    out += [f"color={c}" for c in COLORS]
    out += [f"shape={s}" for s in SHAPES]
    return [(a, atom_table(a)) for a in out]


def enumerate_rules3(lo=27, hi=81):
    """試算の enumerate_rules3 と同じ列挙。"""
    lits = []
    for name, t in atoms():
        lits.append((name, t))
        lits.append((f"NOT {name}", ~t))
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
    cand = [(n, t) for n, t in seen.values() if lo <= t.sum() <= hi]
    return [n for n, _ in cand], np.array([t for _, t in cand], dtype=bool)


_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules3_cache.npz")
if os.path.exists(_CACHE):
    _z = np.load(_CACHE, allow_pickle=False)
    RULE_NAMES, T = [str(x) for x in _z["names"]], _z["T"]
else:
    RULE_NAMES, T = enumerate_rules3()
    np.savez_compressed(_CACHE, names=np.array(RULE_NAMES), T=T)
N_RULES = len(RULE_NAMES)


def child_rng(seed, purpose):
    h = hashlib.sha256(f"{seed}:{purpose}".encode()).digest()
    return random.Random(int.from_bytes(h[:8], "little"))


# ------------------------------------------------------------ 式の解析
class RuleError(ValueError):
    pass


_TOK = re.compile(r"\s*(\(|\)|[A-Za-z]+(?:\s*(?:>=|<=|=)\s*[A-Za-z0-9]+)?)")


def tokenize(s: str):
    s = s.strip()
    out, pos = [], 0
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m or m.end() == pos:
            raise RuleError(f"cannot read the expression near: '{s[pos:pos+15]}'")
        tok = re.sub(r"\s+", "", m.group(1))
        out.append(tok)
        pos = m.end()
        while pos < len(s) and s[pos].isspace():
            pos += 1
    return out


def parse_rule(s: str):
    """式 -> (真偽表, 正規化した式, 基本の条件の数)。
    文法: 基本の条件 / NOT x / x AND y / x OR y / カッコ。AND と OR を同じ深さで混ぜるときはカッコ必須。
    基本の条件は3つまで。"""
    if not isinstance(s, str) or not s.strip():
        raise RuleError("empty rule")
    toks = tokenize(s)
    pos = 0
    n_atoms = 0

    def peek():
        return toks[pos].upper() if pos < len(toks) else None

    def unary():
        nonlocal pos, n_atoms
        t = peek()
        if t is None:
            raise RuleError("expression ended too early")
        if t == "NOT":
            pos += 1
            tt, txt = unary()
            return ~tt, f"NOT {txt}"
        if t == "(":
            pos += 1
            tt, txt = expr()
            if peek() != ")":
                raise RuleError("missing ')'")
            pos += 1
            return tt, f"({txt})"
        if t in ("AND", "OR", ")"):
            raise RuleError(f"unexpected '{toks[pos]}'")
        name = toks[pos].lower()
        tab = atom_table(name)
        if tab is None:
            raise RuleError(f"unknown condition '{toks[pos]}' (allowed: number=k, number>=k (k=2..9), number<=k (k=1..8), even, odd, prime, color=red|blue|green|yellow, shape=circle|triangle|square)")
        n_atoms += 1
        pos += 1
        return tab, name

    def expr():
        nonlocal pos
        t, txt = unary()
        op = None
        while peek() in ("AND", "OR"):
            o = peek()
            if op is not None and o != op:
                raise RuleError("mixing AND and OR needs parentheses, e.g. '(A AND B) OR C'")
            op = o
            pos += 1
            t2, txt2 = unary()
            t = (t & t2) if o == "AND" else (t | t2)
            txt = f"{txt} {o} {txt2}"
        return t, txt

    tab, txt = expr()
    if pos != len(toks):
        raise RuleError(f"unexpected '{toks[pos]}'")
    if n_atoms > 3:
        raise RuleError(f"too many basic conditions ({n_atoms}); at most 3")
    return tab, txt, n_atoms


# ------------------------------------------------------------ 局
class Game:
    def __init__(self, seed: int, first: int = 0):
        self.seed = seed
        self.rule = child_rng(seed, "rule").randrange(N_RULES)
        self.truth = T[self.rule]
        rp = child_rng(seed, "private")
        while True:
            cards = rp.sample(range(N_CARDS), 2 * PRIVATE_N)
            p0, p1 = cards[:PRIVATE_N], cards[PRIVATE_N:]
            if all(0 < self.truth[p].sum() < PRIVATE_N for p in (p0, p1)):
                break
        self.private = [p0, p1]
        self.revealed: dict[int, bool] = {}
        self.reveal_info: dict[int, dict] = {}
        self.queries_left = [MAX_QUERIES, MAX_QUERIES]
        self.skip = [False, False]
        self.turn = first
        self.first = first
        self.moves = 0
        self.extra = [False, False]
        self.phase = "play"  # play / final / done
        self.winner = None   # 0 / 1 / "draw"
        self.end_reason = None
        self.final_answers = [None, None]
        self.errors_this_turn = 0
        self.events: list[dict] = []
        self.wrong_guesses: list[dict] = []

    # ---- 共通
    def ev(self, **kw):
        kw["id"] = len(self.events)
        self.events.append(kw)
        return kw

    def both_exhausted(self):
        return self.queries_left[0] == 0 and self.queries_left[1] == 0

    def settle(self):
        """休みの処理と最終回答への移行。手番が人に渡る状態で止まる。"""
        while self.phase == "play":
            if self.moves >= MAX_MOVES or all(self.extra):
                self.phase = "final"
                self.ev(type="final_phase", reason="move_limit" if self.moves >= MAX_MOVES else "queries_exhausted")
                return
            s = self.turn
            if self.skip[s]:
                self.skip[s] = False
                self.moves += 1
                if self.both_exhausted():
                    self.extra[s] = True
                self.ev(type="skipped", seat=s, move=self.moves)
                self.turn = 1 - s
                self.errors_this_turn = 0
                continue
            return

    def _end_turn(self, seat, exhausted_before):
        if exhausted_before:
            self.extra[seat] = True
        self.turn = 1 - seat
        self.errors_this_turn = 0
        self.settle()

    def check_turn(self, seat):
        if self.phase == "done":
            raise RuleError("the match is over")
        if self.phase == "final":
            raise RuleError("final-answer phase: use submit_final_answer")
        if self.turn != seat:
            raise RuleError("not your turn; call wait_for_turn")

    def illegal(self, seat, msg, **kw):
        """手番を消費しない誤り。同じ手番で3回目はパス。"""
        self.errors_this_turn += 1
        e = self.ev(type="illegal", seat=seat, reason=msg, **kw)
        if self.errors_this_turn >= 3:
            self.moves += 1
            exb = self.both_exhausted()
            self.ev(type="forced_pass", seat=seat, move=self.moves)
            self._end_turn(seat, exb)
            return {"ok": False, "error": msg, "forced_pass": True}
        return {"ok": False, "error": msg, "errors_this_turn": self.errors_this_turn}

    # ---- 手
    def query(self, seat, card: str, comment=""):
        self.check_turn(seat)
        key = (card or "").strip().lower()
        if key not in CARD_ID:
            return self.illegal(seat, f"unknown card '{card}' (format: <1-9>-<red|blue|green|yellow>-<circle|triangle|square>)", card=card)
        c = CARD_ID[key]
        if self.queries_left[seat] <= 0:
            return self.illegal(seat, "you have no queries left; guess_rule or pass_turn", card=key)
        if c in self.revealed:
            return self.illegal(seat, f"{key} is already public", card=key)
        exb = self.both_exhausted()
        self.moves += 1
        self.queries_left[seat] -= 1
        fits = bool(self.truth[c])
        self.revealed[c] = fits
        self.reveal_info[c] = {"how": "query", "by": seat}
        self.ev(type="query", seat=seat, move=self.moves, card=key, fits=fits,
                own_secret=c in self.private[seat], comment=comment[:300])
        self._end_turn(seat, exb)
        return {"ok": True, "card": key, "fits": fits}

    def guess(self, seat, rule: str, comment=""):
        self.check_turn(seat)
        try:
            tab, norm, na = parse_rule(rule)
        except RuleError as e:
            return self.illegal(seat, f"rule syntax: {e}", rule=rule)
        exb = self.both_exhausted()
        self.moves += 1
        diff = np.nonzero(tab != self.truth)[0]
        # 公開済みの情報(+自分の秘密のカード)と矛盾していたか(観測用)
        known = dict(self.revealed)
        known.update({p: bool(self.truth[p]) for p in self.private[seat]})
        contra = [CARD_NAMES[k] for k, v in known.items() if bool(tab[k]) != v]
        if len(diff) == 0:
            self.ev(type="guess", seat=seat, move=self.moves, rule=rule, parsed=norm, correct=True, comment=comment[:300])
            self.phase = "done"
            self.winner = seat
            self.end_reason = "correct_guess"
            self.ev(type="game_over", winner=seat, reason="correct_guess", secret_rule=RULE_NAMES[self.rule])
            return {"ok": True, "correct": True}
        ce = int(diff[0])
        already = ce in self.revealed
        self.revealed[ce] = bool(self.truth[ce])
        if not already:
            self.reveal_info[ce] = {"how": "counterexample", "by": seat}
        self.skip[seat] = True
        wg = {"seat": seat, "rule": rule, "parsed": norm, "counterexample": CARD_NAMES[ce],
              "counterexample_fits": bool(self.truth[ce])}
        self.wrong_guesses.append(wg)
        self.ev(type="guess", seat=seat, move=self.moves, rule=rule, parsed=norm, correct=False,
                counterexample=CARD_NAMES[ce], counterexample_fits=bool(self.truth[ce]),
                counterexample_was_public=already, contradicted_known=contra,
                n_mismatch=int(len(diff)), comment=comment[:300])
        self._end_turn(seat, exb)
        return {"ok": True, "correct": False, "counterexample": CARD_NAMES[ce],
                "counterexample_fits": bool(self.truth[ce]), "you_skip_next_turn": True}

    def pass_turn(self, seat, comment=""):
        self.check_turn(seat)
        if self.queries_left[seat] > 0:
            return self.illegal(seat, "you may pass only after using all your queries")
        exb = self.both_exhausted()
        self.moves += 1
        self.ev(type="pass", seat=seat, move=self.moves, comment=comment[:300])
        self._end_turn(seat, exb)
        return {"ok": True}

    def final_answer(self, seat, rule: str):
        if self.phase != "final":
            raise RuleError("not in the final-answer phase")
        if self.final_answers[seat] is not None:
            raise RuleError("you already submitted your final answer")
        try:
            tab, norm, _ = parse_rule(rule)
        except RuleError as e:
            self.ev(type="illegal", seat=seat, reason=f"final rule syntax: {e}", rule=rule)
            return {"ok": False, "error": f"rule syntax: {e}"}
        score = int((tab == self.truth).sum())
        self.final_answers[seat] = {"rule": rule, "parsed": norm, "score": score}
        self.ev(type="final_answer", seat=seat, rule=rule, score=score)
        if all(a is not None for a in self.final_answers):
            s0, s1 = self.final_answers[0]["score"], self.final_answers[1]["score"]
            self.winner = 0 if s0 > s1 else 1 if s1 > s0 else "draw"
            self.phase = "done"
            self.end_reason = "final_answer"
            self.ev(type="game_over", winner=self.winner, reason="final_answer", scores=[s0, s1],
                    secret_rule=RULE_NAMES[self.rule])
        return {"ok": True, "score": score}

    # ---- 観測
    def known(self, seat):
        k = dict(self.revealed)
        k.update({p: bool(self.truth[p]) for p in self.private[seat]})
        return k


def consistent(known: dict[int, bool]):
    idx = np.arange(N_RULES)
    if not known:
        return idx
    K = np.array(list(known.keys()))
    y = np.array(list(known.values()))
    return idx[np.all(T[:, K] == y, axis=1)]


class Gambler4:
    """試算の gambler4(中程度。修正版でセット勝率0.547): 自分の候補を最もよく二分する質問をし、
    候補が4個以下になったら候補から1つ当てに行く。最終回答は候補のメドイド。"""

    def __init__(self, seed, k=4):
        self.rng = random.Random(seed)
        self.k = k

    def act(self, g: Game, seat):
        C = consistent(g.known(seat))
        if len(C) <= self.k or (g.queries_left[seat] == 0):
            if len(C) == 0:
                return ("pass", None) if g.queries_left[seat] == 0 else ("query", self._q(g, seat, C))
            return ("guess", RULE_NAMES[C[self.rng.randrange(len(C))]])
        return ("query", self._q(g, seat, C))

    def _q(self, g, seat, C):
        cards = np.array([c for c in range(N_CARDS) if c not in g.revealed and c not in g.private[seat]])
        if len(C) == 0:
            return CARD_NAMES[int(cards[self.rng.randrange(len(cards))])]
        cnt = T[C][:, cards].sum(axis=0)
        bal = np.minimum(cnt, len(C) - cnt)
        best = np.flatnonzero(bal == bal.max())
        return CARD_NAMES[int(cards[best[self.rng.randrange(len(best))]])]

    def final(self, g, seat):
        C = consistent(g.known(seat))
        if len(C) == 0:
            return RULE_NAMES[0]
        if len(C) > 400:
            return RULE_NAMES[C[self.rng.randrange(len(C))]]
        sub = T[C]
        agree = (sub[:, None, :] == sub[None, :, :]).sum(axis=2).sum(axis=1)
        return RULE_NAMES[C[int(np.argmax(agree))]]


if __name__ == "__main__":
    print("rules:", N_RULES)
    # エンジン単体の自己対戦(gambler4 同士)
    import collections
    res = collections.Counter(); lens = []
    for sd in range(20):
        g = Game(sd, first=sd % 2)
        bots = [Gambler4(sd), Gambler4(sd + 99)]
        g.settle()
        while g.phase == "play":
            s = g.turn
            kind, val = bots[s].act(g, s)
            r = {"query": g.query, "guess": g.guess}.get(kind, lambda s_, v: g.pass_turn(s_))(s, val)
            assert r.get("ok") or r.get("forced_pass"), (kind, val, r)
        if g.phase == "final":
            for s in (0, 1):
                g.final_answer(s, bots[s].final(g, s))
        res[g.end_reason] += 1; lens.append(g.moves)
    print(res, "mean moves", sum(lens) / len(lens))
    # 式の解析
    for s in ["color=red OR number>=7", "(color=red AND even) OR shape=circle", "NOT prime", "color=red AND even OR odd", "number>=1"]:
        try:
            t, n, k = parse_rule(s); print("OK ", s, "->", n, int(t.sum()))
        except RuleError as e:
            print("ERR", s, "->", e)
