"""共通: 同時手番ゲームの汎用ボット・対戦・集計(標準ライブラリのみ)。

ゲームオブジェクトに求めるもの:
  g.rounds            ラウンド数
  g.init(seed)        初期状態
  g.moves(s, p)       プレイヤー p (0=赤, 1=青) の合法手のリスト
  g.NULL              「相手が何もしない」を表す手(preview 用。合法手でなくてもよい)
  g.step(s, m0, m1)   -> (新状態, 赤の得点, 青の得点, info dict)  info["collision"] は衝突の有無
  g.tiebreak(rec)     任意。同点時の勝者 (0/1/None) を返す
"""
import random
import time
import math
import json
import sys
from multiprocessing import Pool


# ---------------- 評価の補助 ----------------

def ev(g, s, p, mine, theirs):
    m0, m1 = (mine, theirs) if p == 0 else (theirs, mine)
    _, a, b, _ = g.step(s, m0, m1)
    return (a, b) if p == 0 else (b, a)


def _argbest(items, key, rng):
    items = list(items)
    rng.shuffle(items)
    best = None
    bk = None
    for it in items:
        k = key(it)
        if bk is None or k > bk:
            bk, best = k, it
    return best


# ---------------- 汎用ボット ----------------

def bot_random(g, s, p, rng, ctx):
    return rng.choice(g.moves(s, p))


def bot_greedy(g, s, p, rng, ctx):
    """自分の即時の得点が最大(相手は何もしないと仮定)。同点は相手の得点が少ない方、その後ランダム。"""
    def key(m):
        a, b = ev(g, s, p, m, g.NULL)
        return (a, -b)
    return _argbest(g.moves(s, p), key, rng)


def bot_spoil(g, s, p, rng, ctx):
    """相手の即時の得点が最小(相手は何もしないと仮定)。同点は自分の得点が多い方。"""
    def key(m):
        a, b = ev(g, s, p, m, g.NULL)
        return (-b, a)
    return _argbest(g.moves(s, p), key, rng)


def bot_diff(g, s, p, rng, ctx):
    """自分 − 相手 の即時の差が最大(相手は何もしないと仮定)。"""
    def key(m):
        a, b = ev(g, s, p, m, g.NULL)
        return (a - b, a)
    return _argbest(g.moves(s, p), key, rng)


def _top_moves(g, s, p, rng, k):
    ms = g.moves(s, p)
    rng.shuffle(ms)
    scored = []
    for m in ms:
        a, b = ev(g, s, p, m, g.NULL)
        scored.append((a - b, a, m))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    top = [t[2] for t in scored[:k]]
    return top, ms


def payoff_matrix(g, s, p, k):
    rng = random.Random(0)
    mine, my_all = _top_moves(g, s, p, rng, k)
    theirs, th_all = _top_moves(g, s, 1 - p, rng, k)
    # 何もしない手(pass)が合法なら必ず入れる
    if g.NULL in my_all and g.NULL not in mine:
        mine.append(g.NULL)
    if g.NULL in th_all and g.NULL not in theirs:
        theirs.append(g.NULL)
    M = []
    for mm in mine:
        row = []
        for tm in theirs:
            a, b = ev(g, s, p, mm, tm)
            row.append(a - b)
        M.append(row)
    return mine, theirs, M


def solve_zero_sum(M, iters=400):
    """後悔最小化(regret matching+)で零和行列ゲームの近似均衡を求める。行プレイヤーが最大化。"""
    n, m = len(M), len(M[0])
    rr = [0.0] * n
    rc = [0.0] * m
    sr = [0.0] * n
    sc = [0.0] * m
    for t in range(1, iters + 1):
        pr = [max(x, 0.0) for x in rr]
        z = sum(pr)
        pr = [x / z for x in pr] if z > 0 else [1.0 / n] * n
        pc = [max(x, 0.0) for x in rc]
        z = sum(pc)
        pc = [x / z for x in pc] if z > 0 else [1.0 / m] * m
        # 行の各純粋戦略の期待値
        ur = [sum(M[i][j] * pc[j] for j in range(m)) for i in range(n)]
        uc = [-sum(M[i][j] * pr[i] for i in range(n)) for j in range(m)]
        vr = sum(ur[i] * pr[i] for i in range(n))
        vc = sum(uc[j] * pc[j] for j in range(m))
        for i in range(n):
            rr[i] = max(rr[i] + ur[i] - vr, 0.0)
            sr[i] += pr[i] * t
        for j in range(m):
            rc[j] = max(rc[j] + uc[j] - vc, 0.0)
            sc[j] += pc[j] * t
    zr, zc = sum(sr), sum(sc)
    pr = [x / zr for x in sr]
    pc = [x / zc for x in sc]
    val = sum(M[i][j] * pr[i] * pc[j] for i in range(n) for j in range(m))
    return pr, pc, val


