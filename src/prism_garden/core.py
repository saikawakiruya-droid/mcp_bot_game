"""プリズム・ガーデンのルールの核(状態を持たない関数だけ)。

内部の表現(試算 experiments/sim_concepts_a/prism.py の asymlock 版と同じ):
- 盤: 長さ 81 のタプル。添字は i = y*9 + x(x=0..8 が列 A..I、y=0..8 が行 1..9)
  中身は "." 空き / "/" 鏡(slash) / "\\" 鏡(backslash) / "#" 水晶
- 手: ("x",) パス / ("p", i, "/" または "\\") 置く / ("f", i) 裏返す
- ロック: 次のラウンドに裏返せないマスの frozenset

外向き(JSON)の表現は moves.py と match.py が作る。
"""
from __future__ import annotations

import math

N = 9
CELLS = N * N
COLS = "ABCDEFGHI"
FIRING_ROWS = (1, 4, 7)  # 発射行の y(行 2・5・8)
LENS = 2  # 各発射口から何マスを保護マスにするか
INIT_CRYSTALS = 4  # 初期の水晶の数
INIT_MIRRORS = 2  # 初期の鏡の数
CENTER = 40  # E5
MAX_STEPS = 4 * CELLS  # 光線1本の打ち切り(可逆なので実際には届かない)
DEFAULT_ROUNDS = 15

SLASH = "/"
BACKSLASH = "\\"
EMPTY = "."
CRYSTAL = "#"
PASS = ("x",)


def mulberry32(seed: int):
    """32ビットの乱数生成器。[0,1) の実数を返す関数を返す(試算・言語間で同じ値)。"""
    a = seed & 0xFFFFFFFF

    def nxt() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return nxt


def _protected() -> frozenset:
    s = set()
    for y in FIRING_ROWS:
        for k in range(LENS):
            s.add(y * N + k)  # 赤の発射口の内側
            s.add((N - 1 - y) * N + (N - 1 - k))  # 青の発射口の内側
    return frozenset(s)


PROTECTED = _protected()

# 発射口: (色, 名前, 入るマスの x, y, 向き dx, dy)
PORTS = tuple(
    [("red", "red_row%d" % (y + 1), 0, y, 1, 0) for y in FIRING_ROWS]
    + [("blue", "blue_row%d" % (N - y), N - 1, N - 1 - y, -1, 0) for y in FIRING_ROWS]
)


