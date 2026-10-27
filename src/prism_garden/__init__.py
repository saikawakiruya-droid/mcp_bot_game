"""プリズム・ガーデン(初版 v1)のゲームエンジン。標準ライブラリだけで動き、MCP も画面も知らない。

使い方は README.md を参照。
"""
from .bots import BOT_NAMES, Bot
from .core import DEFAULT_ROUNDS
from .match import COLORS, RULES_SUMMARY, RULES_VERSION, Match, MatchFinished
from .moves import MoveError, parse_move
from .play import pair_result, play_match, play_pair
from .record import load_record, make_record, replay, save_record, verify_record

__all__ = [
    "BOT_NAMES", "Bot", "COLORS", "DEFAULT_ROUNDS", "Match", "MatchFinished", "MoveError", "RULES_SUMMARY", "RULES_VERSION",
    "load_record", "make_record", "pair_result", "parse_move", "play_match", "play_pair", "replay",
    "save_record", "verify_record",
]
