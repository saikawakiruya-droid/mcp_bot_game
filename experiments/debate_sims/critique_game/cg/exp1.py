import numpy as np, time, sys
from engine import *

rules = enum_rules()
print("rules", len(rules))
Bt, St = to_tables(rules)
rng = np.random.default_rng(1)
idx = {r: i for i, r in enumerate(rules)}
dom = idx[((1,), (2, 3, 4))]

for ncells in (12, 24):
    wins = []
    t = time.time()
    # B1/S234 vs all rules on several boards, as A (left) and as B
    res = []
    for b in range(6):
        A0, B0 = init_board(np.random.default_rng(100 + b), ncells)
        M = len(rules)
        rep = lambda T, i: np.repeat(T[i:i + 1], M, 0)
        a, bb = run(A0, B0, rep(Bt, dom), rep(St, dom), Bt, St)
        res.append(np.sign(a - bb))
    res = np.array(res)  # (boards, M)  +1 means dominant wins
    lose = (res < 0).sum(0)
    beats_dom = (res.mean(0) < 0)
    print(ncells, "cells: rules that beat B1/S234 on majority of 6 boards:", int(beats_dom.sum()),
          " rules that beat it on >=1 board:", int((lose > 0).sum()), "time", round(time.time() - t, 1))
    top = [rules[i] for i in np.argsort(res.mean(0))[:8]]
    print("  strongest counters:", top)
