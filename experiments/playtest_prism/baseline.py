import random, statistics, engine as E
def diff_move(b, locked, rng):
    ms = E.legal_moves(b, locked); rng.shuffle(ms); best=None; bk=None
    for m in ms:
        nb,_,_ = E.apply(b, m, ("x",)); r, bl = E.score(nb); k=(r-bl, r)
        if bk is None or k>bk: bk, best = k, m
    return best
def play(seed, rounds, red, rs):
    g = E.Game(seed, rounds); rng = random.Random(rs)
    while not g.finished:
        mr = E.greedy_move(g.board, g.locked, "red", rng) if red=="greedy" else diff_move(g.board, g.locked, rng)
        mb = E.greedy_move(g.board, g.locked, "blue", rng)
        g.resolve(mr, mb)
    return g.total["red"], g.total["blue"]
for seed, rounds in ((1001,8),(1002,15)):
    for red in ("greedy","diff"):
        res=[play(seed,rounds,red,s) for s in range(20)]
        print(seed, rounds, red, "red mean", statistics.mean(r for r,_ in res), "blue mean", statistics.mean(b for _,b in res), "red wins", sum(r>b for r,b in res), "/20")
