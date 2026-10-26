"""案C の分析。
1) ベクトルの選び方: 同じ手順(置いた語の列)を別のベクトル表で採点し直し、勝者が入れ替わる割合
2) 目印ごとの「最も近い語」上位10語が、2つのベクトル表でどれだけ一致するか
3) ハブ語: 補正係数 alpha = 0 / 0.5 / 1.0 で、目印候補(約160語)のどれだけで同じ語が最上位(=固める語)になるか
使い方: python analysis_c.py <lang> <tableA> <tableB> <records_tag>
"""
import json
import sys
from collections import Counter

import numpy as np

import game_c as c

lang, ta, tb, tag = sys.argv[1:5]
A = c.Table(ta, lang)
B = c.Table(tb, lang)
out = []
_print = print
def log(s):
    _print(s, flush=True)

# 1) 採点し直し
recs = json.load(open(f"results/c_{tag}_records.json", encoding="utf-8"))
flip = Counter(); tot = Counter()
gB_cache = {}
for r in recs:
    key = (tuple(r["landmarks"]), tuple(r["points"]))
    if not all(w in B.P for w in r["landmarks"]):
        continue
    if key not in gB_cache:
        gB_cache[key] = c.Game(B, 0, fixed=(r["landmarks"], r["points"]))
    g = gB_cache[key]
    g.reset_state()
    for seat, w in r["words"]:
        i = B.index[w]
        g.used[i] = True
        g.placed.append((seat, i))
        g.best, g.owner = g.owners_after(seat, i)
    sc = [g.score(0), g.score(1)]
    if sc[0] != sc[1]:
        wB = 0 if sc[0] > sc[1] else 1
    else:
        tbv = [g.tiebreak(0), g.tiebreak(1)]
        wB = 0 if tbv[0] > tbv[1] else (1 if tbv[1] > tbv[0] else "draw")
    pair = tuple(sorted((r["a"], r["b"])))
    tot[pair] += 1
    flip[pair] += (wB != r["winner"])
out.append(f"[1] rescoring games played on {ta} with {tb} (same words, same landmarks/points): winner changes")
allf = sum(flip.values()); allt = sum(tot.values())
out.append(f"  all games: {allf}/{allt} = {allf/allt:.3f}")
for p in sorted(tot, key=lambda p: -tot[p]):
    if p[0] != p[1] and ("random" not in p):
        out.append(f"  {p}: {flip[p]/tot[p]:.3f} (n={tot[p]})")

# 2) 上位10語の一致
common_P = [w for w in A.P if w in B.P]
ov1 = []; ov10 = []
for w in common_P:
    sa = A.V @ A.PV[A.P.index(w)]
    sb = B.V @ B.PV[B.P.index(w)]
    ta_ = [A.words[i] for i in np.argsort(-sa)[:300] if w not in A.words[i] and A.words[i] not in w and sa[i] < 0.75][:10]
    tb_ = [B.words[i] for i in np.argsort(-sb)[:300] if w not in B.words[i] and B.words[i] not in w and sb[i] < 0.75][:10]
    if not ta_ or not tb_:
        continue
    ov1.append(ta_[0] == tb_[0])
    ov10.append(len(set(ta_) & set(tb_)) / 10)
out.append(f"[2] nearest-word agreement {ta} vs {tb} over {len(common_P)} landmark candidates (raw cos, legal-ish): top1 same {np.mean(ov1):.3f}, top10 overlap {np.mean(ov10):.3f}")
ex = common_P[:6]
for w in ex:
    sa = A.V @ A.PV[A.P.index(w)]; sb = B.V @ B.PV[B.P.index(w)]
    ta_ = [A.words[i] for i in np.argsort(-sa)[:30] if w not in A.words[i] and A.words[i] not in w and sa[i] < 0.75][:5]
    tb_ = [B.words[i] for i in np.argsort(-sb)[:30] if w not in B.words[i] and B.words[i] not in w and sb[i] < 0.75][:5]
    out.append(f"  {w}: {ta}={ta_} / {tb}={tb_}")

# 3) ハブ
for T in (A, B):
    out.append(f"[3] hub analysis on {T.name}: vocab mean h={T.hbar:.3f}, sd={T.h.std():.3f}")
    cos = T.V @ T.PV.T  # (n, |P|)
    # 目印の語を含む・含まれる語、cos>=0.75 の語は各目印で除く
    ban = np.zeros_like(cos, dtype=bool)
    for j, (lw, lr) in enumerate(zip(T.P, T.Pread)):
        for i, (w, rd) in enumerate(zip(T.words, T.readings)):
            if lw in w or w in lw or (lang == "ja" and (lr in rd or rd in lr)):
                ban[i, j] = True
    ban |= cos >= 0.75
    for alpha in (0.0, 0.5, 1.0):
        s = cos - alpha * (T.h - T.hbar)[:, None]
        s = np.where(ban, -9, s)
        top1 = np.argmax(s, axis=0)
        top5 = np.argsort(-s, axis=0)[:5]
        c1 = Counter(top1.tolist()); c5 = Counter(top5.ravel().tolist())
        best1 = c1.most_common(3); best5 = c5.most_common(3)
        mh = T.h[top1].mean()
        # 全目印への近さの合計が最大の語(万能語)と、その語が θ 以上になる目印の割合
        gen = int(np.argmax(np.where(ban, 0, s).sum(axis=1)))
        out.append(f"  alpha={alpha}: top1 words distinct {len(c1)}/{len(T.P)}; most frequent top1 {[(T.words[i], n) for i, n in best1]}; "
                   f"most frequent in top5 {[(T.words[i], n) for i, n in best5]}; mean h of top1 {mh:.3f}; "
                   f"generalist '{T.words[gen]}' has s>=0.20 on {(s[gen] >= 0.2).mean():.2f} of landmarks")
        lo = np.argsort(T.h)[:5]
        out.append(f"     lowest-h words {[T.words[i] for i in lo]} get bonus +{alpha*(T.hbar - T.h[lo]).mean():.3f}")
txt = "\n".join(out)
print(txt)
open(f"results/c_analysis_{lang}_{tag}.txt", "w", encoding="utf-8").write(txt)