def pure_saddle(M):
    """純粋戦略の鞍点があるか: maximin == minimax"""
    maximin = max(min(r) for r in M)
    minimax = min(max(M[i][j] for i in range(len(M))) for j in range(len(M[0])))
    return maximin == minimax, maximin, minimax


def make_look(k):
    def bot_look(g, s, p, rng, ctx):
        """1手先読み: 自分の候補 × 相手の候補(各 k 手+pass)の差の行列で、最悪の場合が最大の手(マキシミン)。"""
        mine, theirs, M = payoff_matrix(g, s, p, k)
        best = None
        bk = None
        idx = list(range(len(mine)))
        rng.shuffle(idx)
        for i in idx:
            v = (min(M[i]), sum(M[i]))
            if bk is None or v > bk:
                bk, best = v, mine[i]
        ctx.setdefault("saddle", []).append(pure_saddle(M)[0])
        return best
    return bot_look


def make_mixed(k, iters=300):
    def bot_mixed(g, s, p, rng, ctx):
        """混合戦略: 同じ行列の零和ゲームの近似均衡から手を抽選する。"""
        mine, theirs, M = payoff_matrix(g, s, p, k)
        pr, pc, val = solve_zero_sum(M, iters)
        sad = pure_saddle(M)[0]
        ctx.setdefault("saddle", []).append(sad)
        ctx.setdefault("support", []).append(sum(1 for x in pr if x > 0.05))
        r = rng.random()
        acc = 0.0
        for i, x in enumerate(pr):
            acc += x
            if r <= acc:
                return mine[i]
        return mine[-1]
    return bot_mixed


# ---------------- 対戦 ----------------

def play(g, bots, seed, record_moves=False, rng_seed=None):
    """bots = (赤のボット関数, 青のボット関数)"""
    s = g.init(seed)
    tot = [0, 0]
    gains = []
    coll = 0
    times = [[], []]
    ctxs = [{}, {}]
    rs = seed if rng_seed is None else rng_seed
    rngs = [random.Random(rs * 7919 + 1), random.Random(rs * 7919 + 2)]
    moves = []
    extra = {}
    for r in range(g.rounds):
        ms = []
        for p in (0, 1):
            t0 = time.perf_counter()
            m = bots[p](g, s, p, rngs[p], ctxs[p])
            times[p].append(time.perf_counter() - t0)
            ms.append(m)
        s, a, b, info = g.step(s, ms[0], ms[1])
        ctxs[0]["opp_last"] = ms[1]
        ctxs[1]["opp_last"] = ms[0]
        tot[0] += a
        tot[1] += b
        gains.append((a, b))
        if info.get("collision"):
            coll += 1
        for k, v in info.items():
            if k != "collision":
                extra.setdefault(k, []).append(v)
        if record_moves:
            moves.append(ms)
    rec = {"tot": tot, "gains": gains, "coll": coll, "times": times, "extra": extra}
    if tot[0] > tot[1]:
        w = 0
    elif tot[1] > tot[0]:
        w = 1
    else:
        w = g.tiebreak(rec) if hasattr(g, "tiebreak") else None
    rec["winner"] = w
    rec["rawtie"] = tot[0] == tot[1]
    rec["ctx"] = [{k: v for k, v in c.items()} for c in ctxs]
    if record_moves:
        rec["moves"] = moves
    return rec


# ---------------- 集計 ----------------

