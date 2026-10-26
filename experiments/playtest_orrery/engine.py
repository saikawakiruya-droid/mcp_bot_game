"""Orrery v2 minimal engine (pure Python).

Rules (v2, 4 rings):
- 4 concentric rings (0 = inner .. 3 = outer), 12 sectors each. Sector color: 'R', 'B', '.'.
- Initial coloring from seed: sectors 0..5 random (R 35%, B 35%, empty 30%);
  sector 11-s = sector s with red/blue swapped (mirror + color swap).
- Each round both players simultaneously choose (ring, step), step in {-2,-1,1,2}.
  Same ring -> steps add. Rotation by +k moves the sector at position p to p+k.
- After rotation, for each spoke p (= position p of all rings): r = #R, b = #B.
  r > b -> red gets (r-b)^2 ; b > r -> blue gets (b-r)^2.
- 10 rounds. Higher total wins; tie -> higher last-round points; still tie -> draw.
"""
from __future__ import annotations

import random

N = 12
R = 4
T = 10
STEPS = (-2, -1, 1, 2)
MOVES = [(i, d) for i in range(R) for d in STEPS]


def make_base(seed: int) -> list[str]:
    rng = random.Random(seed)
    swap = {"R": "B", "B": "R", ".": "."}
    rings = []
    for _ in range(R):
        cells = ["."] * N
        for p in range(N // 2):
            c = rng.choices(["R", "B", "."], weights=[35, 35, 30])[0]
            cells[p] = c
            cells[N - 1 - p] = swap[c]
        rings.append("".join(cells))
    return rings


def rotate(base: list[str], offsets: list[int]) -> list[str]:
    """Current view: position p of ring i shows base[i][(p - off_i) % N]."""
    return ["".join(base[i][(p - offsets[i]) % N] for p in range(N)) for i in range(R)]


def spokes(rings: list[str]) -> list[dict]:
    out = []
    for p in range(N):
        r = sum(1 for i in range(R) if rings[i][p] == "R")
        b = sum(1 for i in range(R) if rings[i][p] == "B")
        if r > b:
            lead, pts = "red", (r - b) ** 2
        elif b > r:
            lead, pts = "blue", (b - r) ** 2
        else:
            lead, pts = "none", 0
        out.append({"pos": p, "red": r, "blue": b, "leader": lead, "points": pts})
    return out


def round_points(rings: list[str]) -> dict:
    sp = spokes(rings)
    return {"red": sum(s["points"] for s in sp if s["leader"] == "red"),
            "blue": sum(s["points"] for s in sp if s["leader"] == "blue")}


def apply(offsets: list[int], a: tuple[int, int], b: tuple[int, int]) -> list[int]:
    o = list(offsets)
    o[a[0]] = (o[a[0]] + a[1]) % N
    o[b[0]] = (o[b[0]] + b[1]) % N
    return o


def validate(ring, step) -> str | None:
    try:
        ri, st = int(ring), int(step)
    except (TypeError, ValueError):
        return "ring and step must be integers"
    if str(ring).strip() != str(ri) or str(step).strip() != str(st):
        return "ring and step must be integers"
    if not 0 <= ri < R:
        return f"ring must be 0..{R - 1}"
    if st not in STEPS:
        return "step must be one of -2, -1, 1, 2"
    return None


# ---------- practice bot: one-round matrix game, regret matching+ ----------
def payoff_matrix(base, offsets, side: str) -> list[list[float]]:
    """M[x][y]: payoff for `side` playing MOVES[x] vs opponent MOVES[y] (round points diff)."""
    m = len(MOVES)
    M = [[0.0] * m for _ in range(m)]
    for x in range(m):
        for y in range(m):
            o = apply(offsets, MOVES[x], MOVES[y])
            rp = round_points(rotate(base, o))
            d = rp["red"] - rp["blue"]
            M[x][y] = d if side == "red" else -d
    return M


def solve_mixed(M, iters=300) -> list[float]:
    m = len(M)
    Rx = [0.0] * m; Ry = [0.0] * m
    x = [1 / m] * m; y = [1 / m] * m
    sx = [0.0] * m
    for it in range(iters):
        ux = [sum(M[i][j] * y[j] for j in range(m)) for i in range(m)]
        uy = [-sum(M[i][j] * x[i] for i in range(m)) for j in range(m)]
        vx = sum(a * b for a, b in zip(x, ux)); vy = sum(a * b for a, b in zip(y, uy))
        Rx = [max(r + u - vx, 0.0) for r, u in zip(Rx, ux)]
        Ry = [max(r + u - vy, 0.0) for r, u in zip(Ry, uy)]
        s = sum(Rx); x = [r / s for r in Rx] if s > 0 else [1 / m] * m
        s = sum(Ry); y = [r / s for r in Ry] if s > 0 else [1 / m] * m
        sx = [a + (it + 1) * b for a, b in zip(sx, x)]
    t = sum(sx)
    return [a / t for a in sx]


def mixed_move(base, offsets, side: str, rng: random.Random) -> tuple[int, int]:
    p = solve_mixed(payoff_matrix(base, offsets, side))
    k = rng.choices(range(len(MOVES)), weights=p)[0]
    return MOVES[k]
