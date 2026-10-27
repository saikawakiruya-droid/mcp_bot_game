"""手の JSON 表現と内部表現の変換。

JSON の手(LLM・サーバーが使う形):
    {"action": "pass"}
    {"action": "place", "cell": "E5", "mirror": "slash"}      # mirror は "slash" か "backslash"
    {"action": "flip", "cell": "C3"}
受け付ける別名: mirror に "/"・"\\"(と盤の図の記号 "L")、cell の小文字、action の大文字。
"""
from __future__ import annotations

from .core import BACKSLASH, PASS, SLASH, cellname, parse_cell

MIRROR_IN = {"slash": SLASH, "/": SLASH, "backslash": BACKSLASH, "\\": BACKSLASH, "l": BACKSLASH}
MIRROR_WORD = {SLASH: "slash", BACKSLASH: "backslash"}


BRIEF_MAX = 40  # エラー文に埋め込む入力の長さの上限


def brief(x) -> str:
    """エラー文に入れるための、短く切った repr。巨大な入力をそのまま返さないため。"""
    if isinstance(x, (list, dict, tuple, set)):  # 中身は出さない(巨大・深い入れ子の repr を避ける)
        return "<%s of %d items>" % (type(x).__name__, len(x))
    if isinstance(x, str) and len(x) > BRIEF_MAX:
        return repr(x[:BRIEF_MAX]) + "...(%d chars)" % len(x)
    if not isinstance(x, (str, int, float, bool)) and x is not None:
        return "<%s>" % type(x).__name__
    r = repr(x)
    return r if len(r) <= BRIEF_MAX else r[:BRIEF_MAX] + "..."


class MoveError(ValueError):
    """手の形式または合法性の誤り。code は機械向け、message は人・LLM 向け(英語)。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message}


def parse_move(obj) -> tuple:
    """JSON の手を内部の手に変換する(盤との照合はしない)。形式が違えば MoveError。

    None は「出されなかった」ではなく誤りとして扱う(出されなかった手は Match.resolve_round が扱う)。
    """
    if isinstance(obj, str):
        obj = {"action": obj}
    if not isinstance(obj, dict):
        raise MoveError("bad_format", "a move must be an object like {\"action\": \"place\", \"cell\": \"E5\", \"mirror\": \"slash\"}")
    action = obj.get("action")
    a = action.strip().lower() if isinstance(action, str) else ""
    if a == "pass":
        return PASS
    if a not in ("place", "flip"):
        raise MoveError("bad_action", "action must be \"place\", \"flip\" or \"pass\" (got %s)" % brief(action))
    cell = obj.get("cell")
    i = parse_cell(cell)
    if i is None:
        raise MoveError("bad_cell", "cell must be a column A-I followed by a row 1-9, like \"E5\" (got %s)" % brief(cell))
    if a == "flip":
        return ("f", i)
    mirror = obj.get("mirror")
    ch = MIRROR_IN.get(mirror.strip().lower()) if isinstance(mirror, str) else None
    if ch is None:
        raise MoveError("bad_mirror", "mirror must be \"slash\" or \"backslash\" (got %s)" % brief(mirror))
    return ("p", i, ch)


def move_to_json(m) -> dict:
    if m[0] == "x":
        return {"action": "pass"}
    if m[0] == "p":
        return {"action": "place", "cell": cellname(m[1]), "mirror": MIRROR_WORD[m[2]]}
    return {"action": "flip", "cell": cellname(m[1])}
