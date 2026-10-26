"""案C: 組み合わせごとの先手の勝率と、点数の分布(記録から集計)"""
import json, sys
from collections import Counter, defaultdict
tag = sys.argv[1]
recs = json.load(open(f"results/c_{tag}_records.json", encoding="utf-8"))
fw = defaultdict(lambda: [0, 0, 0]); sc = defaultdict(Counter)
for r in recs:
    k = (r["a"], r["b"]) if r["first"] == 0 else (r["b"], r["a"])  # (先手bot, 後手bot)
    w = r["winner"]
    fw[k][2 if w == "draw" else (0 if w == r["first"] else 1)] += 1
    f = r["first"]; sc[k][(r["score"][f], r["score"][1 - f])] += 1
out = [f"{tag}: first-mover game win rate by (first bot, second bot)"]
for k in sorted(fw):
    if k[0] in ("random", "probe") or k[1] in ("random", "probe"):
        continue
    v = fw[k]
    out.append(f"  {k}: first wins {v[0]/sum(v):.3f} (n={sum(v)}), top scores {sc[k].most_common(3)}")
print("\n".join(out)); open(f"results/c_{tag}_firstmove.txt", "w", encoding="utf-8").write("\n".join(out))
