"""盤の見せ方(観測・preview・記録で共通に使う部品)。

盤の図では `\\` を使わない(JSON で `\\\\` と2文字になり、列がずれて見えるため)。
記号: "." 空き / "/" slash の鏡 / "L" backslash の鏡 / "#" 水晶
光の図: "R" 赤だけ / "B" 青だけ / "W" 両方(白、無得点) / "." 光なし / "#" 水晶
"""
from __future__ import annotations

from .core import (BACKSLASH, COLS, CRYSTAL, N, PORTS, PROTECTED, SLASH, cellname,
                   light_masks, score, trace_path)
from .moves import MIRROR_WORD

BOARD_SYMBOL = {".": ".", SLASH: "/", BACKSLASH: "L", CRYSTAL: "#"}

LEGEND = {
    "board": {
        ".": "empty cell",
        "/": "slash mirror (bottom-left to top-right). Light going east turns north, north->east, west->south, south->west",
        "L": "backslash mirror (top-left to bottom-right; shown as L to avoid the escape character). east->south, south->east, west->north, north->west",
        "#": "crystal: stops light; the crystal cell itself is not lit; can never change",
    },
    "light": {
        "R": "lit by red only (1 point for red this round)",
        "B": "lit by blue only (1 point for blue this round)",
        "W": "lit by both (white, no points)",
        ".": "not lit",
        "#": "crystal",
    },
    "coordinates": "columns A-I left to right, rows 1-9 top to bottom; a cell is written like \"E5\"",
}

HEADER = "  " + " ".join(COLS)


def board_compact(b) -> list[str]:
    """9本の長さ9の文字列(記録用)。"""
    return ["".join(BOARD_SYMBOL[b[y * N + x]] for x in range(N)) for y in range(N)]


def board_from_compact(rows: list[str]) -> tuple:
    inv = {v: k for k, v in BOARD_SYMBOL.items()}
    return tuple(inv[ch] for row in rows for ch in row)


def _light_char(b, i, R, B):
    if b[i] == CRYSTAL:
        return "#"
    r = (R >> i) & 1
    bl = (B >> i) & 1
    if r and bl:
        return "W"
    if r:
        return "R"
    if bl:
        return "B"
    return "."


def board_view(b) -> list[str]:
    """見出しつき・1文字ずつ空白で区切った盤の図(LLM 向け)。"""
    rows = [HEADER]
    for y in range(N):
        rows.append(str(y + 1) + " " + " ".join(BOARD_SYMBOL[b[y * N + x]] for x in range(N)))
    return rows


def light_view(b) -> list[str]:
    R, B = light_masks(b)
    rows = [HEADER]
    for y in range(N):
        rows.append(str(y + 1) + " " + " ".join(_light_char(b, y * N + x, R, B) for x in range(N)))
    return rows


def light_compact(b) -> list[str]:
    R, B = light_masks(b)
    return ["".join(_light_char(b, y * N + x, R, B) for x in range(N)) for y in range(N)]


def mirrors_list(b, locked) -> list[dict]:
    return [{"cell": cellname(i), "mirror": MIRROR_WORD[c], "locked": i in locked}
            for i, c in enumerate(b) if c in (SLASH, BACKSLASH)]


def crystals_list(b) -> list[str]:
    return [cellname(i) for i, c in enumerate(b) if c == CRYSTAL]


def locked_list(b, locked) -> list[str]:
    """今のラウンドに裏返せない鏡のマス。"""
    return [cellname(i) for i in sorted(locked) if b[i] in (SLASH, BACKSLASH)]


PROTECTED_CELLS = [cellname(i) for i in sorted(PROTECTED)]


def beams(b) -> dict:
    """発射口ごとの光の経路。{"red": [...3本], "blue": [...3本]}。"""
    out = {"red": [], "blue": []}
    for color, name, x, y, dx, dy in PORTS:
        p = trace_path(b, x, y, dx, dy)
        out[color].append({"port": name, "enters_at": cellname(y * N + x), "direction": "east" if dx > 0 else "west",
                           "cells": p["cells"], "end": p["end"], "end_at": p["end_at"]})
    return out


def lit_sets(b) -> dict:
    R, B = light_masks(b)
    ro, bo, both = [], [], []
    for i in range(N * N):
        r = (R >> i) & 1
        bl = (B >> i) & 1
        if r and bl:
            both.append(cellname(i))
        elif r:
            ro.append(cellname(i))
        elif bl:
            bo.append(cellname(i))
    return {"red_only": ro, "blue_only": bo, "both": both}


def snapshot(b, locked) -> dict:
    """盤の状態一式(記録・観戦用)。locked は次のラウンドに裏返せないマスの集合。"""
    pr, pb = score(b)
    return {
        "board": board_compact(b),
        "light": light_compact(b),
        "mirrors": mirrors_list(b, locked),
        "crystals": crystals_list(b),
        "locked_next": locked_list(b, locked),
        "beams": beams(b),
        "lit": lit_sets(b),
        "points": {"red": pr, "blue": pb},
    }
