"""Prism Garden (asymlock variant) minimal engine.

Rules: game_concepts 4章 + asymlock 修正
  - 非対称の初期盤(水晶4・鏡2を、発射行・保護マス・中央E5以外から mulberry32 で選ぶ。試算 prism.py の sym=False と同じ手順)
  - 直前のラウンドに置いた・裏返した鏡は、次のラウンドに裏返せない(両者とも)
Coordinates: columns A-I (x=0..8), rows 1-9 (y=0..8, top to bottom).
"""
from __future__ import annotations

import math
import random

N = 9
ROWS = (1, 4, 7)  # firing rows (y), i.e. rows 2,5,8
COLS = "ABCDEFGHI"
MIRROR_NAMES = {"slash": "/", "/": "/", "backslash": "\\", "\\": "\\"}
MIRROR_WORD = {"/": "slash", "\\": "backslash"}


def mulberry32(seed):
    a = seed & 0xFFFFFFFF

    def nxt():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return nxt


PROT = set()
for _y in ROWS:
    for _k in range(2):
        PROT.add(_y * N + _k)
        PROT.add((N - 1 - _y) * N + (N - 1 - _k))


def cellname(i: int) -> str:
    return COLS[i % N] + str(i // N + 1)


def parse_cell(s) -> int | None:
    if not isinstance(s, str):
        return None
    s = s.strip().upper()
    if len(s) != 2 or s[0] not in COLS or s[1] not in "123456789":
        return None
    return (int(s[1]) - 1) * N + COLS.index(s[0])


def init_board(seed: int, ncrys: int = 2, nmir: int = 1) -> list[str]:
    rnd = mulberry32(seed)
    b = ["."] * (N * N)
    cand = [i for i in range(81) if i not in PROT and (i // N) not in ROWS and i != 40]
    for k in range(len(cand) - 1, 0, -1):
        j = math.floor(rnd() * (k + 1))
        cand[k], cand[j] = cand[j], cand[k]
    for i in cand[:2 * ncrys]:
        b[i] = "#"
    for i in cand[2 * ncrys:2 * ncrys + 2 * nmir]:
        b[i] = "/" if rnd() < 0.5 else "\\"
    return b


def trace(b, x, y, dx, dy) -> set[int]:
    lit = set()
    steps = 0
    while 0 <= x < N and 0 <= y < N:
        steps += 1
        if steps > 4 * 81:
            break
        i = y * N + x
        c = b[i]
        if c == "#":
            break
        lit.add(i)
        if c == "/":
            dx, dy = -dy, -dx
        elif c == "\\":
            dx, dy = dy, dx
        x += dx
        y += dy
    return lit


def light(b):
    R, B = set(), set()
    for y in ROWS:
        R |= trace(b, 0, y, 1, 0)
        B |= trace(b, N - 1, N - 1 - y, -1, 0)
    return R, B


def score(b):
    R, B = light(b)
    return len(R - B), len(B - R)


def light_rows(b) -> list[str]:
    R, B = light(b)
    rows = []
    for y in range(N):
        s = ""
        for x in range(N):
            i = y * N + x
            if b[i] == "#":
                s += "#"
            elif i in R and i in B:
                s += "W"
            elif i in R:
                s += "R"
            elif i in B:
                s += "B"
            else:
                s += "."
        rows.append(s)
    return rows


def board_rows(b) -> list[str]:
    return ["".join(b[y * N:(y + 1) * N]) for y in range(N)]


PASS = {"action": "pass"}


def normalize(action, cell=None, mirror=None):
    """Return (move_tuple, error). move_tuple: ('x',) | ('p', i, ch) | ('f', i)"""
    a = (action or "").strip().lower() if isinstance(action, str) else ""
    if a == "pass":
        return ("x",), None
    if a == "place":
        i = parse_cell(cell)
        if i is None:
            return None, f"bad cell {cell!r} (use e.g. 'E4': column A-I + row 1-9)"
        ch = MIRROR_NAMES.get((mirror or "").strip().lower() if isinstance(mirror, str) else "")
        if ch is None:
            return None, f"bad mirror {mirror!r} (use 'slash' or 'backslash')"
        return ("p", i, ch), None
    if a == "flip":
        i = parse_cell(cell)
        if i is None:
            return None, f"bad cell {cell!r} (use e.g. 'E4')"
        return ("f", i), None
    return None, f"bad action {action!r} (use 'place', 'flip' or 'pass')"


def check_legal(b, locked, m):
    if m[0] == "x":
        return None
    i = m[1]
    if m[0] == "p":
        if i in PROT:
            return f"{cellname(i)} is a protected lens cell (no mirrors allowed)"
        if b[i] != ".":
            return f"{cellname(i)} is not empty (contains {b[i]!r})"
        return None
    if m[0] == "f":
        if b[i] not in "/\\":
            return f"{cellname(i)} has no mirror to flip (contains {b[i]!r})"
        if i in locked:
            return f"{cellname(i)} was placed/flipped last round and is locked this round"
        return None
    return "unknown"


def apply(b, m0, m1):
    nb = list(b)
    coll = False
    if m0[0] == "p" and m1[0] == "p" and m0[1] == m1[1]:
        nb[m0[1]] = "#"
        coll = True
    else:
        for m in (m0, m1):
            if m[0] == "p":
                nb[m[1]] = m[2]
            elif m[0] == "f":
                nb[m[1]] = "\\" if nb[m[1]] == "/" else "/"
    locked = {m[1] for m in (m0, m1) if m[0] in "pf"}
    if coll:
        locked = set()
    return nb, locked, coll


def legal_moves(b, locked):
    ms = [("x",)]
    for i, c in enumerate(b):
        if c == "." and i not in PROT:
            ms.append(("p", i, "/"))
            ms.append(("p", i, "\\"))
        elif c in "/\\" and i not in locked:
            ms.append(("f", i))
    return ms


def move_json(m):
    if m[0] == "x":
        return {"action": "pass"}
    if m[0] == "p":
        return {"action": "place", "cell": cellname(m[1]), "mirror": MIRROR_WORD[m[2]]}
    return {"action": "flip", "cell": cellname(m[1])}


def greedy_move(b, locked, color: str, rng: random.Random):
    """試算の greedy 相当: 相手は pass と仮定し、自分の得点が最大(同点は相手の得点が少ない方、その後ランダム)。"""
    ms = legal_moves(b, locked)
    rng.shuffle(ms)
    best, bk = None, None
    for m in ms:
        if color == "red":
            nb, _, _ = apply(b, m, ("x",))
            r, bl = score(nb)
            k = (r, -bl)
        else:
            nb, _, _ = apply(b, ("x",), m)
            r, bl = score(nb)
            k = (bl, -r)
        if bk is None or k > bk:
            bk, best = k, m
    return best


class Game:
    def __init__(self, seed: int, rounds: int):
        self.seed = seed
        self.max_rounds = rounds
        self.board = init_board(seed)
        self.initial_board = board_rows(self.board)
        self.locked: set[int] = set()
        self.round = 1  # round to be played next
        self.total = {"red": 0, "blue": 0}
        self.history: list[dict] = []

    @property
    def finished(self):
        return self.round > self.max_rounds

    def resolve(self, mr, mb):
        nb, nl, coll = apply(self.board, mr, mb)
        self.board = nb
        self.locked = nl
        r, bl = score(nb)
        self.total["red"] += r
        self.total["blue"] += bl
        rec = {"round": self.round, "red": move_json(mr), "blue": move_json(mb),
               "collision_crystal": cellname(mr[1]) if coll else None,
               "gained": {"red": r, "blue": bl}, "total": dict(self.total),
               "board": board_rows(nb), "light": light_rows(nb)}
        self.history.append(rec)
        self.round += 1
        return rec

    def winner(self):
        if not self.finished:
            return None
        a, b = self.total["red"], self.total["blue"]
        if a != b:
            return "red" if a > b else "blue"
        lr, lb = self.history[-1]["gained"]["red"], self.history[-1]["gained"]["blue"]
        if lr != lb:
            return "red" if lr > lb else "blue"
        wa = sum(1 for h in self.history if h["gained"]["red"] > h["gained"]["blue"])
        wb = sum(1 for h in self.history if h["gained"]["blue"] > h["gained"]["red"])
        if wa != wb:
            return "red" if wa > wb else "blue"
        return "draw"
