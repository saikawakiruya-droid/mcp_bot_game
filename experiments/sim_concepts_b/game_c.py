"""案C 言葉の陣取り(Word Gravity)の最小シミュレーター。資料 4.1 に従う。
解釈は `解釈:` で示す。
"""
from __future__ import annotations

import hashlib
import random
import time
import unicodedata
from functools import lru_cache
from pathlib import Path

import numpy as np

import landmarks as LM

THETA = 0.20
BAN_COS = 0.75
POINTS = [1, 1, 2, 2, 2, 3, 3]


def kata2hira(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def child_rng(seed, purpose):
    h = hashlib.sha256(f"{seed}:{purpose}".encode()).digest()
    return random.Random(int.from_bytes(h[:8], "little"))


class Table:
    """語彙表とベクトル、ハブ度、目印の候補。"""

    def __init__(self, name: str, lang: str, alpha=0.5, hub_k=10):
        d = np.load(f"vocab/{name}.npz")
        self.name = name
        self.lang = lang
        self.words = [str(w) for w in d["words"]]
        self.readings = [str(r) for r in d["readings"]]
        self.V = d["vecs"]
        self.index = {w: i for i, w in enumerate(self.words)}
        self.alpha = alpha
        self.h = self._hub(hub_k)
        self.hbar = float(self.h.mean())
        # 目印の候補: 元の6万語のベクトルから取る(語彙表に無くてもよい)
        raw = name.replace("_common", "")
        rw = Path(f"vectors/{raw}.words.txt").read_text(encoding="utf-8").split("\n")
        rV = np.load(f"vectors/{raw}.npy")
        ridx = {w: i for i, w in enumerate(rw)}
        self.P, Pv, self.Pread = [], [], []
        if lang == "ja":
            from janome.tokenizer import Tokenizer
            tk = Tokenizer()
        for w in LM.pool(lang):
            if w in ridx:
                self.P.append(w)
                v = rV[ridx[w]]
                Pv.append(v / np.linalg.norm(v))
                if lang == "ja":
                    rd = "".join(t.reading if t.reading != "*" else t.surface for t in tk.tokenize(w))
                    self.Pread.append(kata2hira(rd))
                else:
                    self.Pread.append(w)
        self.PV = np.array(Pv, dtype=np.float32)
        self.Pcos = self.PV @ self.PV.T

    def _hub(self, k):
        cache = Path(f"vocab/{self.name}.hub{k}.npy")
        if cache.exists():
            return np.load(cache)
        V = self.V
        h = np.zeros(len(V), dtype=np.float32)
        for i in range(0, len(V), 2000):
            S = V[i:i + 2000] @ V.T
            for j in range(S.shape[0]):
                S[j, i + j] = -1
            top = np.partition(S, -k, axis=1)[:, -k:]
            h[i:i + 2000] = top.mean(axis=1)
        np.save(cache, h)
        return h


class Game:
    def __init__(self, table: Table, seed: int, first=0, alpha=None, rule="max", n_moves=12, fixed=None):
        self.t = table
        self.seed = seed
        alpha = table.alpha if alpha is None else alpha
        self.alpha = alpha
        # 目印7個: 互いの cos がすべて 0.35 未満になるまで引き直す(上限1000回、超えたら 0.05 ずつ緩める)
        r = child_rng(seed, "landmarks")
        thr = 0.35
        while True:
            ok = False
            for _ in range(1000):
                L = r.sample(range(len(table.P)), 7)
                C = table.Pcos[np.ix_(L, L)]
                if (C[np.triu_indices(7, 1)] < thr).all():
                    ok = True
                    break
            if ok:
                break
            thr += 0.05
        pts = list(POINTS)
        child_rng(seed, "points").shuffle(pts)
        if fixed is not None:  # ほかの表と同じ目印・点数で作る(ベクトルの比較用)
            L = [table.P.index(w) for w in fixed[0]]
            pts = list(fixed[1])
        self.L = L
        self.lm_words = [table.P[i] for i in L]
        self.points = np.array(pts)
        cos = table.V @ table.PV[L].T  # (n, 7)
        self.cos = cos
        self.s = np.round(cos - alpha * (table.h - table.hbar)[:, None], 3)
        # 置ける語の条件(2, 3)。4(未使用)は手番ごとに見る
        banned = np.zeros(len(table.words), dtype=bool)
        sub = np.zeros(len(table.words), dtype=bool)
        for k, li in enumerate(L):
            lw = table.P[li]
            lr = table.Pread[li]
            for i, (w, rd) in enumerate(zip(table.words, table.readings)):
                if lw in w or w in lw or (table.lang == "ja" and (lr in rd or rd in lr)):
                    sub[i] = True
        self.ban_sub = sub
        self.ban_cos = (cos >= BAN_COS).any(axis=1)
        self.legal = ~(sub | self.ban_cos)
        self.used = np.zeros(len(table.words), dtype=bool)
        # 修正版の選択肢: rule が "...hand" で終わるとき、各自に非公開の手札(40語)を配り、そこからしか置けない
        self.hand = None
        if rule.endswith("hand"):
            rule = rule[:-4]
            rh = child_rng(seed, "hand")
            pool = list(np.flatnonzero(self.legal))
            pick = rh.sample(pool, 80)
            self.hand = np.zeros((2, len(table.words)), dtype=bool)
            self.hand[0, pick[:40]] = True
            self.hand[1, pick[40:]] = True
        self.cur = 0
        self.rule = rule
        self.n_moves = n_moves
        self.first = first
        self.reset_state()

    def reset_state(self):
        self.used[:] = False
        self.best = np.full(7, -np.inf)
        self.owner = np.full(7, -1)
        self.placed = []  # (seat, word index)
        self.history_owner = []
        self.strength = np.zeros((2, 7))  # rule="sum" 用

    def avail(self):
        m = self.legal & ~self.used
        if self.hand is not None:
            m = m & self.hand[self.cur]
        return m

    def owners_after(self, seat, w, best=None, owner=None):
        best = self.best if best is None else best
        owner = self.owner if owner is None else owner
        sw = self.s[w]
        take = sw > best  # 同点は先に置いた方が持ち続ける
        nb = np.where(take, sw, best)
        no = np.where(take, seat, owner)
        no = np.where(nb >= THETA, no, -1)
        return nb, no

    def place(self, seat, w):
        assert self.legal[w] and not self.used[w]
        self.used[w] = True
        self.placed.append((seat, w))
        if self.rule == "max":
            self.best, self.owner = self.owners_after(seat, w)
        else:  # 修正版: 強さの合計で取り合う
            self.strength[seat] += np.maximum(0, self.s[w] - THETA)
            d = self.strength[0] - self.strength[1]
            self.owner = np.where(d > 0, 0, np.where(d < 0, 1, -1))
        self.history_owner.append(self.owner.copy())

    def score(self, seat):
        return int(self.points[self.owner == seat].sum())

    def tiebreak(self, seat):
        ws = [w for s_, w in self.placed if s_ == seat]
        if not ws:
            return 0.0
        return float(self.s[ws].max(axis=0).sum())

    def play(self, bots):
        self.reset_state()
        for i, b in enumerate(bots):
            b.reset(i, self)
        seat = self.first
        for m in range(self.n_moves):
            self.cur = seat
            w = bots[seat].act(self)
            if w is None or not self.avail()[w]:
                w = None  # パス
            if w is not None:
                self.place(seat, w)
            else:
                self.history_owner.append(self.owner.copy())
            seat = 1 - seat
        sc = [self.score(0), self.score(1)]
        tb = [self.tiebreak(0), self.tiebreak(1)]
        if sc[0] != sc[1]:
            win = 0 if sc[0] > sc[1] else 1
        elif tb[0] != tb[1]:
            win = 0 if tb[0] > tb[1] else 1
        else:
            win = "draw"
        # 最後に持ち主が変わった手(1始まり)
        last_change = 0
        prev = np.full(7, -1)
        for i, o in enumerate(self.history_owner):
            if (o != prev).any():
                last_change = i + 1
            prev = o
        return {"winner": win, "score": sc, "tb": tb, "last_change": last_change,
                "words": [(s_, self.t.words[w]) for s_, w in self.placed]}


# ------------------------------------------------------------------ bots

class Bot:
    name = "base"

    def __init__(self, seed=0, **kw):
        self.rng = random.Random(seed)
        self.kw = kw
        self.time = 0.0
        self.calls = 0

    def reset(self, seat, game):
        self.seat = seat

    def act(self, g: Game):
        t0 = time.perf_counter()
        w = self._act(g)
        self.time += time.perf_counter() - t0
        self.calls += 1
        return w

    # 全候補の「置いた後の自分の点 − 相手の点」と余裕(margin)を一括で計算
    def eval_all(self, g: Game, cand: np.ndarray, seat=None):
        seat = self.seat if seat is None else seat
        S = g.s[cand]  # (m,7)
        if g.rule == "max":
            take = S > g.best
            nb = np.where(take, S, g.best)
            no = np.where(take, seat, g.owner)
            no = np.where(nb >= THETA, no, -1)
        else:
            st = g.strength.copy()
            add = np.maximum(0, S - THETA)
            mine = st[seat] + add
            other = st[1 - seat]
            d = mine - other
            no = np.where(d > 0, seat, np.where(d < 0, 1 - seat, -1))
            nb = d
        pts = g.points
        val = ((no == seat) * pts).sum(axis=1) - ((no == 1 - seat) * pts).sum(axis=1)
        return val, no, nb


class RandomBot(Bot):
    name = "random"

    def _act(self, g):
        a = np.flatnonzero(g.avail())
        return int(a[self.rng.randrange(len(a))])


class GreedyBot(Bot):
    """語彙表を総当たりして、置いた直後の点差が最大になる語。同点なら近さの合計の伸び(余裕)が大きい語。"""
    name = "greedy"

    def _act(self, g):
        a = np.flatnonzero(g.avail())
        val, no, nb = self.eval_all(g, a)
        if g.rule == "max":
            sec = np.where(no == self.seat, g.s[a], 0).sum(axis=1)
        else:
            sec = np.maximum(0, g.s[a] - THETA).sum(axis=1)
        key = val * 1000 + sec
        return int(a[int(np.argmax(key))])


class LockBot(Bot):
    """定石: 各目印について「まだ置ける語の中で s が最大の語」(置けば二度と奪われない語)を求め、
    点の高い目印から順にそれを置く。1語で2つ以上を固められるならそちらを優先。"""
    name = "lock"

    def _act(self, g):
        a = np.flatnonzero(g.avail())
        S = g.s[a]
        top = S.max(axis=0)  # 各目印の残りの最大
        if g.rule != "max":
            return GreedyBot._act(self, g)
        # 既に固まっている目印: 現在の best が残りの最大以上
        locked = g.best >= top
        # 各語が「固める」目印の集合
        locks = (S >= top - 1e-9) & ~locked & (top >= THETA)
        gain = (locks * g.points).sum(axis=1)
        if gain.max() <= 0:
            return GreedyBot._act(self, g)
        # 同点なら、相手から奪う方、次に自分の現在点の伸び
        val, _, _ = self.eval_all(g, a)
        key = gain * 1000 + val
        return int(a[int(np.argmax(key))])


class HubBot(Bot):
    """万能語: 7つの目印への近さの合計が最大の語(ハブ語の悪用)。"""
    name = "hub"

    def _act(self, g):
        a = np.flatnonzero(g.avail())
        val, _, _ = self.eval_all(g, a)
        key = val * 1000 + g.s[a].sum(axis=1)
        return int(a[int(np.argmax(key))])


class SpoilerBot(Bot):
    """妨害: 相手の持つ点を最も多く奪う語。同じなら自分の点。"""
    name = "spoiler"

    def _act(self, g):
        a = np.flatnonzero(g.avail())
        val, no, nb = self.eval_all(g, a)
        opp_before = g.points[g.owner == 1 - self.seat].sum()
        opp_after = ((no == 1 - self.seat) * g.points).sum(axis=1)
        key = (opp_before - opp_after) * 1000 + val
        return int(a[int(np.argmax(key))])


class LookaheadBot(Bot):
    """2手先読み(自分→相手の最善の応手)。候補は各目印の上位12語の和集合。
    評価 = 点差 + 固まった目印の点差(固まった目印は動かないので確定として重く数える)。"""
    name = "lookahead"

    def cands(self, g, k=12):
        a = np.flatnonzero(g.avail())
        S = g.s[a]
        idx = set()
        for j in range(7):
            idx.update(np.argpartition(-S[:, j], k)[:k].tolist())
        idx.update(np.argpartition(-S.sum(axis=1), k)[:k].tolist())
        return a[sorted(idx)], a

    def _act(self, g):
        c, a = self.cands(g)
        if g.rule == "max":
            top_all = g.s[a].max(axis=0)
        best_key, best_w = -1e18, None
        me, op = self.seat, 1 - self.seat
        for w in c:
            if g.rule == "max":
                nb, no = g.owners_after(me, w)
            else:
                st = g.strength.copy(); st[me] += np.maximum(0, g.s[w] - THETA)
            # 相手の応手(候補集合から w を除く)
            c2 = c[c != w]
            S2 = g.s[c2]
            if g.rule == "max":
                take = S2 > nb
                nb2 = np.where(take, S2, nb)
                no2 = np.where(take, op, no)
                no2 = np.where(nb2 >= THETA, no2, -1)
                # 固まり具合: 残り(c2 から応手を除く)の最大を top_all で近似
                locked = nb2 >= top_all
            else:
                add = np.maximum(0, S2 - THETA)
                d = st[me] - (st[op] + add)
                no2 = np.where(d > 0, me, np.where(d < 0, op, -1))
                locked = np.zeros_like(no2, dtype=bool)
            v = ((no2 == me) * g.points).sum(axis=1) - ((no2 == op) * g.points).sum(axis=1)
            # 固まった目印は確定として重く、固まっていない目印は軽く数える
            v = 0.25 * v + ((no2 == me) & locked) @ g.points - ((no2 == op) & locked) @ g.points
            worst = v.min()
            key = round(worst * 4) * 1000 + g.s[w][no[:] == me].sum() if g.rule == "max" else worst * 1000 + g.s[w].sum()
            if key > best_key:
                best_key, best_w = key, int(w)
        return best_w


class ProbeBot(Bot):
    """語彙表を持たない遊び手(LLM を想定)のまね: 自分の『直感』(別の単語ベクトル)で目標の目印に近い語を
    上位20語から4つ思い浮かべ、3つを probe で測り(4つ目は測らずに)、本物の近さで最も得な語を置く。"""
    name = "probe"

    def __init__(self, seed=0, intuition: Table | None = None, **kw):
        super().__init__(seed, **kw)
        self.intu = intuition

    def _act(self, g):
        av = g.avail()
        # 目標: 自分が持っていない目印のうち点が高いもの(同点はランダム)
        order = sorted(range(7), key=lambda j: (g.owner[j] == self.seat, -g.points[j], self.rng.random()))
        j = order[0]
        lw = g.lm_words[j]
        T = self.intu
        q = T.PV[T.P.index(lw)]  # 直感の表での目印のベクトル
        sims = T.V @ q
        # 直感の表の語を、ゲームの語彙の番号に写す
        cand = []
        for i in np.argsort(-sims)[:60]:
            w = T.words[i]
            gi = g.t.index.get(w)
            if gi is not None and av[gi]:
                cand.append(gi)
            if len(cand) >= 20:
                break
        if not cand:
            a = np.flatnonzero(av)
            return int(a[self.rng.randrange(len(a))])
        pick = self.rng.sample(cand, min(4, len(cand)))
        probed = np.array(pick[:3])
        val, no, nb = self.eval_all(g, probed)
        key = val * 1000 + g.s[probed].sum(axis=1)
        best = int(probed[int(np.argmax(key))])
        # 4つ目(測っていない)は、測った中の最善が点を取れないときだけ賭けで使う
        if val.max() <= 0 and len(pick) == 4:
            return pick[3]
        return best


def make_bot(name, seed, intuition=None):
    return {
        "random": lambda: RandomBot(seed),
        "greedy": lambda: GreedyBot(seed),
        "lock": lambda: LockBot(seed),
        "hub": lambda: HubBot(seed),
        "spoiler": lambda: SpoilerBot(seed),
        "lookahead": lambda: LookaheadBot(seed),
        "probe": lambda: ProbeBot(seed, intuition=intuition),
    }[name]()
