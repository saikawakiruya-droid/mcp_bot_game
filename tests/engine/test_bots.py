"""練習用ボット: 試算のボットと同じ手を選ぶこと、合法手しか出さないこと、強さの順。"""
import unittest

import _helpers as H
from prism_garden import Bot, Match, play_match, play_pair
from prism_garden.moves import parse_move


def sim_play(red, blue, seed):
    g = H.sim_game()
    return H.sim_common.play(g, (H.sim_prism.BOTS[red], H.sim_prism.BOTS[blue]), seed, record_moves=True)


def engine_moves(m):
    return [[parse_move(h["moves"]["red"]), parse_move(h["moves"]["blue"])] for h in m.history]


class TestBotsMatchSimulation(unittest.TestCase):
    """同じ乱数の種なら、試算のボットと全ラウンドで同じ手・同じ得点になる。"""

    def check(self, red, blue, seeds):
        for seed in seeds:
            rec = sim_play(red, blue, seed)
            m = play_match(seed, red, blue)
            self.assertEqual(engine_moves(m), [list(x) for x in rec["moves"]], (red, blue, seed))
            self.assertEqual([m.totals["red"], m.totals["blue"]], rec["tot"], (red, blue, seed))
            self.assertEqual(m.gains, [tuple(x) for x in rec["gains"]], (red, blue, seed))
            w = {0: "red", 1: "blue", None: "draw"}[rec["winner"]]
            self.assertEqual(m.result()["winner"], w, (red, blue, seed))

    def test_random_greedy_diff(self):
        pairs = [("random", "greedy"), ("greedy", "diff"), ("diff", "random"), ("diff", "diff")]
        for red, blue in pairs:
            self.check(red, blue, range(1000, 1030))

    def test_look(self):
        self.check("look", "diff", range(1000, 1008))
        self.check("greedy", "look", range(1100, 1106))
        self.check("look", "look", range(1200, 1204))

    def test_look20(self):
        self.check("look20", "look", range(1300, 1302))


class TestBotsBehaviour(unittest.TestCase):
    def test_bots_only_play_legal_moves(self):
        for name in ("random", "greedy", "diff", "look", "look20"):
            m = Match(55)
            bot = Bot(name, 1)
            other = Bot("random", 2)
            while not m.finished:
                mv = bot.choose(m, "blue")
                self.assertTrue(m.is_legal(mv), (name, mv))
                m.submit("red", other.choose(m, "red"))
                self.assertTrue(m.submit("blue", mv)["ok"])

    def test_unknown_bot(self):
        with self.assertRaises(ValueError):
            Bot("perfect")

    def test_strength_order_small(self):
        """少ない組数での目安(本格的な確認は experiments/engine_balance/)。強い方が組の過半を取る。"""
        order = [("look", "diff", 12), ("diff", "greedy", 12), ("greedy", "random", 12)]
        for strong, weak, n in order:
            wins = sum(1 for s in range(2000, 2000 + n) if play_pair(s, strong, weak)["winner"] == "A")
            self.assertGreater(wins, n // 2, (strong, weak, wins))

    def test_identical_deterministic_bots_pair_is_draw(self):
        for s in range(3):
            self.assertEqual(play_pair(3000 + s, "diff", "diff")["winner"], "draw")


if __name__ == "__main__":
    unittest.main()
