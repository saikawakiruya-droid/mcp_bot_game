"""案C 修正案「語彙表のベクトルを公開しない(サーバーだけが持つ)」の試し。
全員が、自分の直感(手元の別の単語ベクトル)で候補を思い浮かべ、probe 3回で確かめてから置く。
直感の質の差(wiki の表 / 本物と同じ cc の表 / 英語の glove を使えない等)と、probe の回数の差が勝敗に出るかを見る。
使い方: python hidden_c.py N
"""
import sys
from collections import Counter
import numpy as np
import game_c as c

N = int(sys.argv[1])
T = c.Table("ja_cc_common", "ja"); Wk = c.Table("ja_wiki_common", "ja")


class ProbeK(c.ProbeBot):
    def __init__(self, seed, intuition, k=3, pool=20):
        super().__init__(seed, intuition=intuition); self.k = k; self.pool = pool

    def _act(self, g):
        av = g.avail()
        order = sorted(range(7), key=lambda j: (g.owner[j] == self.seat, -g.points[j], self.rng.random()))
        best_w, best_key = None, None
        # 上位2つの目標について候補を出し、合計 k 回 probe
        cands = []
        for j in order[:2]:
            q = self.intu.PV[self.intu.P.index(g.lm_words[j])]
            sims = self.intu.V @ q
            for i in np.argsort(-sims)[:80]:
                gi = g.t.index.get(self.intu.words[i])
                if gi is not None and av[gi] and gi not in cands:
                    cands.append(gi)
                if len(cands) >= self.pool * (1 + order.index(j)):
                    break
        if not cands:
            a = np.flatnonzero(av); return int(a[self.rng.randrange(len(a))])
        pick = cands[: self.k] if self.kw.get("ordered") else self.rng.sample(cands, min(self.k, len(cands)))
        val, _, _ = self.eval_all(g, np.array(pick))
        key = val * 1000 + g.s[pick].sum(axis=1)
        return int(pick[int(np.argmax(key))])


bots = {
    "wiki_p3": lambda s: ProbeK(s, Wk, 3),
    "wiki_p10": lambda s: ProbeK(s, Wk, 10),
    "cc_p3": lambda s: ProbeK(s, T, 3),
    "wiki_p3_top": lambda s: ProbeK(s, Wk, 3, pool=3),
}
names = list(bots)
res = Counter(); tot = Counter(); fm = [0, 0]
for i in range(N):
    g = c.Game(T, 7000 + i)
    for x in names:
        for y in names:
            if x >= y:
                continue
            sx = sy = 0; tbx = tby = 0
            for first in (0, 1):
                g.first = first
                r = g.play([bots[x](i * 3 + 1), bots[y](i * 3 + 2)])
                sx += r["score"][0]; sy += r["score"][1]; tbx += r["tb"][0]; tby += r["tb"][1]
                if r["winner"] != "draw":
                    fm[0 if r["winner"] == first else 1] += 1
            v = 1 if (sx > sy or (sx == sy and tbx > tby)) else (0.5 if sx == sy and tbx == tby else 0)
            res[(x, y)] += v; tot[(x, y)] += 1
out = [f"hidden-table test: sets per pair={N}, seeds 7000..{7000+N-1}, alpha=0.5, rule=max; game first-mover wins/second {fm}"]
for k in tot:
    out.append(f"  {k[0]} vs {k[1]}: set win rate {res[k]/tot[k]:.3f}")
print("\n".join(out)); open("results/c_hidden.txt", "w", encoding="utf-8").write("\n".join(out))
