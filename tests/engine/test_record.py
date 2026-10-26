"""記録(JSON)と、記録からの再現。"""
import copy
import json
import os
import tempfile
import unittest

import _helpers  # noqa: F401
from prism_garden import Match, load_record, play_match, replay, save_record, verify_record


class TestRecord(unittest.TestCase):
    def test_bot_game_roundtrip(self):
        for seed in range(10):
            m = play_match(seed, "look", "diff")
            rec = m.to_record(players={"red": "look", "blue": "diff"}, meta={"note": "test"})
            rec = json.loads(json.dumps(rec))
            self.assertEqual(verify_record(rec), [])
            again = replay(rec)
            self.assertEqual(again.result(), m.result())
            self.assertEqual(again.board, m.board)

    def test_record_contents(self):
        m = play_match(3, "greedy", "random")
        rec = m.to_record()
        self.assertEqual(rec["seed"], 3)
        self.assertEqual(len(rec["rounds"]), 15)
        r1 = rec["rounds"][0]
        for k in ("round", "moves", "status", "events", "rejected", "gained", "total", "board", "light", "mirrors",
                  "crystals", "locked_next", "beams", "lit", "points"):
            self.assertIn(k, r1)
        self.assertEqual(r1["gained"], r1["points"])
        self.assertEqual(rec["rounds"][-1]["total"], rec["result"]["score"])
        self.assertEqual(len(rec["initial"]["board"]), 9)
        self.assertNotIn("\\", "".join(rec["initial"]["board"]))

    def test_rejections_timeouts_comments_forfeit(self):
        m = Match(99)
        m.submit("red", {"action": "place", "cell": "A2", "mirror": "slash"})
        m.submit("red", {"action": "nonsense", "x": [1, 2, 3]})
        m.submit("red", {"action": "pass"}, comment="thinking")
        m.resolve_round()  # 青は期限切れ
        m.submit("blue", {"action": "pass"})
        m.submit("red", {"action": "pass"})
        m.forfeit("blue", "resigned")
        rec = json.loads(json.dumps(m.to_record()))
        self.assertEqual(len(rec["rounds"][0]["rejected"]), 2)
        self.assertEqual(rec["rounds"][0]["status"]["blue"], "timeout")
        self.assertEqual(verify_record(rec), [])
        self.assertEqual(replay(rec).result()["decided_by"], "forfeit")

    def test_tampered_record_is_detected(self):
        m = play_match(11, "diff", "greedy")
        rec = json.loads(json.dumps(m.to_record()))
        bad = copy.deepcopy(rec)
        bad["rounds"][4]["gained"]["red"] += 1
        self.assertTrue(verify_record(bad))
        bad = copy.deepcopy(rec)
        bad["result"]["winner"] = "nobody"
        self.assertTrue(verify_record(bad))
        bad = copy.deepcopy(rec)
        bad["rounds"][2]["moves"]["red"] = {"action": "place", "cell": "A2", "mirror": "slash"}
        with self.assertRaises(ValueError):
            replay(bad)

    def test_save_and_load(self):
        m = play_match(12, "random", "random")
        rec = m.to_record()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.json")
            save_record(rec, p)
            self.assertEqual(verify_record(load_record(p)), [])


if __name__ == "__main__":
    unittest.main()
