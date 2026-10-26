import numpy as np, time, sys, pickle, os
from multiprocessing import Pool
from engine import *

NC = 24
ROUNDS = 6
BIRTHONCE = os.environ.get('BIRTHONCE') == '1'
rules = enum_rules()
Bt, St = to_tables(rules)
HERE = os.path.dirname(os.path.abspath(__file__))
POOLF = os.path.join(HERE, "pool.pkl")


def build_pool():
    rng = np.random.default_rng(7)
    A0, B0 = init_board(rng, NC)
    refs = rng.choice(len(rules), 12, replace=False)
    score = np.zeros(len(rules))
    for r in refs:
        M = len(rules)
        rep = lambda T: np.repeat(T[r:r + 1], M, 0)
        a, b = run(A0, B0, Bt, St, rep(Bt), rep(St))
        score += (a - b)
    order = np.argsort(-score)
    top = list(order[:500])
    rest = [i for i in rng.permutation(len(rules)) if i not in set(top)][:500]
    pool = np.array(top + rest)
    return pool, order[:500]


if os.path.exists(POOLF):
    POOL, OPEN = pickle.load(open(POOLF, "rb"))
else:
    POOL, OPEN = build_pool()
    pickle.dump((POOL, OPEN), open(POOLF, "wb"))
PB, PS = Bt[POOL], St[POOL]


def ok_open(r, used):
    if BIRTHONCE:
        return all(rules[r][0] != rules[u][0] for u in used)
    return r not in used


def margins_vs(A0, B0, opp_rule_idx):
    """margin (mine - opp) for every pool rule played as 'A' against opp rule on this board."""
    M = len(POOL)
    rep = lambda T: np.repeat(T[opp_rule_idx:opp_rule_idx + 1], M, 0)
    a, b = run(A0, B0, PB, PS, rep(Bt), rep(St))
    return (a - b).astype(float)


def pick(bot, rnd, A0, B0, used_me, my_hist, opp_hist, once, rng, mine_is_A):
    # boards are given from MY perspective (I am 'A' = left side)
    avail = np.ones(len(POOL), bool)
    if once:
        for u in used_me:
            if BIRTHONCE:
                avail &= np.array([rules[p][0] != rules[u][0] for p in POOL])
            else:
                avail &= POOL != u
    cand = np.where(avail)[0]
    if bot == "rand":
        return POOL[rng.choice(cand)]
    if bot == "fixed":
        for r in OPEN:
            if (not once) or ok_open(r, used_me):
                return r
    if bot == "br" or bot == "pred":
        if rnd == 0:
            for r in OPEN:
                if (not once) or ok_open(r, used_me):
                    return r
        target = opp_hist[-1]
        if bot == "pred":
            # predict opponent's reply to my last rule: opp plays best response to my last rule
            # (opponent's available set unknown if once; approximate with whole pool minus their history)
            my_last = my_hist[-1]
            m = margins_vs(B0, A0, my_last)  # opp as 'A' (mirrored board)
            if once:
                for u in opp_hist:
                    if BIRTHONCE:
                        m[np.array([rules[p][0] == rules[u][0] for p in POOL])] = -1e9
                    else:
                        m[POOL == u] = -1e9
            target = POOL[int(np.argmax(m))]
        m = margins_vs(A0, B0, target)
        m = np.where(avail, m, -1e9)
        return POOL[int(np.argmax(m))]
    raise ValueError(bot)


def play_match(botA, botB, seed, once):
    rng = np.random.default_rng(seed)
    brngA = np.random.default_rng(seed + 999)
    brngB = np.random.default_rng(seed + 31337)
    usedA, usedB = [], []
    sA = sB = 0
    cum = []
    for rnd in range(ROUNDS):
        A0, B0 = init_board(rng, NC)
        rA = pick(botA, rnd, A0, B0, usedA, usedA, usedB, once, brngA, True)
        rB = pick(botB, rnd, B0, A0, usedB, usedB, usedA, once, brngB, False)
        usedA.append(rA); usedB.append(rB)
        a, b = run(A0, B0, Bt[rA:rA + 1], St[rA:rA + 1], Bt[rB:rB + 1], St[rB:rB + 1])
        sA += int(a[0]); sB += int(b[0])
        cum.append((sA, sB))
    return sA, sB, cum


def play_pair(args):
    X, Y, seed, once = args
    # X as A, Y as B ; then swapped on same seed
    a1, b1, c1 = play_match(X, Y, seed, once)
    a2, b2, c2 = play_match(Y, X, seed, once)
    xs = a1 + b2
    ys = b1 + a2
    # leader after 2 rounds in match 1 (A vs B) wins?
    lead = None
    if c1[1][0] != c1[1][1] and a1 != b1:
        lead = (c1[1][0] > c1[1][1]) == (a1 > b1)
    return dict(X=X, Y=Y, xs=xs, ys=ys, m1=(a1, b1), m2=(a2, b2), lead=lead)


if __name__ == "__main__":
    once = sys.argv[1] == "once"
    nseeds = int(sys.argv[2])
    bots = ["rand", "fixed", "br", "pred"]
    jobs = []
    for i, X in enumerate(bots):
        for Y in bots[i:]:
            for s in range(nseeds):
                jobs.append((X, Y, 5000 + s, once))
    t = time.time()
    with Pool(16) as p:
        out = p.map(play_pair, jobs, chunksize=4)
    print("variant", "use-once" if once else "reuse-allowed", "time", round(time.time() - t))
    import collections
    agg = collections.defaultdict(list)
    for o in out:
        agg[(o["X"], o["Y"])].append(o)
    print("%-6s %-6s  setwinX  setdraw  matchdraw(1局)  meanmargin" % ("X", "Y"))
    allm = []
    for (X, Y), L in agg.items():
        w = sum(1 if o["xs"] > o["ys"] else 0.5 if o["xs"] == o["ys"] else 0 for o in L) / len(L)
        sd = sum(o["xs"] == o["ys"] for o in L) / len(L)
        md = sum((o["m1"][0] == o["m1"][1]) + (o["m2"][0] == o["m2"][1]) for o in L) / (2 * len(L))
        mm = np.mean([o["xs"] - o["ys"] for o in L])
        print("%-6s %-6s  %.2f    %.2f    %.2f           %+.0f" % (X, Y, w, sd, md, mm))
        if X != Y:
            allm += [o["lead"] for o in L if o["lead"] is not None]
    print("leader-after-2-of-6 wins match: %.2f (n=%d)" % (np.mean(allm), len(allm)))
