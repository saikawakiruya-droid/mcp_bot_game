import sys, random
sys.dont_write_bytecode = True
sys.path.append(sys.argv[1])
import prism as P
import engine as E
g = P.Prism(sym=False, lock=True)
rng = random.Random(5)
bad = 0
for seed in range(1000, 1200):
    st = g.init(seed)
    b = E.init_board(seed)
    assert list(st[0]) == b, seed
    locked=set()
    for t in range(15):
        ms = E.legal_moves(b, locked)
        sm = g.moves((tuple(b), frozenset(locked), 0), 0)
        conv = lambda m: ("x",) if m[0]=="x" else m
        assert sorted(map(str,ms)) == sorted(map(str,[conv(m) for m in sm])), seed
        m0, m1 = rng.choice(ms), rng.choice(ms)
        nst, r, bl, _ = g.step((tuple(b), frozenset(locked), t), m0, m1)
        b, locked, _ = E.apply(b, m0, m1)
        assert tuple(b) == nst[0] and E.score(b) == (r, bl), seed
        if not (m0[0]=="p" and m1[0]=="p" and m0[1]==m1[1]):
            assert locked == set(nst[1]), (seed, locked, nst[1])
        else:
            locked = set(nst[1])
print("ok")
for seed in (1001,1002,1003):
    b=E.init_board(seed); print(seed, E.score(b)); print("\n".join(E.light_rows(b)))
