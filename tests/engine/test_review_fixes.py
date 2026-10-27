"""独立レビュー(2026-10-27)の指摘に対する修正の試験。"""
import json
import unittest

import _helpers  # noqa: F401
from prism_garden import Match, replay, verify_record


class TestRejectedMovesInRecords(unittest.TestCase):
    """中-1: 記録用に切り詰めた断られた手が、再現のときに合法な手に変わらない。"""

    def test_truncated_rejected_move_does_not_become_legal(self):
        for bad in ("pass" + " " * 300 + "x",
                    {"action": "pass" + " " * 300 + "x"},
                    {"action": "place", "cell": "E4" + " " * 300 + "Z", "mirror": "slash"}):
            m = Match(7)
            self.assertFalse(m.submit("red", bad)["ok"])
            m.submit("red", {"action": "pass"})
            m.submit("blue", {"action": "pass"})
            rec = json.loads(json.dumps(m.to_record()))
            self.assertEqual(verify_record(rec), [])
            again = replay(rec)
            self.assertEqual(again.history[0]["moves"]["red"], {"action": "pass"})
            self.assertEqual(len(again.history[0]["rejected"]), 1)


class TestHugeInputs(unittest.TestCase):
    """中-2: 巨大な入力がエラー文と記録にそのまま入らない。断られた手の記録に上限がある。"""

    def test_error_message_is_short(self):
        m = Match(7)
        for bad in ({"action": "place", "cell": "E" * 5_000_000, "mirror": "slash"},
                    {"action": "x" * 100_000},
                    {"action": "place", "cell": list(range(100_000)), "mirror": "slash"},
                    {"action": "place", "cell": "E4", "mirror": "m" * 100_000}):
            r = m.submit("red", bad)
            self.assertFalse(r["ok"])
            self.assertLess(len(r["error"]["message"]), 200)
        m.submit("red", "pass")
        m.submit("blue", "pass")
        self.assertLess(len(json.dumps(m.to_record())), 60_000)

    def test_rejection_log_is_capped(self):
        from prism_garden.match import REJECT_LOG_MAX
        m = Match(7)
        for _ in range(5000):
            m.submit("red", {"action": "flip", "cell": "E5"})
        m.submit("blue", {"action": "flip", "cell": "E5"})
        m.submit("red", "pass")
        m.submit("blue", "pass")
        h = m.history[0]
        self.assertEqual(sum(1 for x in h["rejected"] if x["color"] == "red"), REJECT_LOG_MAX)
        self.assertEqual(h["rejected_count"], {"red": 5000, "blue": 1})
        self.assertEqual(m.observation("blue")["last_round"]["rejected_attempts"], {"red": 5000, "blue": 1})
        rec = json.loads(json.dumps(m.to_record()))
        self.assertEqual(verify_record(rec), [])


if __name__ == "__main__":
    unittest.main()
