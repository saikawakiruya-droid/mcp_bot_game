"""案A 総当たり(6ラウンドの通しの試合)。1セット = 同じシードで A/B の色(席)を入れ替えた2局。
使い方: python run_a.py <N> <tag> [cost_variant]
候補を絞ったボット(brute/spoiler/robust)は、duel_a.py の上位300規則+それらに勝つ規則を候補にする。
"""
import json
import sys
import time
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

import game_a as a

N = int(sys.argv[1]) if len(sys.argv) > 1 else 1; TAG = sys.argv[2] if len(sys.argv) > 2 else "x"
COSTV = sys.argv[3] if len(sys.argv) > 3 else "base"
SEED0 = 5000
NAMES = ["random", "b3s23", "fixedB1S234", "preview3", "brute", "spoiler", "robust"]

_g = {}


def init():
    rules = a.enumerate_rules()
    RB, RS = a.rule_arrays(rules)
    d = json.load(open(f"results/a_duel_{COSTV}.json"))
    top = [(tuple(r[0]), tuple(r[1])) for r in d["top_rules"]]
    extra = [((1, 3, 4), ()), ((1, 3), (3,)), ((1, 2), ()), ((1, 3), (2,)), ((1,), (1, 2, 3)), ((1, 4), (2, 3)),
             ((3,), (2, 3)), ((1,), (2, 3, 4))]
    pool = [rules.index(r) for r in dict.fromkeys(top + extra) if r in rules]
    _g.update(rules=rules, RB=RB, RS=RS, pool=pool)


def fix_cost(r):
    return sum(a.FIX_BIRTH_COST[k] for k in r[0]) + len(r[1])


class PoolBrute(a.BruteBot):
    def _act(self, g, rnd):
        seeds = self.seeds_cluster(g)
        cand = _g["pool"]
        mine, theirs = self.evaluate(g, cand, self.opp_last_rule(g), seeds)
        return cand[int(np.argmax(mine * 1000 - theirs))], seeds


class PoolSpoiler(a.SpoilerBot):
    def _act(self, g, rnd):
        seeds = self.seeds_cluster(g)
        cand = _g["pool"]
        mine, theirs = self.evaluate(g, cand, self.opp_last_rule(g), seeds)
        return cand[int(np.argmax(-theirs * 1000 + mine))], seeds


def make(name, seed):
    rules = _g["rules"]
    if name == "random":
        return a.RandomBot(seed)
    if name == "b3s23":
        return a.StandardBot(seed)
    if name == "fixedB1S234":
        r = ((1,), (2, 3, 4)) if ((1,), (2, 3, 4)) in rules else rules[_g["pool"][0]]
        return a.FixedBot(seed, rule=r)
    if name == "preview3":
        return a.PreviewBot(seed)
    if name == "brute":
        return PoolBrute(seed)
    if name == "spoiler":
        return PoolSpoiler(seed)
    if name == "robust":
        return a.RobustBot(seed, strong=_g["pool"], K=12, M=80)


def run_set(args):
    x, y, seed = args
    out = []
    times = defaultdict(list)
    for swap in (0, 1):
        names = (x, y) if swap == 0 else (y, x)
        b1, b2 = make(names[0], seed * 7 + 1), make(names[1], seed * 7 + 2)
        g = a.Game(seed, _g["rules"], _g["RB"], _g["RS"])
        w = g.play(b1, b2)
        # x の視点の結果
        wx = w if w == "draw" else (w == 0) == (swap == 0)
        tot_x = g.total[0] if swap == 0 else g.total[1]
        tot_y = g.total[1] if swap == 0 else g.total[0]
        sc = g.scores
        lead2 = np.sign((sc[0][0] + sc[1][0]) - (sc[0][1] + sc[1][1]))
        zero = any(s[0] == 0 or s[1] == 0 for s in sc[:3])
        full = max(s[0] + s[1] for s in sc)
        out.append({"wx": wx, "tx": tot_x, "ty": tot_y, "lead2": int(lead2), "w": w, "zero_by_r3": zero, "maxfill": int(full),
                    "rules": [(a.rule_str(g.rules[p]), a.rule_str(g.rules[q])) for p, q in g.hist]})
        times[names[0]].append(b1.time / max(1, b1.calls)); times[names[1]].append(b2.time / max(1, b2.calls))
    return x, y, seed, out, dict(times)


if __name__ == "__main__":
    tasks = [(x, y, SEED0 + i) for i in range(N) for xi, x in enumerate(NAMES) for y in NAMES[xi:]]
    t0 = time.time()
    with Pool(12, initializer=init) as p:
        res = p.map(run_set, tasks, chunksize=2)
    sets = defaultdict(lambda: [0, 0, 0])
    gdraw = 0; ng = 0; lead_ok = 0; lead_n = 0; zero = 0; seat = [0, 0, 0]
    times = defaultdict(list); fills = []
    rulecount = defaultdict(int)
    for x, y, seed, out, tm in res:
        for k, v in tm.items():
            times[k] += v
        sx = sum(o["tx"] for o in out); sy = sum(o["ty"] for o in out)
        r = 0 if sx > sy else (1 if sy > sx else 2)
        sets[(x, y)][r] += 1
        for o in out:
            ng += 1
            if o["w"] == "draw":
                gdraw += 1; seat[2] += 1
            else:
                seat[o["w"]] += 1
                if o["lead2"] != 0:
                    lead_n += 1
                    lead_ok += (o["lead2"] > 0) == (o["w"] == 0)
            zero += o["zero_by_r3"]
            fills.append(o["maxfill"])
            if x == "brute" and y == "brute":
                for ra, rb in o["rules"]:
                    rulecount[ra] += 1; rulecount[rb] += 1
    lines = [f"duel={COSTV} A_COST={a.COST_FIX} A_NINIT={a.N_INIT} A_SEEDHALF={a.SEED_HALF} sets per pair={N} seeds={SEED0}..{SEED0+N-1} games={ng} elapsed={time.time()-t0:.0f}s",
             f"game draws {gdraw/ng:.3f}; color A wins {seat[0]}, B wins {seat[1]}, draws {seat[2]}",
             f"leader after round 2 wins the game: {lead_ok/max(1,lead_n):.3f} (n={lead_n})",
             f"someone at 0 cells within rounds 1-3: {zero/ng:.3f}; mean max fill {np.mean(fills):.0f}/400, share >=380: {np.mean(np.array(fills)>=380):.3f}",
             "set win rate ROW vs COL (draw=0.5)",
             "%12s " % "" + " ".join("%11s" % n for n in NAMES) + "    mean"]
    for x in NAMES:
        row = []
        for y in NAMES:
            if (x, y) in sets:
                w, l, d = sets[(x, y)]
            else:
                l, w, d = sets[(y, x)]
            row.append((w + 0.5 * d) / max(1, w + l + d))
        lines.append("%12s " % x + " ".join("%11.3f" % v for v in row) + "   %.3f" % np.mean(row))
    lines.append("set draw rate: " + ", ".join(f"{x}-{y}:{v[2]/max(1,sum(v)):.2f}" for (x, y), v in sets.items() if v[2]))
    lines.append("time/round ms " + str({k: round(float(np.mean(v)) * 1000, 1) for k, v in times.items()}))
    lines.append("brute vs brute most used rules: " + str(sorted(rulecount.items(), key=lambda t: -t[1])[:8]))
    txt = "\n".join(lines)
    print(txt)
    open(f"results/a_games_{TAG}.txt", "w", encoding="utf-8").write(txt)
