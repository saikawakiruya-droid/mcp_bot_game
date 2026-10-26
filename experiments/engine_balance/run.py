"""エンジン(src/prism_garden)で、練習用ボットの総当たりを2試合1組で回し、バランスを確かめる。

使い方(リポジトリのルートで):
    python -B experiments/engine_balance/run.py --pairs 300 --procs 2

- 組の seed は --seed0(既定 1000)から順に(試算 res_prism_asymlock.md と同じ始まり。試算は 1000〜1149 の 150 seed × 席の入れ替え)
- 異なるボットの組: 各席のボットの乱数の種は試算と同じ(赤 seed*7919+1、青 seed*7919+2)
- 同じボットの組: 席の種を使うと2試合目が1試合目の鏡写しになり必ず組の引き分けになる(critique の「新しい穴1」)。
  それとは別に、2試合目だけ乱数の種を変えた版(indep)も回す
- 同時に動かすプロセスは --procs(既定 2、上限 2)
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "src")))

from prism_garden import pair_result, play_match  # noqa: E402
from prism_garden.play import default_rng_seeds  # noqa: E402

BOTS = ["random", "greedy", "diff", "look", "look20"]


def one_pair(task):
    a, b, seed, indep = task
    s1 = default_rng_seeds(seed)
    s2 = (seed * 7919 + 3, seed * 7919 + 4) if indep else s1
    g1 = play_match(seed, a, b, rng_seeds=s1)
    g2 = play_match(seed, b, a, rng_seeds=s2)
    r1, r2 = g1.result(), g2.result()
    pr = pair_result(r1, r2)
    late = []
    for g in (g1, g2):
        cum, signs = 0, []
        for x, y in g.gains:
            cum += x - y
            signs.append((cum > 0) - (cum < 0))
        last_change = 0
        for i, s in enumerate(signs):
            if s != signs[-1]:
                last_change = i + 1
        late.append(last_change)
    return {"a": a, "b": b, "seed": seed, "indep": indep, "games": [r1, r2], "pair": pr, "last_lead_change": late}


def summarize(rows):
    out = {}
    for r in rows:
        key = "%s vs %s%s" % (r["a"], r["b"], " (indep)" if r["indep"] else "")
        d = out.setdefault(key, {"pairs": 0, "games": 0, "game_a": 0, "game_b": 0, "game_draw": 0, "game_rawtie": 0,
                                 "red_win": 0, "decided": 0, "pair_a": 0, "pair_b": 0, "pair_draw": 0,
                                 "pair_margin_zero": 0, "margin_sum": 0, "late": 0})
        d["pairs"] += 1
        for g, a_color in zip(r["games"], ("red", "blue")):
            d["games"] += 1
            w = g["winner"]
            if w == "draw":
                d["game_draw"] += 1
            else:
                d["decided"] += 1
                d["red_win"] += w == "red"
                if w == a_color:
                    d["game_a"] += 1
                else:
                    d["game_b"] += 1
            d["game_rawtie"] += g["score"]["red"] == g["score"]["blue"]
        p = r["pair"]
        d["pair_" + {"A": "a", "B": "b", "draw": "draw"}[p["winner"]]] += 1
        d["pair_margin_zero"] += p["margin_a"] == 0
        d["margin_sum"] += p["margin_a"]
        d["late"] += sum(r["last_lead_change"])
    table = {}
    for k, d in out.items():
        n, g = d["pairs"], d["games"]
        table[k] = {
            "pairs": n,
            "game_A_win_%": round(100 * d["game_a"] / g, 1), "game_draw_%": round(100 * d["game_draw"] / g, 1),
            "game_B_win_%": round(100 * d["game_b"] / g, 1), "game_total_tie_%": round(100 * d["game_rawtie"] / g, 1),
            "red_win_%_of_decided": round(100 * d["red_win"] / d["decided"], 1) if d["decided"] else None,
            "pair_A_win_%": round(100 * d["pair_a"] / n, 1), "pair_draw_%": round(100 * d["pair_draw"] / n, 1),
            "pair_B_win_%": round(100 * d["pair_b"] / n, 1),
            "pair_margin_zero_%": round(100 * d["pair_margin_zero"] / n, 1),
            "pair_margin_A_mean": round(d["margin_sum"] / n, 1),
            "last_lead_change_mean": round(d["late"] / g, 2),
        }
    return table


def to_markdown(table, meta):
    cols = ["pairs", "game_A_win_%", "game_draw_%", "game_B_win_%", "game_total_tie_%", "red_win_%_of_decided",
            "pair_A_win_%", "pair_draw_%", "pair_B_win_%", "pair_margin_zero_%", "pair_margin_A_mean",
            "last_lead_change_mean"]
    lines = ["# エンジンのバランス確認(自動生成)", "", "```", json.dumps(meta, ensure_ascii=False), "```", "",
             "| A vs B | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for k, row in table.items():
        lines.append("| %s | %s |" % (k, " | ".join(str(row[c]) for c in cols)))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=300)
    ap.add_argument("--seed0", type=int, default=1000)
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--bots", default=",".join(BOTS))
    ap.add_argument("--no-self", action="store_true", help="同じボット同士の組を回さない")
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    args = ap.parse_args()
    procs = max(1, min(2, args.procs))  # 同時に動かすプロセスは2つまで
    names = args.bots.split(",")
    tasks = []
    for i, a in enumerate(names):
        for b in names[i:]:
            if args.no_self and a == b:
                continue
            for s in range(args.pairs):
                if a == b:
                    tasks.append((a, b, args.seed0 + s, False))
                    tasks.append((a, b, args.seed0 + s, True))
                else:
                    tasks.append((a, b, args.seed0 + s, False))
    t0 = time.time()
    with Pool(procs) as pool:
        rows = pool.map(one_pair, tasks, chunksize=4)
    el = time.time() - t0
    os.makedirs(args.out, exist_ok=True)
    table = summarize(rows)
    meta = {"pairs_per_combo": args.pairs, "seeds": "%d..%d" % (args.seed0, args.seed0 + args.pairs - 1), "procs": procs,
            "elapsed_sec": round(el, 1), "python": sys.version.split()[0]}
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "table": table}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as f:
        f.write(to_markdown(table, meta))
    print(to_markdown(table, meta))


if __name__ == "__main__":
    main()
