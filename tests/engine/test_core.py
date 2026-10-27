"""ルールの核: 試算(asymlock 版)との照合と、個々の規則。"""
import random
import unittest

import _helpers as H
from prism_garden import core


class TestAgainstSimulation(unittest.TestCase):
    """同じ seed・同じ手なら試算と同じ結果になること。"""

    def test_rng_matches(self):
        for seed in (0, 1, 1000, 123456789, 0xFFFFFFFF):
            a, b = core.mulberry32(seed), H.sim_prism.mulberry32(seed)
            for _ in range(50):
                self.assertEqual(a(), b())

    def test_initial_board_matches_1000_seeds(self):
        g = H.sim_game()
        for seed in range(1000):
            self.assertEqual(core.init_board(seed), g.init(seed)[0], seed)
        for seed in (2 ** 31, 2 ** 32 - 1, 987654321):
            self.assertEqual(core.init_board(seed), g.init(seed)[0], seed)

    def test_random_games_match_1000_seeds(self):
        """1000 seed × 15 ラウンド、合法手から乱数で選んだ手で、合法手・盤・得点・ロックが一致する。
        同じマスへの同時の place と、同じ鏡の同時の flip も、一定の割合でわざと起こす。"""
        g = H.sim_game()
        rng = random.Random(20261027)
        collisions = same_flips = 0
        for seed in range(1000):
            st = g.init(seed)
            b, locked = core.init_board(seed), frozenset()
            for _ in range(15):
                ms = core.legal_moves(b, locked)
                self.assertEqual(ms, g.moves(st, 0), seed)
                self.assertEqual(ms, g.moves(st, 1), seed)
                m0 = rng.choice(ms)
                r = rng.random()
                if r < 0.1 and m0 != core.PASS:
                    m1 = m0 if m0[0] == "f" else ("p", m0[1], rng.choice("/\\"))
                else:
                    m1 = rng.choice(ms)
                st, sr, sb, info = g.step(st, m0, m1)
                b, locked, gr, gb, inf2 = core.step(b, locked, m0, m1)
                self.assertEqual(b, st[0], seed)
                self.assertEqual((gr, gb), (sr, sb), seed)
                self.assertEqual(inf2["collision"] is not None, info["collision"], seed)
                self.assertEqual(inf2["same_flip"] is not None, info["same_flip"], seed)
                collisions += info["collision"]
                same_flips += info["same_flip"]
                # ロックの違いは水晶になったマスだけ(水晶は裏返せないので結果に影響しない)
                mirror_cells = {i for i, c in enumerate(b) if c in "/\\"}
                self.assertEqual(set(locked) & mirror_cells, set(st[1]) & mirror_cells, seed)
        self.assertGreater(collisions, 100)
        self.assertGreater(same_flips, 100)


