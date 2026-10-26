"""2試合1組の勝敗の決め方。"""
import unittest

import _helpers  # noqa: F401
from prism_garden import Match, pair_result, play_pair


def res(red, blue, winner=None, decided_by="total", forfeit=None):
    if winner is None:
        winner = "red" if red > blue else "blue" if blue > red else "draw"
    r = {"winner": winner, "decided_by": decided_by, "score": {"red": red, "blue": blue}}
    if forfeit:
        r["forfeit"] = forfeit
    return r


class TestPairResult(unittest.TestCase):
    def test_margin(self):
        # 1試合目 A(赤) 200 対 B 180 → +20、2試合目 A(青) 170 対 B(赤) 175 → −5、計 +15
        p = pair_result(res(200, 180), res(175, 170))
        self.assertEqual((p["winner"], p["decided_by"], p["margin_a"]), ("A", "margin", 15))
        self.assertEqual(p["games_won"], {"A": 1, "B": 1})

    def test_margin_b(self):
        p = pair_result(res(100, 150), res(160, 120))
        self.assertEqual((p["winner"], p["margin_a"]), ("B", -90))

    def test_zero_margin_then_games_won(self):
        # 組の得点差 0。1試合目は同点を最終ラウンドの得点で A(赤)が取り、2試合目は完全な引き分け
        g1 = res(150, 150, winner="red", decided_by="last_round")  # A 勝ち(同点決着)
        g2 = res(150, 150, winner="draw", decided_by="draw")
        p = pair_result(g1, g2)
        self.assertEqual((p["winner"], p["decided_by"]), ("A", "games_won"))

    def test_draw(self):
        p = pair_result(res(200, 180), res(200, 180))  # 同じ盤で同じ展開(鏡写し)
        self.assertEqual((p["winner"], p["decided_by"], p["margin_a"]), ("draw", "draw", 0))

    def test_forfeit(self):
        g1 = res(10, 50, winner="blue", decided_by="forfeit", forfeit={"loser": "red", "reason": "timeout"})
        p = pair_result(g1, res(0, 300))
        self.assertEqual((p["winner"], p["decided_by"]), ("B", "forfeit"))
        g2 = res(0, 0, winner="red", decided_by="forfeit", forfeit={"loser": "blue", "reason": "timeout"})
        p = pair_result(g1, g2)  # 2試合目は A が青なので、A が2試合とも不戦敗
        self.assertEqual((p["winner"], p["decided_by"]), ("B", "forfeit"))
        g2 = res(0, 0, winner="blue", decided_by="forfeit", forfeit={"loser": "red", "reason": "timeout"})
        p = pair_result(g1, g2)  # 両者が1試合ずつ不戦敗
        self.assertEqual(p["winner"], "draw")

    def test_play_pair_uses_both_colours(self):
        p = play_pair(42, "diff", "random")
        g1, g2 = p["games"]
        exp = (g1["score"]["red"] - g1["score"]["blue"]) + (g2["score"]["blue"] - g2["score"]["red"])
        self.assertEqual(p["margin_a"], exp)

    def test_real_match_results_work(self):
        a = Match(1, rounds=2)
        b = Match(1, rounds=2)
        for m in (a, b):
            while not m.finished:
                m.submit("red", {"action": "pass"})
                m.submit("blue", {"action": "pass"})
        p = pair_result(a.result(), b.result())
        self.assertEqual(p["winner"], "draw")


if __name__ == "__main__":
    unittest.main()