def summarize(results, names):
    """results: list of (a_name, b_name, a_side, rec)  a_side = A が赤なら0"""
    out = {}
    for an, bn, aside, rec in results:
        key = (an, bn)
        d = out.setdefault(key, {"n": 0, "awin": 0, "bwin": 0, "draw": 0, "rawtie": 0,
                                 "redwin": 0, "margins": [], "totals": [], "coll": 0, "rounds": 0,
                                 "late_lead_change": [], "leader_at_2_3_wins": 0, "leader_at_2_3_n": 0,
                                 "leader_at_half_wins": 0, "leader_at_half_n": 0})
        d["n"] += 1
        w = rec["winner"]
        if w is None:
            d["draw"] += 1
        elif w == aside:
            d["awin"] += 1
        else:
            d["bwin"] += 1
        if w == 0:
            d["redwin"] += 1
        if rec["rawtie"]:
            d["rawtie"] += 1
        a_tot = rec["tot"][aside]
        b_tot = rec["tot"][1 - aside]
        d["margins"].append(a_tot - b_tot)
        d["totals"].extend(rec["tot"])
        d["coll"] += rec["coll"]
        R = len(rec["gains"])
        d["rounds"] += R
        # 先行の推移
        cum = 0
        signs = []
        for a, b in rec["gains"]:
            cum += a - b
            signs.append((cum > 0) - (cum < 0))
        final = signs[-1]
        last_change = 0
        for i in range(R):
            if signs[i] != final:
                last_change = i + 1
        d["late_lead_change"].append(last_change)
        for frac, kk in ((2 / 3, "leader_at_2_3"), (0.5, "leader_at_half")):
            i = max(0, int(math.ceil(R * frac)) - 1)
            if signs[i] != 0 and w is not None:
                d[kk + "_n"] += 1
                leader = 0 if signs[i] > 0 else 1
                if leader == w:
                    d[kk + "_wins"] += 1
    return out


def pct(x, n):
    return 100.0 * x / n if n else float("nan")


def table_winrate(summ, names):
    """行のボットが列のボットに勝った率(%) / 引き分け率"""
    lines = ["| 行→列 | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for a in names:
        cells = []
        for b in names:
            d = summ.get((a, b))
            if d is None:
                d2 = summ.get((b, a))
                if d2 is None:
                    cells.append("-")
                    continue
                cells.append("%.0f (引%.0f)" % (pct(d2["bwin"], d2["n"]), pct(d2["draw"], d2["n"])))
            else:
                cells.append("%.0f (引%.0f)" % (pct(d["awin"], d["n"]), pct(d["draw"], d["n"])))
        lines.append("| %s | %s |" % (a, " | ".join(cells)))
    return "\n".join(lines)


def stats_list(xs):
    xs = sorted(xs)
    n = len(xs)
    mean = sum(xs) / n
    sd = (sum((x - mean) ** 2 for x in xs) / n) ** 0.5
    return {"min": xs[0], "p10": xs[n // 10], "med": xs[n // 2], "p90": xs[(9 * n) // 10], "max": xs[-1],
            "mean": mean, "sd": sd}


def table_details(summ, rounds):
    lines = ["| 組み合わせ (A vs B) | 試合数 | A勝 % | B勝 % | 引分 % | 合計同点 % | 赤勝 % | Aの差 平均(sd) | 合計点 min/中央/max | 衝突/ラウンド % | 最後の逆転ラウンド 平均 | 半分時点の先行者が勝つ % | 2/3時点の先行者が勝つ % |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (a, b), d in summ.items():
        m = stats_list(d["margins"])
        t = stats_list(d["totals"])
        llc = sum(d["late_lead_change"]) / len(d["late_lead_change"])
        lines.append("| %s vs %s | %d | %.1f | %.1f | %.1f | %.1f | %.1f | %+.1f (%.1f) | %d/%d/%d | %.1f | %.1f | %.0f | %.0f |" % (
            a, b, d["n"], pct(d["awin"], d["n"]), pct(d["bwin"], d["n"]), pct(d["draw"], d["n"]),
            pct(d["rawtie"], d["n"]), pct(d["redwin"], d["n"] - d["draw"]) if d["n"] - d["draw"] else float("nan"),
            m["mean"], m["sd"], t["min"], t["med"], t["max"],
            pct(d["coll"], d["rounds"]), llc,
            pct(d["leader_at_half_wins"], d["leader_at_half_n"]),
            pct(d["leader_at_2_3_wins"], d["leader_at_2_3_n"])))
    return "\n".join(lines)


def run_tournament(worker, tasks, procs=16):
    with Pool(procs) as pool:
        return pool.map(worker, tasks, chunksize=1)
