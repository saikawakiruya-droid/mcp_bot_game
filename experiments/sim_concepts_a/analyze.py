"""out_*.json を読み、表(Markdown)を出す。 py -3 analyze.py out_prism_base.json [bot順]"""
import json
import sys
from collections import Counter
import common as C


def main():
    fn = sys.argv[1]
    res = json.load(open(fn, encoding="utf-8"))
    names = []
    for an, bn, aside, rec in res:
        for x in (an, bn):
            if x not in names:
                names.append(x)
    if len(sys.argv) > 2:
        names = sys.argv[2].split(",")
    summ = C.summarize(res, names)
    print("## 勝率表 (行のボットの勝率 %, 括弧は引き分け %)")
    print(C.table_winrate(summ, names))
    print()
    print("## 詳細")
    print(C.table_details(summ, None))
    print()
    # 1手の時間
    tm = {}
    for an, bn, aside, rec in res:
        for side, nm in ((aside, an), (1 - aside, bn)):
            tm.setdefault(nm, []).extend(rec["times"][side])
    print("## 1手の判定時間 (ms)")
    print("| ボット | 平均 | 最大 |")
    print("|---|---|---|")
    for nm in names:
        xs = tm[nm]
        print("| %s | %.2f | %.1f |" % (nm, 1000 * sum(xs) / len(xs), 1000 * max(xs)))
    print()
    # 1ラウンドの得点の幅
    allg = []
    for an, bn, aside, rec in res:
        for a, b in rec["gains"]:
            allg.extend([a, b])
    st = C.stats_list(allg)
    print("1ラウンドの得点(1人分): ", {k: round(v, 1) for k, v in st.items()})
    # 鞍点
    sad = Counter()
    sup = []
    for an, bn, aside, rec in res:
        for side, nm in ((aside, an), (1 - aside, bn)):
            c = rec["ctx"][side]
            for v in c.get("saddle", []):
                sad[(nm, v)] += 1
            sup.extend(c.get("support", []))
    if sad:
        print("候補行列に純粋戦略の鞍点があった割合:")
        for nm in names:
            t, f = sad[(nm, True)], sad[(nm, False)]
            if t + f:
                print("  %s: %.1f%% (%d 局面)" % (nm, 100 * t / (t + f), t + f))
    if sup:
        print("mixed の支持(確率5%%超の手の数) 平均 %.2f" % (sum(sup) / len(sup)))
    if res and "max_steps" in res[0][3]:
        print("試合中の光線1本の最大ステップ:", max(r[3]["max_steps"] for r in res))
    # 手の種類
    if res and "kinds" in res[0][3]["extra"]:
        kc = {}
        for an, bn, aside, rec in res:
            for k0, k1 in rec["extra"]["kinds"]:
                for side, k in ((0, k0), (1, k1)):
                    nm = an if side == aside else bn
                    kc.setdefault(nm, Counter())[k] += 1
        print("手の種類 (p=置く f=裏返す x=パス):")
        for nm in names:
            c = kc[nm]
            t = sum(c.values())
            print("  %s: " % nm + ", ".join("%s %.0f%%" % (k, 100 * v / t) for k, v in sorted(c.items())))

    # 真偽値の extra(merged, cancel, same_flip など)の率と、0対0のラウンドの率
    bk = {}
    zz = {}
    for an, bn, aside, rec in res:
        for k, v in rec["extra"].items():
            if v and isinstance(v[0], bool):
                d = bk.setdefault(k, {}).setdefault((an, bn), [0, 0])
                d[0] += sum(v); d[1] += len(v)
        d = zz.setdefault((an, bn), [0, 0])
        d[0] += sum(1 for a, b in rec["gains"] if a == 0 and b == 0); d[1] += len(rec["gains"])
    for k, dd in bk.items():
        print("%s の率 (%%/ラウンド): " % k + ", ".join("%s-%s %.1f" % (a, b, 100 * x / n) for (a, b), (x, n) in dd.items()))
    print("0対0 のラウンドの率 (%): " + ", ".join("%s-%s %.1f" % (a, b, 100 * x / n) for (a, b), (x, n) in zz.items()))
    if res and "str" in res[0][3]["extra"]:
        sc = {}
        for an, bn, aside, rec in res:
            for s0, s1 in rec["extra"]["str"]:
                for side, v in ((0, s0), (1, s1)):
                    nm = an if side == aside else bn
                    sc.setdefault(nm, Counter())[v] += 1
        print("井戸の強さの選択:")
        for nm in names:
            c = sc[nm]; t = sum(c.values())
            print("  %s: " % nm + ", ".join("強さ%d %.0f%%" % (k, 100 * v / t) for k, v in sorted(c.items())))


def pairs(fn, names=None):
    """同じシードで色を入れ替えた2試合を1組として、Aの合計差で勝敗を数える。"""
    res = json.load(open(fn, encoding="utf-8"))
    out = {}
    for k in range(0, len(res) - 1, 2):
        a1, b1, s1, r1 = res[k]
        a2, b2, s2, r2 = res[k + 1]
        assert (a1, b1) == (a2, b2) and s1 == 0 and s2 == 1
        m = (r1["tot"][0] - r1["tot"][1]) + (r2["tot"][1] - r2["tot"][0])
        d = out.setdefault((a1, b1), [0, 0, 0])
        d[0 if m > 0 else (1 if m < 0 else 2)] += 1
    print("| 組 (A vs B) | 組数 | A勝 % | B勝 % | 引分 % |")
    print("|---|---|---|---|---|")
    for (a, b), d in out.items():
        n = sum(d)
        if names and (a not in names or b not in names):
            continue
        print("| %s vs %s | %d | %.1f | %.1f | %.1f |" % (a, b, n, 100 * d[0] / n, 100 * d[1] / n, 100 * d[2] / n))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "pairs":
        pairs(sys.argv[1])
    else:
        main()

