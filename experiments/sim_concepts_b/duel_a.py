"""案A 規則同士の総当たり(資料 4.2「バランス調整の手順」: 種なし・1ラウンド12世代)。
段階1: 予算内の規則から 400 個を抽出(+名前のある規則)し、総当たり。初期配置はシード 4 通り。
段階2: 段階1の上位 20 規則を、予算内の全規則(15,444)と対戦させ、負けがあるかを見る。
使い方: python duel_a.py <tag> [budget] [cost_variant]
"""
import json
import sys
import time

import numpy as np

import game_a as a

TAG = sys.argv[1] if len(sys.argv) > 1 else "base"
BUDGET = int(sys.argv[2]) if len(sys.argv) > 2 else 7
COSTV = sys.argv[3] if len(sys.argv) > 3 else "base"
COSTS = {
    "base": a.BIRTH_COST,
    # 修正案: 生存条件の数にもコストの差をつける(多い数で生き残るのを高く)
    "fix": a.BIRTH_COST,
}
INIT_SEEDS = [11, 12, 13, 14]
import os


def survive_cost_ok(rule):
    return True


def duel(RB, RS, ia, ib, init_boards, chunk=40000):
    """ia, ib: 規則番号の配列(同じ長さ)。各初期配置で 12 世代。戻り値: (len, n_init) の (A − B)"""
    out = np.zeros((len(ia), len(init_boards)), dtype=np.int32)
    for k, b0 in enumerate(init_boards):
        for s in range(0, len(ia), chunk):
            x = ia[s:s + chunk]; y = ib[s:s + chunk]
            boards = np.repeat(b0[None], len(x), axis=0)
            fin = a.run_gens(boards, RB[x], RS[x], RB[y], RS[y])
            out[s:s + chunk, k] = (fin == 1).sum(axis=(1, 2)) - (fin == 2).sum(axis=(1, 2))
    return out


if __name__ == "__main__":
    t0 = time.time()
    rules = a.enumerate_rules(BUDGET)  # コスト表は環境変数 A_COST で切り替え
    RB, RS = a.rule_arrays(rules)
    rng = np.random.default_rng(0)
    named = [((3,), (2, 3)), ((3, 6), (2, 3)), ((3,), (2, 3, 4)), ((1,), (2, 3, 4)), ((2,), (3, 4, 5, 6)),
             ((3,), (4, 5, 6, 7, 8)), ((4, 5, 6, 7, 8), (8,)), ((), tuple(range(7)))]
    named = [r for r in named if r in rules]
    pick = list(rng.choice(len(rules), 400, replace=False))
    pick = list(dict.fromkeys([rules.index(r) for r in named] + [int(x) for x in pick]))
    n = len(pick)
    init_boards = [a.initial(s) for s in INIT_SEEDS]
    I, J = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    ia = np.array(pick)[I.ravel()]; ib = np.array(pick)[J.ravel()]
    m = duel(RB, RS, ia, ib, init_boards).reshape(n, n, len(INIT_SEEDS))
    tot = m.sum(axis=2)
    win = (tot > 0).astype(float) + 0.5 * (tot == 0)
    np.fill_diagonal(win, np.nan)
    wr = np.nanmean(win, axis=1)
    order = np.argsort(-wr)
    lines = [f"budget={BUDGET} A_COST={os.environ.get('A_COST','base')} A_NINIT={a.N_INIT} A_SEEDHALF={a.SEED_HALF} rules={len(rules)} sample={n} init seeds={INIT_SEEDS} (12 gens, no seeds)"]
    lines.append(f"stage1 draws (exact equal cells) share: {float((tot == 0)[~np.eye(n, dtype=bool)].mean()):.3f}")
    lines.append("stage1 top 15 by win rate (rule, win rate, min margin vs sample)")
    for i in order[:15]:
        lines.append(f"  {a.rule_str(rules[pick[i]])}  {wr[i]:.3f}  min margin {int(np.delete(tot[i], i).min())}")
    named_idx = [pick.index(rules.index(r)) for r in named]
    lines.append("named rules: " + ", ".join(f"{a.rule_str(rules[pick[i]])}={wr[i]:.3f}" for i in named_idx))
    # 循環(じゃんけん構造): 上位 30 の中の非推移的な三つ組の数
    top = order[:30]
    W = (tot[np.ix_(top, top)] > 0)
    cyc = 0
    for x in range(30):
        for y in range(30):
            if W[x, y]:
                for z in range(30):
                    if W[y, z] and W[z, x]:
                        cyc += 1
    lines.append(f"intransitive triples among top30 (counted x3): {cyc}")
    unbeaten_sample = [i for i in range(n) if (np.delete(tot[i], i) >= 0).all()]
    lines.append(f"rules never losing to anyone in sample: {len(unbeaten_sample)} " + ", ".join(a.rule_str(rules[pick[i]]) for i in unbeaten_sample[:10]))
    # 段階2: 上位20 と全規則
    top20 = [pick[i] for i in order[:20]]
    allr = np.arange(len(rules))
    lines.append("stage2: top20 vs ALL rules (A=top rule; margin summed over 4 inits)")
    best_overall = None
    for r in top20:
        mm = duel(RB, RS, np.full(len(rules), r), allr, init_boards).sum(axis=1)
        mm[r] = 0
        losses = int((mm < 0).sum()); draws = int((mm == 0).sum()) - 1
        beaters = [a.rule_str(rules[x]) for x in np.argsort(mm)[:3] if mm[x] < 0]
        lines.append(f"  {a.rule_str(rules[r])}: loses to {losses}/{len(rules)-1}, draws {draws}, worst opp {beaters}")
    lines.append(f"elapsed {time.time()-t0:.0f}s")
    txt = "\n".join(lines)
    print(txt)
    open(f"results/a_duel_{TAG}.txt", "w", encoding="utf-8").write(txt)
    json.dump({"rules": [a.rule_str(rules[p]) for p in pick], "order": [int(x) for x in order],
               "top_rules": [list(map(list, rules[pick[i]])) for i in order[:300]]},
              open(f"results/a_duel_{TAG}.json", "w"))
