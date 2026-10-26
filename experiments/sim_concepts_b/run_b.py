"""案B 総当たり。各組み合わせ N セット(1セット = 同じシードで先後を入れ替えた2局)。
使い方: python run_b.py [N] [variant]
variant: base(資料どおり) / memory(2局目で1局目の規則を覚えている) / fix(修正版)
"""
import json
import sys
import time
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

import game_b as g

N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
VARIANT = sys.argv[2] if len(sys.argv) > 2 else "base"
NAMES = ["random", "greedy", "gambler2", "gambler4", "hider", "spam", "lookahead"]
SEED0 = 1000


def make(name, s, remember=False):
    b = g.BOTS[name](s)
    b.remember = remember
    return b


def run_set(args):
    a, b, seed = args
    # 席0 = a、席1 = b。1局目は席0が先手、2局目は席1が先手(同じシード)
    bots = [make(a, seed * 7 + 1, VARIANT == "memory"), make(b, seed * 7 + 2, VARIANT == "memory")]
    res = []
    for gi, first in enumerate((0, 1)):
        rule_seed = seed if VARIANT != "fix" else seed * 2 + gi  # fix: 2局目は別の規則
        G = g.Game(rule_seed, first=first)
        if VARIANT == "fix":
            G.max_moves = 40
        w = G.play(bots)
        res.append({
            "winner": w, "first": first, "moves": G.moves, "reason": G.end_reason,
            "mtw": G.moves_to_win, "wrong": len(G.wrong_guesses),
            "q_used": [12 - G.queries_left[0], 12 - G.queries_left[1]],
        })
        if VARIANT == "memory" and G.end_reason == "guess":
            for bt in bots:
                bt.memory_rule = G.rule
    t = [bots[0].time / max(1, bots[0].calls), bots[1].time / max(1, bots[1].calls)]
    return a, b, seed, res, t


def set_result(res):
    pts = [0.0, 0.0]
    mv = [0, 0]
    for r in res:
        w = r["winner"]
        if w == "draw":
            pts[0] += 0.5; pts[1] += 0.5
        else:
            pts[w] += 1
            mv[w] += r["mtw"] or 0
    if pts[0] != pts[1]:
        return 0 if pts[0] > pts[1] else 1
    # 当てるまでの手数の合計が少ない方(解釈: 当てなかった局は数えない→当てた側だけの手数)
    if mv[0] != mv[1] and (mv[0] > 0 and mv[1] > 0):
        return 0 if mv[0] < mv[1] else 1
    return "draw"


if __name__ == "__main__":
    tasks = [(a, b, SEED0 + i) for a in NAMES for b in NAMES for i in range(N)]
    t0 = time.time()
    with Pool(14) as p:
        out = p.map(run_set, tasks, chunksize=8)
    games = defaultdict(lambda: {"w": 0, "l": 0, "d": 0})
    sets = defaultdict(lambda: {"w": 0, "l": 0, "d": 0})
    first_win = [0, 0, 0]  # 先手勝ち, 後手勝ち, 引分
    moves, reasons, wrong = [], defaultdict(int), []
    qused = []
    times = defaultdict(list)
    seat_set = [0, 0, 0]
    for a, b, seed, res, t in out:
        times[a].append(t[0]); times[b].append(t[1])
        for r in res:
            w = r["winner"]
            moves.append(r["moves"]); reasons[r["reason"]] += 1; wrong.append(r["wrong"])
            qused += r["q_used"]
            if w == "draw":
                games[(a, b)]["d"] += 1; first_win[2] += 1
            else:
                games[(a, b)]["w" if w == 0 else "l"] += 1
                first_win[0 if w == r["first"] else 1] += 1
        sr = set_result(res)
        if sr == "draw":
            sets[(a, b)]["d"] += 1; seat_set[2] += 1
        else:
            sets[(a, b)]["w" if sr == 0 else "l"] += 1
            seat_set[sr] += 1
    summary = {
        "variant": VARIANT, "family": g.FAMILY, "private_n": g.PRIVATE_N, "N_sets_per_ordered_pair": N, "seeds": f"{SEED0}..{SEED0+N-1}",
        "n_rules": g.N_RULES, "n_all_rules": g.N_ALL_RULES,
        "games": {f"{a}|{b}": v for (a, b), v in games.items()},
        "sets": {f"{a}|{b}": v for (a, b), v in sets.items()},
        "first_mover": {"first_win": first_win[0], "second_win": first_win[1], "draw": first_win[2]},
        "set_seat": {"seat0": seat_set[0], "seat1": seat_set[1], "draw": seat_set[2]},
        "moves_mean": float(np.mean(moves)), "moves_pct": [float(x) for x in np.percentile(moves, [5, 50, 95])],
        "reasons": dict(reasons), "wrong_mean": float(np.mean(wrong)),
        "queries_used_mean": float(np.mean(qused)),
        "time_per_move_ms": {k: float(np.mean(v) * 1000) for k, v in times.items()},
        "elapsed_s": time.time() - t0,
    }
    with open(f"results/b_{VARIANT}_f{g.FAMILY}_p{g.PRIVATE_N}.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    # 表(行 = 席0の bot、列 = 席1 の bot。セットを両方向で合算した勝率)
    print("variant", VARIANT, "elapsed", round(time.time() - t0, 1))
    print("game-level: first-mover", first_win, " set seats", seat_set)
    print("moves mean", summary["moves_mean"], summary["moves_pct"], "reasons", dict(reasons), "q used", summary["queries_used_mean"])
    print("set win rate of ROW vs COL (both seatings pooled, draw=0.5)")
    print("%10s" % "", " ".join("%9s" % n for n in NAMES), "   mean")
    for a in NAMES:
        row = []
        for b in NAMES:
            s1, s2 = sets[(a, b)], sets[(b, a)]
            w = s1["w"] + s2["l"]; l = s1["l"] + s2["w"]; d = s1["d"] + s2["d"]
            row.append((w + 0.5 * d) / (w + l + d))
        print("%10s" % a, " ".join("%9.3f" % x for x in row), "  %.3f" % np.mean(row))
    print("set draw rate per pair")
    for a in NAMES:
        row = []
        for b in NAMES:
            s1, s2 = sets[(a, b)], sets[(b, a)]
            row.append((s1["d"] + s2["d"]) / (sum(s1.values()) + sum(s2.values())))
        print("%10s" % a, " ".join("%9.3f" % x for x in row))
    print("time/move ms", {k: round(v, 2) for k, v in summary["time_per_move_ms"].items()})
