"""案C 総当たり。1セット = 同じシード(同じ目印・点数)で先後を入れ替えた2局。
使い方: python run_c.py <table> <intuition_table> <lang> <alpha> <rule> <N> <tag> [bots(comma)]
"""
import json
import sys
import time
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

import game_c as c

TABLE, INTU, LANG, ALPHA, RULE, N, TAG = sys.argv[1:8]
ALPHA = float(ALPHA); N = int(N)
NAMES = sys.argv[8].split(",") if len(sys.argv) > 8 else ["random", "probe", "greedy", "hub", "spoiler", "lock", "lookahead"]
SEED0 = 3000

_T = _W = None
_cache = {}


def init():
    global _T, _W
    _T = c.Table(TABLE, LANG, alpha=ALPHA)
    _W = c.Table(INTU, LANG)


def get_game(seed):
    if seed not in _cache:
        if len(_cache) > 50:
            _cache.clear()
        _cache[seed] = c.Game(_T, seed, alpha=ALPHA, rule=RULE)
    return _cache[seed]


def run_set(args):
    a, b, seed = args
    g = get_game(seed)
    bots = [c.make_bot(a, seed * 7 + 1, _W), c.make_bot(b, seed * 7 + 2, _W)]
    res = []
    for first in (0, 1):
        g.first = first
        r = g.play(bots)
        r["first"] = first
        res.append(r)
    t = [bots[k].time / max(1, bots[k].calls) for k in (0, 1)]
    meta = {"landmarks": g.lm_words, "points": g.points.tolist()}
    return a, b, seed, res, t, meta


def set_winner(res):
    sc = [res[0]["score"][0] + res[1]["score"][0], res[0]["score"][1] + res[1]["score"][1]]
    if sc[0] != sc[1]:
        return 0 if sc[0] > sc[1] else 1
    tb = [res[0]["tb"][0] + res[1]["tb"][0], res[0]["tb"][1] + res[1]["tb"][1]]
    if abs(tb[0] - tb[1]) > 1e-9:
        return 0 if tb[0] > tb[1] else 1
    return "draw"


if __name__ == "__main__":
    tasks = [(a, b, SEED0 + i) for i in range(N) for a in NAMES for b in NAMES]
    t0 = time.time()
    with Pool(14, initializer=init) as p:
        out = p.map(run_set, tasks, chunksize=len(NAMES) ** 2)
    sets = defaultdict(lambda: {"w": 0, "l": 0, "d": 0})
    fm = [0, 0, 0]
    gdraw_by_score = 0
    gsame = 0
    last = []
    last_pair = defaultdict(list)
    times = defaultdict(list)
    ngames = 0
    records = []
    for a, b, seed, res, t, meta in out:
        times[a].append(t[0]); times[b].append(t[1])
        for r in res:
            ngames += 1
            w = r["winner"]
            if w == "draw":
                fm[2] += 1
            else:
                fm[0 if w == r["first"] else 1] += 1
            if r["score"][0] == r["score"][1]:
                gsame += 1
            last.append(r["last_change"])
            last_pair[(a, b)].append(r["last_change"])
            records.append({"a": a, "b": b, "seed": seed, "first": r["first"], "words": r["words"],
                            "score": r["score"], "winner": r["winner"], **meta})
        sw = set_winner(res)
        if sw == "draw":
            sets[(a, b)]["d"] += 1
        else:
            sets[(a, b)]["w" if sw == 0 else "l"] += 1
    last = np.array(last)
    lines = []
    lines.append(f"table={TABLE} intuition={INTU} alpha={ALPHA} rule={RULE} sets/ordered pair={N} seeds={SEED0}..{SEED0+N-1} games={ngames} elapsed={time.time()-t0:.0f}s")
    lines.append(f"game: first-mover wins {fm[0]}, second {fm[1]}, draw {fm[2]}; equal score (before tiebreak) {gsame/ngames:.3f}")
    lines.append(f"last ownership change move: mean {last.mean():.2f}, share <=8: {(last<=8).mean():.3f}, share <=10: {(last<=10).mean():.3f}")
    lines.append("set win rate ROW vs COL (both seatings pooled, draw=0.5)")
    lines.append("%10s " % "" + " ".join("%9s" % n for n in NAMES) + "    mean")
    for a in NAMES:
        row = []
        for b in NAMES:
            s1, s2 = sets[(a, b)], sets[(b, a)]
            w = s1["w"] + s2["l"]; l = s1["l"] + s2["w"]; d = s1["d"] + s2["d"]
            row.append((w + 0.5 * d) / max(1, w + l + d))
        lines.append("%10s " % a + " ".join("%9.3f" % x for x in row) + "   %.3f" % np.mean(row))
    lines.append("set draw rate")
    for a in NAMES:
        row = []
        for b in NAMES:
            s1, s2 = sets[(a, b)], sets[(b, a)]
            row.append((s1["d"] + s2["d"]) / max(1, sum(s1.values()) + sum(s2.values())))
        lines.append("%10s " % a + " ".join("%9.3f" % x for x in row))
    lines.append("mean last-change move per pair (row=seat0)")
    for a in NAMES:
        lines.append("%10s " % a + " ".join("%9.2f" % np.mean(last_pair[(a, b)]) for b in NAMES))
    lines.append("time/move ms " + str({k: round(float(np.mean(v)) * 1000, 2) for k, v in times.items()}))
    txt = "\n".join(lines)
    print(txt)
    open(f"results/c_{TAG}.txt", "w", encoding="utf-8").write(txt)
    json.dump(records, open(f"results/c_{TAG}_records.json", "w", encoding="utf-8"), ensure_ascii=False)
