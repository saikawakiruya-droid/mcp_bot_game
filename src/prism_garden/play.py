"""ボット同士の対戦と、色を入れ替えた2試合1組の勝敗。

2試合1組(docs/rules.md 8節):
- 同じ seed の盤で2試合。1試合目は A が赤、2試合目は A が青
- 組の勝敗: (1) 2試合の「A の合計 − B の合計」の和(組の得点差)の符号
            (2) 0 なら、2試合で勝った試合の数(各試合の同点決着を含む)
            (3) それでも同じなら組の引き分け
- 不戦敗: 不戦敗になった試合の数が多い側が組の負け(両者同時の不戦敗は両者に1つずつ数える)。同じ数なら組の引き分け
"""
from __future__ import annotations

from .bots import Bot
from .match import Match


def default_rng_seeds(seed: int) -> tuple[int, int]:
    """ボットの乱数の種の既定(試算 common.play と同じ: 赤 seed*7919+1、青 seed*7919+2)。"""
    return seed * 7919 + 1, seed * 7919 + 2


def play_match(seed: int, red: str, blue: str, rounds: int = 15, rng_seeds: tuple[int, int] | None = None) -> Match:
    """ボット名を2つ受け取り、1試合を最後まで打つ。"""
    rs = default_rng_seeds(seed) if rng_seeds is None else rng_seeds
    bots = {"red": Bot(red, rs[0]), "blue": Bot(blue, rs[1])}
    m = Match(seed, rounds=rounds)
    while not m.finished:
        for c in ("red", "blue"):
            res = m.submit(c, bots[c].choose(m, c))
            if not res["ok"]:
                raise RuntimeError("bot %s made an illegal move: %s" % (bots[c].name, res["error"]))
    return m


def pair_result(game1: dict, game2: dict) -> dict:
    """2試合の結果(Match.result() の形)から組の勝敗を決める。

    game1 は A が赤・B が青、game2 は A が青・B が赤の試合。
    返り値: {"winner": "A"/"B"/"draw", "decided_by": "forfeit"/"margin"/"games_won"/"draw",
             "margin_a": 組の得点差(A − B), "games_won": {"A": n, "B": n}}
    """
    a_side = ("red", "blue")
    margin = 0
    won = {"A": 0, "B": 0}
    forfeits = {"A": 0, "B": 0}
    for g, a_color in zip((game1, game2), a_side):
        b_color = "blue" if a_color == "red" else "red"
        margin += g["score"][a_color] - g["score"][b_color]
        if g["winner"] == a_color:
            won["A"] += 1
        elif g["winner"] == b_color:
            won["B"] += 1
        if g["decided_by"] == "forfeit":
            loser = g["forfeit"]["loser"]
            if loser == a_color:
                forfeits["A"] += 1
            elif loser == b_color:
                forfeits["B"] += 1
            else:  # 両者同時の不戦敗
                forfeits["A"] += 1
                forfeits["B"] += 1
    out = {"margin_a": margin, "games_won": won}
    if forfeits["A"] or forfeits["B"]:
        # 不戦敗になった試合の数が多い側の負け(両者同時の不戦敗は両者に1つずつ数える)。同じなら組の引き分け
        if forfeits["A"] == forfeits["B"]:
            out.update(winner="draw", decided_by="forfeit")
        else:
            out.update(winner="B" if forfeits["A"] > forfeits["B"] else "A", decided_by="forfeit")
        return out
    if margin != 0:
        out.update(winner="A" if margin > 0 else "B", decided_by="margin")
    elif won["A"] != won["B"]:
        out.update(winner="A" if won["A"] > won["B"] else "B", decided_by="games_won")
    else:
        out.update(winner="draw", decided_by="draw")
    return out


def play_pair(seed: int, a: str, b: str, rounds: int = 15) -> dict:
    """ボット A と B で2試合1組を打つ。各席のボットの乱数の種は試算と同じ既定(席ごと)。"""
    g1 = play_match(seed, a, b, rounds)
    g2 = play_match(seed, b, a, rounds)
    pr = pair_result(g1.result(), g2.result())
    pr["games"] = [g1.result(), g2.result()]
    return pr
