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


if __name__ == "__main__":
    unittest.main()