class TestRules(unittest.TestCase):
    def test_initial_board_shape(self):
        for seed in range(300):
            b = core.init_board(seed)
            self.assertEqual(b.count("#"), 4)
            self.assertEqual(b.count("/") + b.count("\\"), 2)
            for i, c in enumerate(b):
                if c != ".":
                    self.assertNotIn(i, core.PROTECTED)
                    self.assertNotIn(i // 9, core.FIRING_ROWS)
                    self.assertNotEqual(i, core.CENTER)

    def test_initial_board_is_not_always_symmetric(self):
        asym = sum(1 for s in range(100) if any(core.init_board(s)[i] != core.init_board(s)[80 - i] for i in range(81)))
        self.assertGreater(asym, 90)

    def test_protected_cells(self):
        names = sorted(core.cellname(i) for i in core.PROTECTED)
        self.assertEqual(names, sorted(["A2", "B2", "A5", "B5", "A8", "B8", "H2", "I2", "H5", "I5", "H8", "I8"]))

    def test_empty_board_all_white(self):
        b = tuple("." * 81)
        self.assertEqual(core.score(b), (0, 0))

    def test_mirror_turns(self):
        b = ["."] * 81
        b[core.parse_cell("E2")] = "/"  # 赤の行2の光は E2 で北へ
        p = core.trace_path(tuple(b), 0, 1, 1, 0)
        self.assertEqual(p["cells"], ["A2", "B2", "C2", "D2", "E2", "E1"])
        self.assertEqual((p["end"], p["end_at"]), ("exit", "top_edge"))
        b[core.parse_cell("E2")] = "\\"  # 南へ
        p = core.trace_path(tuple(b), 0, 1, 1, 0)
        self.assertEqual(p["cells"][:6], ["A2", "B2", "C2", "D2", "E2", "E3"])
        self.assertEqual(p["end_at"], "bottom_edge")

    def test_crystal_stops_and_is_not_lit(self):
        b = ["."] * 81
        b[core.parse_cell("D5")] = "#"
        p = core.trace_path(tuple(b), 0, 4, 1, 0)
        self.assertEqual(p["cells"], ["A5", "B5", "C5"])
        self.assertEqual((p["end"], p["end_at"]), ("crystal", "D5"))

    def test_trace_path_matches_mask(self):
        rng = random.Random(7)
        for _ in range(2000):
            b = tuple(rng.choice("..../\\#") for _ in range(81))
            for _c, _n, x, y, dx, dy in core.PORTS:
                p = core.trace_path(b, x, y, dx, dy)
                mask = core.trace_mask(b, x, y, dx, dy)
                self.assertEqual({core.parse_cell(c) for c in p["cells"]}, {i for i in range(81) if mask >> i & 1})

    def test_collision_makes_crystal(self):
        b = core.init_board(1)
        i = core.parse_cell("E4") if b[core.parse_cell("E4")] == "." else core.parse_cell("F4")
        nb, nl, _, _, info = core.step(b, frozenset(), ("p", i, "/"), ("p", i, "\\"))
        self.assertEqual(nb[i], "#")
        self.assertEqual(info["collision"], i)
        self.assertNotIn(i, nl)

    def test_same_flip_is_unchanged_and_locked(self):
        b = list("." * 81)
        i = core.parse_cell("E4")
        b[i] = "/"
        nb, nl, _, _, info = core.step(tuple(b), frozenset(), ("f", i), ("f", i))
        self.assertEqual(nb[i], "/")
        self.assertEqual(info["same_flip"], i)
        self.assertIn(i, nl)

    def test_lock_lasts_one_round(self):
        b = tuple("." * 81)
        i = core.parse_cell("E4")
        b, lk, *_ = core.step(b, frozenset(), ("p", i, "/"), core.PASS)
        self.assertEqual(core.check_move(b, lk, ("f", i))[0], "locked")
        b, lk, *_ = core.step(b, lk, core.PASS, core.PASS)
        self.assertIsNone(core.check_move(b, lk, ("f", i)))
        b, lk, *_ = core.step(b, lk, core.PASS, ("f", i))
        self.assertEqual(b[i], "\\")
        self.assertEqual(core.check_move(b, lk, ("f", i))[0], "locked")

    def test_check_move_reasons(self):
        b = list("." * 81)
        b[core.parse_cell("C3")] = "#"
        b[core.parse_cell("D3")] = "/"
        b = tuple(b)
        lk = frozenset()
        self.assertEqual(core.check_move(b, lk, ("p", core.parse_cell("A2"), "/"))[0], "protected_cell")
        self.assertEqual(core.check_move(b, lk, ("p", core.parse_cell("C3"), "/"))[0], "cell_not_empty")
        self.assertEqual(core.check_move(b, lk, ("p", core.parse_cell("D3"), "/"))[0], "cell_not_empty")
        self.assertEqual(core.check_move(b, lk, ("f", core.parse_cell("C3")))[0], "no_mirror")
        self.assertEqual(core.check_move(b, lk, ("f", core.parse_cell("E3")))[0], "no_mirror")
        self.assertIsNone(core.check_move(b, lk, ("f", core.parse_cell("D3"))))
        self.assertIsNone(core.check_move(b, lk, core.PASS))

    def test_decide_winner(self):
        self.assertEqual(core.decide_winner({"red": 10, "blue": 9}, [(10, 9)]), ("red", "total"))
        self.assertEqual(core.decide_winner({"red": 10, "blue": 10}, [(7, 3), (3, 7)]), ("blue", "last_round"))
        self.assertEqual(core.decide_winner({"red": 10, "blue": 10}, [(6, 1), (1, 2), (1, 2), (2, 5), (0, 0)]),
                         ("blue", "rounds_won"))
        self.assertEqual(core.decide_winner({"red": 10, "blue": 10}, [(6, 4), (4, 6), (0, 0)]), ("draw", "draw"))

    def test_parse_cell(self):
        self.assertEqual(core.parse_cell("A1"), 0)
        self.assertEqual(core.parse_cell("i9"), 80)
        self.assertEqual(core.parse_cell(" e5 "), 40)
        for bad in ("J1", "A0", "A10", "", None, 5, "AA"):
            self.assertIsNone(core.parse_cell(bad))


if __name__ == "__main__":
    unittest.main()
