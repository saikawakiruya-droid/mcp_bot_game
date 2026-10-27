"""試合の進行・手の検証・観測・preview。"""
import json
import unittest

import _helpers  # noqa: F401
from prism_garden import Match, parse_move, MoveError
from prism_garden import core


def first_empty(m, start="E4"):
    i = core.parse_cell(start)
    while m.board[i] != "." or i in core.PROTECTED:
        i += 1
    return core.cellname(i)


def a_mirror(m):
    for i, c in enumerate(m.board):
        if c in "/\\":
            return core.cellname(i)


class TestMoveParsing(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(parse_move({"action": "place", "cell": "e4", "mirror": "slash"}), ("p", 31, "/"))
        self.assertEqual(parse_move({"action": "PLACE", "cell": "E4", "mirror": "\\"}), ("p", 31, "\\"))
        self.assertEqual(parse_move({"action": "place", "cell": "E4", "mirror": "L"}), ("p", 31, "\\"))
        self.assertEqual(parse_move({"action": "flip", "cell": "C3"}), ("f", 20))
        self.assertEqual(parse_move({"action": "pass"}), core.PASS)
        self.assertEqual(parse_move("pass"), core.PASS)

    def test_bad_format(self):
        cases = [(None, "bad_format"), (5, "bad_format"), ({"action": "jump"}, "bad_action"),
                 ({"action": "place", "cell": "Z9", "mirror": "slash"}, "bad_cell"),
                 ({"action": "place", "cell": "E4", "mirror": "up"}, "bad_mirror"),
                 ({"action": "place", "cell": "E4"}, "bad_mirror"), ({"action": "flip"}, "bad_cell")]
        for obj, code in cases:
            with self.assertRaises(MoveError) as cm:
                parse_move(obj)
            self.assertEqual(cm.exception.code, code, obj)


class TestMatchFlow(unittest.TestCase):
    def test_reject_then_resubmit(self):
        m = Match(1001)
        r = m.submit("red", {"action": "place", "cell": "A2", "mirror": "slash"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "protected_cell")
        self.assertFalse(m.has_submitted("red"))
        r = m.submit("red", {"action": "flip", "cell": "E5"})
        self.assertEqual(r["error"]["code"], "no_mirror")
        cell = first_empty(m)
        r = m.submit("red", {"action": "place", "cell": cell, "mirror": "slash"})
        self.assertTrue(r["ok"])
        self.assertFalse(r["resolved"])
        r = m.submit("red", {"action": "pass"})
        self.assertEqual(r["error"]["code"], "already_submitted")
        r = m.submit("blue", {"action": "pass"}, comment="hello")
        self.assertTrue(r["resolved"])
        h = r["result"]
        self.assertEqual(h["round"], 1)
        self.assertEqual(len(h["rejected"]), 2)
        self.assertEqual(h["status"], {"red": "applied", "blue": "pass"})
        self.assertEqual(h["comments"], {"blue": "hello"})
        self.assertEqual(m.round, 2)
        self.assertIn(cell, h["locked_next"])
        o = m.observation("blue")
        self.assertEqual(o["last_round"]["rejected_attempts"], {"red": 2, "blue": 0})
        self.assertEqual(o["last_round"]["opponent_move"]["cell"], cell)
        self.assertNotIn("opponent_comment", m.observation("red")["last_round"])  # 既定では相手に見せない

    def test_locked_mirror_is_rejected(self):
        m = Match(1001)
        cell = first_empty(m)
        m.submit("red", {"action": "place", "cell": cell, "mirror": "slash"})
        m.submit("blue", {"action": "pass"})
        r = m.submit("blue", {"action": "flip", "cell": cell})
        self.assertEqual(r["error"]["code"], "locked")
        self.assertIn(cell, m.observation("blue")["locked_cells"])
        self.assertNotIn(cell, m.observation("blue")["legal_moves"]["flip_cells"])

    def test_collision_status(self):
        m = Match(1001)
        cell = first_empty(m)
        m.submit("red", {"action": "place", "cell": cell, "mirror": "slash"})
        h = m.submit("blue", {"action": "place", "cell": cell, "mirror": "backslash"})["result"]
        self.assertEqual(h["status"], {"red": "crystal", "blue": "crystal"})
        self.assertEqual(h["events"][0]["type"], "crystal")
        self.assertIn(cell, h["crystals"])

    def test_same_flip_status(self):
        m = Match(1001)
        cell = a_mirror(m)
        before = m.board[core.parse_cell(cell)]
        m.submit("red", {"action": "flip", "cell": cell})
        h = m.submit("blue", {"action": "flip", "cell": cell})["result"]
        self.assertEqual(h["status"]["red"], "same_flip")
        self.assertEqual(m.board[core.parse_cell(cell)], before)
        self.assertIn(cell, h["locked_next"])

    def test_timeout_is_pass_and_forfeit(self):
        m = Match(5)
        for k in range(3):
            m.submit("red", {"action": "pass"})
            h = m.resolve_round()
            self.assertEqual(h["status"]["blue"], "timeout")
            self.assertEqual(h["moves"]["blue"], {"action": "pass"})
        self.assertTrue(m.finished)
        res = m.result()
        self.assertEqual(res["winner"], "red")
        self.assertEqual(res["decided_by"], "forfeit")
        self.assertEqual(m.submit("red", {"action": "pass"})["error"]["code"], "match_finished")

    def test_timeout_counter_resets(self):
        m = Match(5)
        for k in range(6):  # 青は 2 回続けて出さず、3 回目に出す、を繰り返す
            m.submit("red", {"action": "pass"})
            if k % 3 == 2:
                self.assertTrue(m.submit("blue", {"action": "pass"})["resolved"])
            else:
                m.resolve_round()
        self.assertFalse(m.finished)
        self.assertEqual(len(m.history), 6)

    def test_both_timeout_is_draw(self):
        m = Match(5)
        for _ in range(3):
            m.resolve_round()
        self.assertEqual(m.result()["winner"], "draw")

    def test_no_forfeit_option(self):
        m = Match(5, rounds=4, timeout_forfeit=None)
        for _ in range(4):
            m.resolve_round()
        self.assertEqual(m.result()["decided_by"], "draw")

    def test_resign(self):
        m = Match(5)
        m.forfeit("blue", "resigned")
        self.assertEqual(m.result()["winner"], "red")

    def test_full_game_and_rounds(self):
        m = Match(77, rounds=15)
        while not m.finished:
            m.submit("red", {"action": "pass"})
            m.submit("blue", {"action": "pass"})
        self.assertEqual(len(m.history), 15)
        self.assertEqual(m.result()["rounds_played"], 15)
        self.assertEqual(m.observation("red")["rounds_left"], 0)
        self.assertIn("result", m.observation("red"))

    def test_bad_args(self):
        with self.assertRaises(ValueError):
            Match(-1)
        with self.assertRaises(ValueError):
            Match(1).submit("green", {"action": "pass"})


class TestObservation(unittest.TestCase):
    def test_fields_and_json(self):
        m = Match(1002)
        m.submit("red", {"action": "place", "cell": first_empty(m), "mirror": "backslash"})
        m.submit("blue", {"action": "pass"})
        o = m.observation("red", include_legal_list=True)
        s = json.dumps(o)
        self.assertNotIn("\\\\", s)  # 盤・光・一覧のどこにもバックスラッシュが出ない
        for k in ("you", "round", "max_rounds", "score", "board", "light", "legend", "mirrors", "crystals",
                  "locked_cells", "protected_cells", "beams", "points_if_both_pass", "last_round", "legal_moves",
                  "history"):
            self.assertIn(k, o)
        self.assertEqual(o["round"], 2)
        self.assertEqual(o["max_rounds"], 15)
        self.assertEqual(len(o["board"]), 10)
        self.assertTrue(all(len(r) == 19 for r in o["board"]))
        self.assertEqual(len(o["beams"]["red"]), 3)
        self.assertEqual(len(o["beams"]["blue"]), 3)
        self.assertEqual(o["legal_moves"]["count"], len(o["legal_moves"]["all"]))
        self.assertEqual(o["legal_moves"]["count"], len(m.legal_moves()))
        for mv in o["legal_moves"]["all"]:
            self.assertTrue(m.is_legal(mv))

    def test_light_matches_beams_and_points(self):
        m = Match(31)
        for k in range(5):
            mv = m.legal_moves()[(k * 37) % len(m.legal_moves())]
            m.submit("red", mv)
            m.submit("blue", m.legal_moves()[(k * 11 + 3) % len(m.legal_moves())])
        o = m.observation("blue")
        red = {c for bm in o["beams"]["red"] for c in bm["cells"]}
        blue = {c for bm in o["beams"]["blue"] for c in bm["cells"]}
        self.assertEqual(o["points_if_both_pass"], {"red": len(red - blue), "blue": len(blue - red)})
        for y in range(9):
            row = o["light"][y + 1].split()[1:]
            for x in range(9):
                c = core.cellname(y * 9 + x)
                exp = "#" if c in o["crystals"] else ("W" if c in red and c in blue else "R" if c in red else "B" if c in blue else ".")
                self.assertEqual(row[x], exp)


class TestPreview(unittest.TestCase):
    def test_preview_does_not_change_state_and_matches_result(self):
        for seed in range(30):
            m = Match(seed)
            moves = m.legal_moves()
            mine = moves[(seed * 13) % len(moves)]
            theirs = moves[(seed * 29 + 5) % len(moves)]
            snap = (m.board, m.locked, dict(m.totals), m.round)
            p = m.preview("blue", mine, theirs)
            p0 = m.preview("blue", mine)
            self.assertEqual(snap, (m.board, m.locked, dict(m.totals), m.round))
            self.assertTrue(p["ok"])
            self.assertEqual(p0["assumed_opponent_move"], {"action": "pass"})
            self.assertFalse(p0["opponent_move_was_given"])
            m.submit("red", theirs)
            h = m.submit("blue", mine)["result"]
            self.assertEqual(p["gained"], h["gained"])
            self.assertEqual(p["you_gain"], h["gained"]["blue"])

    def test_preview_errors(self):
        m = Match(3)
        self.assertEqual(m.preview("red", {"action": "place", "cell": "A2", "mirror": "slash"})["error"]["code"],
                         "protected_cell")
        r = m.preview("red", {"action": "pass"}, {"action": "flip", "cell": "E5"})
        self.assertEqual(r["error"]["code"], "no_mirror")
        self.assertTrue(r["error"]["message"].startswith("opponent_move"))


class TestDeterminism(unittest.TestCase):
    def test_same_seed_same_moves_same_result(self):
        def run():
            m = Match(424242)
            for k in range(15):
                ms = m.legal_moves()
                m.submit("red", ms[(k * 7) % len(ms)])
                m.submit("blue", ms[(k * 19 + 1) % len(ms)])
            return json.dumps(m.to_record(), sort_keys=True)
        self.assertEqual(run(), run())


if __name__ == "__main__":
    unittest.main()