def cellname(i: int) -> str:
    return COLS[i % N] + str(i // N + 1)


def parse_cell(s) -> int | None:
    """"E5" や "e5" を添字に。形式が違えば None。"""
    if not isinstance(s, str):
        return None
    s = s.strip().upper()
    if len(s) != 2 or s[0] not in COLS or s[1] not in "123456789":
        return None
    return (int(s[1]) - 1) * N + COLS.index(s[0])


def init_board(seed: int) -> tuple:
    """非対称の初期盤(試算の sym=False と同じ手順)。

    候補: 保護マス・発射行(行 2・5・8)・中央 E5 以外のマスを添字の昇順に並べる。
    mulberry32(seed) で Fisher–Yates(末尾から j = floor(next() * (k+1)))。
    先頭の4つを水晶、続く2つを鏡(向きは鏡ごとに next() < 0.5 なら slash)。
    """
    rnd = mulberry32(seed)
    b = [EMPTY] * CELLS
    cand = [i for i in range(CELLS) if i not in PROTECTED and (i // N) not in FIRING_ROWS and i != CENTER]
    for k in range(len(cand) - 1, 0, -1):
        j = math.floor(rnd() * (k + 1))
        cand[k], cand[j] = cand[j], cand[k]
    for i in cand[:INIT_CRYSTALS]:
        b[i] = CRYSTAL
    for i in cand[INIT_CRYSTALS:INIT_CRYSTALS + INIT_MIRRORS]:
        b[i] = SLASH if rnd() < 0.5 else BACKSLASH
    return tuple(b)


# ---------------------------------------------------------------- 光線

def _turn(c: str, dx: int, dy: int):
    if c == SLASH:  # E→N, N→E, W→S, S→W
        return -dy, -dx
    if c == BACKSLASH:  # E→S, S→E, W→N, N→W
        return dy, dx
    return dx, dy


def trace_mask(b, x: int, y: int, dx: int, dy: int) -> int:
    """光線1本が照らすマスのビット集合(得点の計算用、速い版)。"""
    lit = 0
    steps = 0
    while 0 <= x < N and 0 <= y < N:
        steps += 1
        if steps > MAX_STEPS:
            raise RuntimeError("光線が打ち切りに達した(起こらないはず)")
        i = y * N + x
        c = b[i]
        if c == CRYSTAL:
            break
        lit |= 1 << i
        if c == SLASH:
            dx, dy = -dy, -dx
        elif c == BACKSLASH:
            dx, dy = dy, dx
        x += dx
        y += dy
    return lit


def light_masks(b):
    """(赤が照らすマス, 青が照らすマス) のビット集合。"""
    R = 0
    B = 0
    for color, _name, x, y, dx, dy in PORTS:
        if color == "red":
            R |= trace_mask(b, x, y, dx, dy)
        else:
            B |= trace_mask(b, x, y, dx, dy)
    return R, B


def score(b):
    """そのラウンドの得点 (赤, 青)。自分の色だけが通るマスの数。"""
    R, B = light_masks(b)
    return (R & ~B).bit_count(), (B & ~R).bit_count()


_DIRNAME = {(1, 0): "E", (-1, 0): "W", (0, -1): "N", (0, 1): "S"}
_SIDENAME = {(1, 0): "right_edge", (-1, 0): "left_edge", (0, -1): "top_edge", (0, 1): "bottom_edge"}


def trace_path(b, x: int, y: int, dx: int, dy: int) -> dict:
    """光線1本の経路(観測・記録用)。

    返り値: {"cells": [通ったマスを順に。同じマスを2度通れば2度出る],
             "end": "exit" / "crystal", "end_at": 出た辺 or 止めた水晶のマス}
    水晶のマスは照らされないので "cells" に入れない。
    """
    cells = []
    steps = 0
    while 0 <= x < N and 0 <= y < N:
        steps += 1
        if steps > MAX_STEPS:
            raise RuntimeError("光線が打ち切りに達した(起こらないはず)")
        i = y * N + x
        c = b[i]
        if c == CRYSTAL:
            return {"cells": cells, "end": "crystal", "end_at": cellname(i)}
        cells.append(cellname(i))
        dx, dy = _turn(c, dx, dy)
        x += dx
        y += dy
    return {"cells": cells, "end": "exit", "end_at": _SIDENAME[(dx, dy)]}


# ---------------------------------------------------------------- 手と解決

def legal_moves(b, locked) -> list:
    """合法手の一覧。順番は試算の Prism.moves と同じ(パス、次に添字の昇順で 置く slash/backslash・裏返す)。

    合法手は赤と青で同じ(保護マスは両者とも置けない)。
    """
    ms = [PASS]
    for i, c in enumerate(b):
        if c == EMPTY:
            if i not in PROTECTED:
                ms.append(("p", i, SLASH))
                ms.append(("p", i, BACKSLASH))
        elif (c == SLASH or c == BACKSLASH) and i not in locked:
            ms.append(("f", i))
    return ms


def check_move(b, locked, m) -> tuple[str, str] | None:
    """内部の手が今の盤で合法か。合法なら None、不正なら (理由のコード, 説明)。"""
    if m == PASS:
        return None
    kind = m[0]
    i = m[1]
    if kind == "p":
        if i in PROTECTED:
            return ("protected_cell", "%s is a protected lens cell next to a light port; mirrors cannot be placed there" % cellname(i))
        if b[i] != EMPTY:
            what = "a crystal" if b[i] == CRYSTAL else "a mirror"
            return ("cell_not_empty", "%s is not empty (it has %s); place needs an empty cell" % (cellname(i), what))
        return None
    if kind == "f":
        if b[i] not in (SLASH, BACKSLASH):
            what = "a crystal" if b[i] == CRYSTAL else "nothing"
            return ("no_mirror", "%s has no mirror to flip (it has %s)" % (cellname(i), what))
        if i in locked:
            return ("locked", "%s was placed or flipped in the previous round, so it cannot be flipped this round" % cellname(i))
        return None
    return ("bad_action", "unknown move")


def step(b, locked, m_red, m_blue):
    """1ラウンドを解決する(両方の手は合法である前提)。

    返り値: (新しい盤, 新しいロック, 赤の得点, 青の得点, info)
    info = {"collision": 水晶になったマスの添字 or None, "same_flip": 両者が同じ鏡を裏返したマス or None}
    - 同じ空きマスに両者が place → 向きに関係なく水晶
    - 同じ鏡を両者が flip → 2回反転で元のまま(ロックはかかる)
    - ロック: このラウンドに置かれた・裏返された鏡(水晶になったマスは鏡でないので含めない)
    """
    nb = list(b)
    collision = None
    if m_red[0] == "p" and m_blue[0] == "p" and m_red[1] == m_blue[1]:
        nb[m_red[1]] = CRYSTAL
        collision = m_red[1]
    else:
        for m in (m_red, m_blue):
            if m[0] == "p":
                nb[m[1]] = m[2]
            elif m[0] == "f":
                nb[m[1]] = BACKSLASH if nb[m[1]] == SLASH else SLASH
    nb = tuple(nb)
    nl = frozenset(m[1] for m in (m_red, m_blue) if m[0] in ("p", "f") and m[1] != collision)
    r, bl = score(nb)
    same_flip = m_red[1] if (m_red[0] == "f" and m_blue[0] == "f" and m_red[1] == m_blue[1]) else None
    return nb, nl, r, bl, {"collision": collision, "same_flip": same_flip}


def decide_winner(totals: dict, gains: list) -> tuple[str, str]:
    """終局の勝者と決め手。

    totals = {"red": int, "blue": int}、gains = [(赤, 青), ...] ラウンドごとの得点。
    返り値: (勝者 "red"/"blue"/"draw", 決め手 "total"/"last_round"/"rounds_won"/"draw")
    """
    a, b = totals["red"], totals["blue"]
    if a != b:
        return ("red" if a > b else "blue"), "total"
    if gains:
        lr, lb = gains[-1]
        if lr != lb:
            return ("red" if lr > lb else "blue"), "last_round"
    wa = sum(1 for x, y in gains if x > y)
    wb = sum(1 for x, y in gains if y > x)
    if wa != wb:
        return ("red" if wa > wb else "blue"), "rounds_won"
    return "draw", "draw"
