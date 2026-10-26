import numpy as np, itertools

N = 20
COST_B = {1: 4, 2: 3, 3: 2}


def birth_cost(k):
    return COST_B.get(k, 1)


def enum_rules(budget=7):
    rules = []
    births = []
    for mask in range(0, 1 << 8):
        ks = [i + 1 for i in range(8) if mask >> i & 1]
        births.append((ks, sum(birth_cost(k) for k in ks)))
    for ks, cb in births:
        if cb > budget:
            continue
        for sm in range(0, 1 << 9):
            ss = [i for i in range(9) if sm >> i & 1]
            if cb + len(ss) <= budget:
                rules.append((tuple(ks), tuple(ss)))
    return rules


def to_tables(rules):
    B = np.zeros((len(rules), 9), bool)
    S = np.zeros((len(rules), 9), bool)
    for i, (b, s) in enumerate(rules):
        for k in b:
            B[i, k] = True
        for k in s:
            S[i, k] = True
    return B, S


def nb(X):
    # X: (M,N,N) uint8 -> neighbour counts with zero padding
    P = np.pad(X, ((0, 0), (1, 1), (1, 1)))
    out = np.zeros(X.shape, np.uint8)
    for dy in range(3):
        for dx in range(3):
            if dy == 1 and dx == 1:
                continue
            out += P[:, dy:dy + N, dx:dx + N]
    return out


def lookup(tab, idx):
    # tab (M,9) bool, idx (M,N,N) uint8
    M = idx.shape[0]
    return np.take_along_axis(tab, idx.reshape(M, -1).astype(np.int64), axis=1).reshape(idx.shape)


def run(A0, B0, bA, sA, bB, sB, gens=12):
    """A0,B0: (N,N) bool. rule tables (M,9). returns final counts (M,) for A and B."""
    M = bA.shape[0]
    A = np.broadcast_to(A0.astype(np.uint8), (M, N, N)).copy()
    B = np.broadcast_to(B0.astype(np.uint8), (M, N, N)).copy()
    for _ in range(gens):
        oA = nb(A); oB = nb(B)
        keepA = (A == 1) & lookup(sA, oA) & (oB <= oA)
        keepB = (B == 1) & lookup(sB, oB) & (oA <= oB)
        emp = (A == 0) & (B == 0)
        gA = emp & lookup(bA, oA)
        gB = emp & lookup(bB, oB)
        nA = keepA | (gA & (~gB | (oA > oB)))
        nB = keepB | (gB & (~gA | (oB > oA)))
        A = nA.astype(np.uint8); B = nB.astype(np.uint8)
    return A.reshape(M, -1).sum(1).astype(np.int32), B.reshape(M, -1).sum(1).astype(np.int32)


def init_board(rng, ncells=24):
    # A: random cells in left half (cols 0..9); B: 180-degree rotation
    idx = rng.choice(N * (N // 2), size=ncells, replace=False)
    A = np.zeros((N, N), bool)
    rr, cc = idx // (N // 2), idx % (N // 2)
    A[rr, cc] = True
    B = A[::-1, ::-1].copy()
    return A, B
