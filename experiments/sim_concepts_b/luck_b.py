"""案B: 配り運(秘密の規則+秘密のカード)の大きさ。
同じ配り(シード)で、ボットの乱数だけ変えて greedy 同士を K 回打たせ、
席0(先手)の勝率をシードごとに出す。勝率が 0 か 1 に寄るほど、配りで勝敗が決まっている。"""
import sys
import numpy as np
import game_b as g
S, K = int(sys.argv[1]), int(sys.argv[2])
bot = sys.argv[3] if len(sys.argv) > 3 else "greedy"
ps = []
for s in range(S):
    w = 0
    for k in range(K):
        G = g.Game(20000 + s, first=0)
        r = G.play([g.BOTS[bot](k * 2 + 1), g.BOTS[bot](k * 2 + 2)])
        w += 1 if r == 0 else (0.5 if r == "draw" else 0)
    ps.append(w / K)
ps = np.array(ps)
print(f"family={g.FAMILY} private={g.PRIVATE_N} bot={bot} seeds={S} reps={K}")
print("seat0 win rate mean", ps.mean().round(3))
print("share of seeds with p<=0.1 or p>=0.9 (勝敗がほぼ配りで決まる)", ((ps <= 0.1) | (ps >= 0.9)).mean().round(3))
print("var of p across seeds / total var p(1-p)", (ps.var() / (ps.mean() * (1 - ps.mean()))).round(3))
